"""Market data providers with graceful, explicit fallbacks.

Priority:
  1. NSE option chain + NSE/yfinance intraday candles  -> source "nse"
  2. yfinance spot/VIX + synthetic chain               -> source "yfinance"
  3. Deterministic simulator                           -> source "simulated"

Every snapshot carries exactly one source string plus per-feed timestamps, so
the UI and the signal engine can refuse to issue buy calls on stale data.
Live fetches are cached for a few seconds and network failures are remembered
for five minutes to keep the terminal responsive.
"""

from __future__ import annotations

import copy
import logging
import threading
import time as _time
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from backend.config import NSE_HTTP_TIMEOUT, SIM_FORCE, SIM_SCENARIO
from backend.market.calendar import IST, nearest_expiry, session_phase
from backend.market.simulator import make_option_chain, simulated_state
from backend.quant.optionchain import normalize_nse

log = logging.getLogger(__name__)

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/option-chain",
}


class MarketService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[str, Any] | None = None
        self._cache_ts = 0.0
        self._live_dead_until = 0.0
        self._last_live_error: str | None = None
        self._live_candles: dict[str, Any] | None = None
        self._last_real: dict[str, Any] | None = None

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------
    def snapshot(self, scenario: str | None = None, force: bool = False, sim_time: str | None = None) -> dict[str, Any]:
        scenario = scenario or SIM_SCENARIO
        with self._lock:
            now = _time.time()
            cached_scenario = (self._cache or {}).get("scenario")
            scenario_matches = scenario in (None, "auto") or cached_scenario == scenario
            if not force and not sim_time and self._cache and now - self._cache_ts < 10.0 and scenario_matches:
                return self._cache
            if SIM_FORCE:
                snap = simulated_state(scenario=scenario, sim_time=sim_time)
            elif now < self._live_dead_until:
                snap = self._stale_snapshot()
                if snap is None:
                    raise RuntimeError(self._last_live_error or "Live market data is temporarily unavailable.")
            else:
                try:
                    snap = self._live_snapshot()
                    # Never use a synthetic option chain in live mode. If the
                    # real chain is unavailable, show the last real snapshot as
                    # stale and suppress new calls instead of inventing OI.
                    if snap.get("option_chain_synthetic"):
                        raise RuntimeError(
                            "Real option chain unavailable (" + str(snap.get("chain_error") or "blocked") + ")."
                        )
                    self._last_real = copy.deepcopy(snap)
                    self._live_dead_until = 0.0
                except Exception as exc:  # pragma: no cover - network dependent
                    self._last_live_error = f"{type(exc).__name__}: {exc}"
                    log.warning("Live market fetch failed; serving last real snapshot if available: %s", self._last_live_error)
                    self._live_dead_until = now + 60
                    snap = self._stale_snapshot()
                    if snap is None:
                        raise RuntimeError(f"Live market data unavailable: {self._last_live_error}")
            snap["live_error"] = self._last_live_error
            self._cache = snap
            self._cache_ts = _time.time()
            return snap

    def _stale_snapshot(self) -> dict[str, Any] | None:
        if not self._last_real:
            return None
        snap = copy.deepcopy(self._last_real)
        snap["stale"] = True
        label = str(snap.get("source_label") or snap.get("source") or "Market data")
        snap["source_label"] = f"{label} · STALE"
        return snap

    def invalidate(self) -> None:
        # Non-blocking: a live snapshot may be in-flight while holding _lock
        # during network retries. Settings saves must never wait on that lock
        # (it can block the event loop and time out the UI).
        self._cache = None
        self._live_dead_until = 0.0

    # ------------------------------------------------------------------
    # Live path
    # ------------------------------------------------------------------
    def _live_snapshot(self) -> dict[str, Any]:
        now = datetime.now(IST)
        chain = None
        chain_error = None
        upstox_error = None
        data_date = now.date()
        candles = None
        vix = None
        vix_change = None
        prior = None
        weekly = None
        prior_month = None
        source = None
        spot = 0.0
        quote: dict[str, Any] = {}
        quote_ts: int | None = None
        futures_candles: list[dict[str, Any]] = []
        futures_history: list[dict[str, Any]] = []
        history_1m: list[dict[str, Any]] = []
        futures_contract: dict[str, Any] | None = None
        futures_price: float | None = None

        # 1) Prefer Upstox when the user has configured a token. It gives one
        # coherent source for spot, VIX and the real option chain.
        try:
            from backend.market import upstox as upstox_client
            if upstox_client.configured():
                u = upstox_client.live_snapshot()
                chain = u["option_chain"]
                candles = u["candles"]
                futures_candles = u.get("futures_candles") or []
                futures_history = u.get("futures_history_1m") or []
                history_1m = u.get("history_1m") or []
                futures_contract = u.get("futures_contract")
                futures_price = u.get("futures_price")
                spot = float(u["spot"])
                quote = u.get("quote") or {}
                quote_ts = u.get("quote_ts")
                prior = u.get("prior")
                weekly = u.get("weekly")
                prior_month = u.get("prior_month")
                vix = u.get("vix")
                vix_change = u.get("vix_change_pct")
                source = "upstox"
                if u.get("data_date"):
                    data_date = date.fromisoformat(str(u["data_date"])[:10])
                try:
                    from backend.market.chain_archive import capture as capture_chain
                    capture_chain(chain, spot, "upstox")
                except Exception:
                    pass
        except Exception as exc:
            upstox_error = f"{type(exc).__name__}: {exc}"
            log.info("Upstox fetch failed: %s", upstox_error)

        # 2) Overlay the V3 tick stream when it is connected. The feed gives a
        # sub-second index quote and rolling candles; the REST snapshot remains
        # the fallback and supplies VIX/history/expiry metadata.
        feed_status: dict[str, Any] = {}
        try:
            from backend.market.feed_v3 import feed_v3
            feed_status = feed_v3.status()
            live = feed_v3.snapshot()
            if live and live.get("fresh"):
                if live.get("candles_1m"):
                    candles = live["candles_1m"]
                if live.get("spot"):
                    spot = float(live["spot"])
                day = live.get("day") or {}
                prev = float(live.get("prev_close") or (prior or {}).get("close") or spot)
                quote = {
                    "last_price": spot,
                    "net_change": spot - prev,
                    "timestamp": datetime.fromtimestamp(float(live.get("ts") or now.timestamp()), IST).isoformat(),
                    "ohlc": {
                        "open": float(day.get("open") or spot),
                        "high": float(day.get("high") or spot),
                        "low": float(day.get("low") or spot),
                        "close": float(day.get("close") or spot),
                    },
                }
                quote_ts = int(live.get("ts") or now.timestamp())
                data_date = now.date()
            if chain is not None:
                feed_v3.apply_chain(chain)
                feed_v3.update_option_keys(chain)
        except Exception as exc:
            log.debug("feed v3 overlay failed: %s", exc)

        # 3) NSE option chain only if Upstox did not supply one.
        if chain is None:
            try:
                chain = self._fetch_nse_chain()
                spot = float(chain.get("spot") or spot or 0)
            except Exception as exc:
                chain_error = f"{type(exc).__name__}: {exc}"

        # 4) Yahoo candles only if Upstox did not supply them.
        if not candles:
            try:
                candles, spot, prior, weekly, vix, vix_change = self._fetch_yahoo(spot_hint=spot)
                source = source or ("nse+yahoo" if chain else "yahoo")
            except Exception as exc:
                log.info("Yahoo fetch failed: %s", exc)

        if not candles:
            if chain:
                # Chain exists but candles do not: use a flat synthetic intraday
                # context so the UI still renders, clearly marked delayed.
                spot = spot or float(chain.get("spot") or 0)
                candles = _flat_candles(spot, now)
                source = "nse+derived"
            else:
                raise RuntimeError(f"No live market data available ({chain_error or 'unknown'})")

        if not chain:
            # Real spot, synthetic chain: OI analytics are NOT usable for a live
            # buy decision. The snapshot flag makes the gate stand aside.
            d = now.date()
            expiry = nearest_expiry(d)
            exp = datetime.fromisoformat(expiry["date"]).date()
            days = max((exp - d).days + 1, 1)
            try:
                piv = _derive_pivots(candles, prior)
                import math as _math
                if any(not _math.isfinite(float(v)) for v in piv.values()):
                    raise ValueError("non-finite pivots")
            except Exception:
                from backend.quant.pivots import fibonacci_pivots
                piv = fibonacci_pivots(spot, spot, spot)
            chain = make_option_chain(spot, d, "range", vix or 14.0, candles[0]["o"], piv, atm=round(spot / 50) * 50)
            chain["source"] = "synthetic"
            chain["synthetic"] = True
        chain["chain_timestamp"] = now.timestamp() if chain.get("source") != "synthetic" else None

        last_ts = quote_ts or (candles[-1]["t"] if candles else now.timestamp())
        expiry = nearest_expiry(data_date)
        fut = float(futures_price) if futures_price else spot + _basis_for(spot, expiry["date"])
        if quote:
            net = float(quote.get("net_change") or 0.0)
            prev_close = round(spot - net, 2)
            spot_change = round(net, 2)
            spot_change_pct = round((net / prev_close) * 100, 2) if prev_close else 0.0
            q_ohlc = quote.get("ohlc") or {}
            quote_open = float(q_ohlc.get("open") or spot)
            quote_high = float(q_ohlc.get("high") or spot)
            quote_low = float(q_ohlc.get("low") or spot)
        else:
            prev_close = (prior or {}).get("close") if prior else None
            spot_change = round(spot - candles[0]["o"], 2) if candles else 0.0
            spot_change_pct = round((spot - candles[0]["o"]) / candles[0]["o"] * 100, 2) if candles and candles[0]["o"] else 0.0
            quote_open = candles[0]["o"] if candles else spot
            quote_high = max((c["h"] for c in candles), default=spot)
            quote_low = min((c["l"] for c in candles), default=spot)
        return {
            "source": source,
            "source_label": _source_label(source, chain),
            "scenario": None,
            "trading_date": data_date.isoformat(),
            "now_ist": now.isoformat(),
            "spot": round(spot, 2),
            "spot_change": spot_change,
            "spot_change_pct": spot_change_pct,
            "prev_close": prev_close,
            "futures": round(fut, 2),
            "futures_candles": futures_candles,
            "futures_history_1m": futures_history,
            "history_1m": history_1m,
            "futures_contract": futures_contract,
            "futures_change_pct": round((fut - (prior or {}).get("close", fut)) / (prior or {}).get("close", fut) * 100, 2) if prior else 0.0,
            "vix": vix,
            "vix_change_pct": vix_change,
            "day_open": quote_open,
            "day_high": quote_high,
            "day_low": quote_low,
            "candles_1m": candles,
            "prior_session": prior,
            "prior_week": weekly,
            "prior_month": prior_month,
            "option_chain": chain,
            "expiry": expiry,
            "news": [],
            "timestamps": {
                "spot": last_ts,
                "option_chain": chain.get("chain_timestamp") or now.timestamp(),
                "news": now.timestamp(),
            },
            "session": session_phase(now),
            "chain_error": chain_error or upstox_error,
            "option_chain_synthetic": bool(chain.get("synthetic")),
            "feed_v3": feed_status,
        }

    def _fetch_nse_chain(self) -> dict[str, Any]:
        with httpx.Client(timeout=NSE_HTTP_TIMEOUT, follow_redirects=True, headers=NSE_HEADERS) as client:
            client.get("https://www.nseindia.com", headers=NSE_HEADERS)
            _time.sleep(0.25)
            resp = client.get(
                "https://www.nseindia.com/api/option-chain-indices",
                params={"symbol": "NIFTY"},
                headers={**NSE_HEADERS, "Referer": "https://www.nseindia.com/option-chain"},
            )
            resp.raise_for_status()
            data = resp.json()
        chain = normalize_nse(data)
        if len(chain.get("strikes") or []) < 10:
            raise RuntimeError("NSE returned an incomplete option chain")
        return chain

    def _fetch_yahoo(self, spot_hint: float = 0.0):
        import yfinance as yf

        nifty = yf.Ticker("^NSEI")
        hist = nifty.history(period="7d", interval="1m", prepost=False, auto_adjust=False)
        candles: list[dict[str, Any]] = []
        if hist is not None and len(hist) > 10:
            idx = hist.index
            for ts, row in hist.iterrows():
                try:
                    if hasattr(ts, "to_pydatetime"):
                        dt = ts.to_pydatetime()
                        if dt.tzinfo is None:
                            dt = IST.localize(dt)
                        dt = dt.astimezone(IST)
                    else:
                        dt = datetime.fromtimestamp(float(ts), IST)
                    candles.append({
                        "t": int(dt.timestamp()),
                        "time": dt.strftime("%H:%M"),
                        "o": round(float(row["Open"]), 2),
                        "h": round(float(row["High"]), 2),
                        "l": round(float(row["Low"]), 2),
                        "c": round(float(row["Close"]), 2),
                        "v": int(float(row["Volume"] or 0)),
                    })
                except Exception:
                    continue
        # Keep only the latest session for intraday context. Prior sessions are
        # represented by the daily bars used for pivots.
        if candles:
            last_date = datetime.fromtimestamp(candles[-1]["t"], IST).date()
            candles = [c for c in candles if datetime.fromtimestamp(c["t"], IST).date() == last_date]
            if not candles:
                raise RuntimeError("Yahoo returned no intraday candles")
            spot = float(candles[-1]["c"]) or spot_hint

            daily = nifty.history(period="1mo", interval="1d", auto_adjust=False)
            prior = None
            weekly = []
            if daily is not None and len(daily) >= 2:
                for ts, row in daily.iterrows():
                    dt = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
                    weekly.append({
                        "date": dt.date().isoformat(),
                        "high": round(float(row["High"]), 2),
                        "low": round(float(row["Low"]), 2),
                        "close": round(float(row["Close"]), 2),
                    })
                # The last daily row can be today; prior completed session is the
                # last row whose date is before today.
                today = datetime.now(IST).date()
                prior_rows = [r for r in weekly if date.fromisoformat(r["date"]) < today]
                prior = prior_rows[-1] if prior_rows else weekly[-2] if len(weekly) >= 2 else None

            vix = None
            vix_change = None
            try:
                vhist = yf.Ticker("^INDIAVIX").history(period="5d", interval="1d", auto_adjust=False)
                if vhist is not None and len(vhist):
                    vix = round(float(vhist["Close"].iloc[-1]), 2)
                    if len(vhist) > 1:
                        prev = float(vhist["Close"].iloc[-2])
                        vix_change = round((vix - prev) / prev * 100, 2) if prev else None
            except Exception:
                pass
            return candles, spot, prior, weekly[-10:], vix, vix_change
        raise RuntimeError("Yahoo returned no intraday candles")


def _derive_pivots(candles: list[dict], prior: dict | None) -> dict[str, float]:
    from backend.quant.pivots import fibonacci_pivots
    if prior:
        return fibonacci_pivots(prior["high"], prior["low"], prior["close"])
    high = max(c["h"] for c in candles)
    low = min(c["l"] for c in candles)
    close = candles[-1]["c"]
    return fibonacci_pivots(high, low, close)


def _flat_candles(spot: float, now: datetime) -> list[dict]:
    start = now.replace(hour=9, minute=15, second=0, microsecond=0)
    n = max(1, min(375, int((now - start).total_seconds() // 60) + 1))
    return [{
        "t": int((start + timedelta(minutes=i)).timestamp()),
        "time": (start + timedelta(minutes=i)).strftime("%H:%M"),
        "o": spot, "h": spot, "l": spot, "c": spot, "v": 0,
    } for i in range(n)]


def _basis_for(spot: float, expiry_iso: str) -> float:
    try:
        exp = date.fromisoformat(expiry_iso)
        days = max((exp - date.today()).days, 0)
        return round(max(4.0, spot * 0.00025 * days + spot * 0.00012), 2)
    except Exception:
        return round(spot * 0.0015, 2)


def _source_label(source: str | None, chain: dict) -> str:
    src = str(source or "")
    if src.startswith("upstox"):
        return "Upstox Live"
    if src.startswith("nse"):
        return "NSE Live" + (" + synthetic chain" if chain.get("synthetic") else "")
    if src.startswith("yahoo"):
        return "Yahoo (15m delayed) + synthetic chain"
    return "Simulated"


market_service = MarketService()
