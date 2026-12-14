"""Causal point-in-time market session for historical practice.

The critical rule: a snapshot at 11:15 may only contain data that was knowable
at 11:15. Candles are sliced, news is filtered by publication time, pivots come
from the prior session, VIX uses the prior close, and the option chain is
evolved forward from opening OI using only realised returns up to that minute.

The option surface is reconstructed (Black-Scholes + a causal OI/IV model)
because free intraday NSE option-chain history is not available. Spot candles
can be real 1-minute Yahoo data (last ~7 sessions, IST) or the deterministic
session simulator. Every result is labelled with its source.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any

import numpy as np
import pytz

from backend.market.calendar import IST, MARKET_CLOSE, nifty_expiries, previous_trading_day, session_phase
from backend.market.news import event_risk
from backend.market.simulator import intraday_path, pick_scenario, prior_week
from backend.quant.candles import scan as scan_patterns
from backend.quant.indicators import compute_indicators
from backend.quant.microstructure import vix_regime
from backend.quant.optionchain import analyze_chain
from backend.quant.pivots import aggregate_week, build_pivot_set, levels_in_band, nearest_level
from backend.services.snapshot import resample

STRIKE_STEP = 50
STRIKE_COUNT_EACH_SIDE = 15
RISK_FREE = 0.065


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _time_to_expiry(bar_dt: datetime, expiry: date) -> float:
    close_dt = IST.localize(datetime.combine(expiry, time(15, 30)))
    seconds = max((close_dt - bar_dt).total_seconds(), 60.0)
    return seconds / 86400.0


def _bs(spot: float, strike: float, iv_pct: float, days: float, option_type: str) -> tuple[float, dict[str, float]]:
    t = max(days, 1.0 / (375.0 * 24.0)) / 365.0
    sigma = max(iv_pct, 1.0) / 100.0
    if spot <= 0 or strike <= 0:
        return 0.05, {"delta": 0.0, "gamma": 0.0, "theta": 0.0}
    d1 = (math.log(spot / strike) + (RISK_FREE + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    nd1, nd2 = _norm_cdf(d1), _norm_cdf(d2)
    pdf = math.exp(-0.5 * d1 ** 2) / math.sqrt(2 * math.pi)
    if option_type.upper() == "CE":
        price = spot * nd1 - strike * math.exp(-RISK_FREE * t) * nd2
        delta = nd1
        theta = (-spot * pdf * sigma / (2 * math.sqrt(t)) - RISK_FREE * strike * math.exp(-RISK_FREE * t) * nd2) / 365
    else:
        price = strike * math.exp(-RISK_FREE * t) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
        delta = nd1 - 1.0
        theta = (-spot * pdf * sigma / (2 * math.sqrt(t)) + RISK_FREE * strike * math.exp(-RISK_FREE * t) * (1 - nd2)) / 365
    gamma = pdf / (spot * sigma * math.sqrt(t))
    return max(float(price), 0.05), {
        "delta": round(delta, 4), "gamma": round(gamma, 6), "theta": round(theta, 2),
        "iv": round(sigma * 100, 2),
    }


def _tick(value: float, direction: str | None = None) -> float:
    raw = max(value, 0.05) / 0.05
    n = math.ceil(raw - 1e-9) if direction == "up" else math.floor(raw + 1e-9) if direction == "down" else round(raw)
    return round(max(n * 0.05, 0.05), 2)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
_real_cache: dict[str, Any] = {"ts": 0.0, "minutes": {}, "daily": [], "vix": []}


def _load_yahoo_history() -> dict[str, Any]:
    """Fetch once and group real ^NSEI 1-minute candles by IST date."""
    now = datetime.now(IST).timestamp()
    if _real_cache["minutes"] and now - float(_real_cache["ts"]) < 600:
        return _real_cache
    import yfinance as yf

    ticker = yf.Ticker("^NSEI")
    hist = ticker.history(period="7d", interval="1m", auto_adjust=False)
    minutes: dict[str, list[dict[str, Any]]] = {}
    if hist is not None and len(hist):
        for ts, row in hist.iterrows():
            try:
                dt = ts.to_pydatetime()
                if dt.tzinfo is None:
                    dt = IST.localize(dt)
                dt = dt.astimezone(IST)
                if not (time(9, 15) <= dt.time() <= time(15, 29)):
                    continue
                key = dt.date().isoformat()
                minutes.setdefault(key, []).append({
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
    daily = []
    try:
        dh = ticker.history(period="2mo", interval="1d", auto_adjust=False)
        for ts, row in dh.iterrows():
            dt = ts.to_pydatetime()
            daily.append({
                "date": dt.date().isoformat(),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "open": round(float(row["Open"]), 2),
            })
    except Exception:
        pass
    vix = []
    try:
        vh = yf.Ticker("^INDIAVIX").history(period="2mo", interval="1d", auto_adjust=False)
        for ts, row in vh.iterrows():
            dt = ts.to_pydatetime()
            vix.append({"date": dt.date().isoformat(), "close": round(float(row["Close"]), 2)})
    except Exception:
        pass
    for key in minutes:
        minutes[key].sort(key=lambda c: c["t"])
    _real_cache.update({"ts": now, "minutes": minutes, "daily": daily, "vix": vix})
    return _real_cache


def _prior_from_daily(daily: list[dict[str, Any]], d: date) -> dict[str, float] | None:
    rows = [r for r in daily if date.fromisoformat(r["date"]) < d]
    if not rows:
        return None
    r = rows[-1]
    return {"date": r["date"], "high": r["high"], "low": r["low"], "close": r["close"]}


def _week_from_daily(daily: list[dict[str, Any]], d: date) -> list[dict[str, float]]:
    monday = d - timedelta(days=d.weekday())
    rows = [r for r in daily if date.fromisoformat(r["date"]) < monday]
    return rows[-5:]


@lru_cache(maxsize=64)
def load_session_data(d_iso: str, source: str = "auto") -> dict[str, Any]:
    d = date.fromisoformat(d_iso)
    real_error = None
    if source in {"auto", "real"}:
        try:
            cache = _load_yahoo_history()
            candles = cache["minutes"].get(d.isoformat(), [])
            if len(candles) >= 100:
                prior = _prior_from_daily(cache["daily"], d)
                if prior is None:
                    # Derive prior from the previous 1m session if daily is missing.
                    prev_key = previous_trading_day(d).isoformat()
                    prev = cache["minutes"].get(prev_key, [])
                    if prev:
                        prior = {"date": prev_key, "high": max(c["h"] for c in prev),
                                 "low": min(c["l"] for c in prev), "close": prev[-1]["c"]}
                if prior:
                    vix_rows = [v for v in cache["vix"] if date.fromisoformat(v["date"]) < d]
                    vix = vix_rows[-1]["close"] if vix_rows else 14.0
                    prev_vix = vix_rows[-2]["close"] if len(vix_rows) > 1 else vix
                    week = _week_from_daily(cache["daily"], d)
                    return {
                        "date": d.isoformat(),
                        "source": "yfinance",
                        "source_label": "Real Nifty 1m · causal reconstructed options",
                        "candles": candles,
                        "prior": prior,
                        "prior_week": week,
                        "vix": round(vix, 2),
                        "vix_change_pct": round((vix - prev_vix) / prev_vix * 100, 2) if prev_vix else 0.0,
                        "scenario": "real",
                        "open": candles[0]["o"],
                        "news": [],
                        "expiry": nifty_expiries(d, 3)[0],
                        "data_note": "Spot: real Yahoo ^NSEI 1m. Options: reconstructed causally from prior OI + realised vol (free intraday option OI history unavailable).",
                    }
        except Exception as exc:
            real_error = f"{type(exc).__name__}: {exc}"

    scenario = pick_scenario(d, "auto")
    day = intraday_path(d, scenario)
    return {
        "date": d.isoformat(),
        "source": "simulator",
        "source_label": f"Deterministic session · {scenario}",
        "candles": day["candles"],
        "prior": day["prior"],
        "prior_week": prior_week(d),
        "vix": day["vix"],
        "vix_change_pct": day["vix_change_pct"],
        "scenario": scenario,
        "open": day["open"],
        "news": [],
        "expiry": nifty_expiries(d, 3)[0],
        "data_note": (
            "Spot and options: deterministic causal session. "
            + (f"Real-data loader unavailable ({real_error})." if source == "real" and real_error else "")
        ).strip(),
    }


def _replay_news(d: date, bar_dt: datetime, spot: float, prev_close: float) -> list[dict[str, Any]]:
    """Generic headlines, filtered by publication time. No future prices."""
    pct = (spot - prev_close) / prev_close * 100 if prev_close else 0
    tone = "positive" if pct > 0.15 else "negative" if pct < -0.15 else "neutral"
    pool = [
        ("09:50", "FII/DII flows mixed in index futures; cash market activity normal", "flows", "medium", "neutral"),
        ("10:20", "Nifty trades around the daily pivot; India VIX steady", "index", "medium", tone),
        ("11:35", "Options desk: writers active near the nearest OI walls", "derivatives", "medium", "neutral"),
        ("12:45", "Heavyweights HDFC Bank, Reliance, ICICI Bank stay in focus", "constituents", "low", "neutral"),
        ("13:30", "Midday volumes below the opening hour; range conditions", "market", "low", "neutral"),
        ("14:30", "Global cues steady; no domestic policy announcement scheduled", "global", "low", "neutral"),
    ]
    out = []
    for tm, title, cat, impact, sentiment in pool:
        hh, mm = [int(x) for x in tm.split(":")]
        pub = IST.localize(datetime.combine(d, time(hh, mm)))
        if pub <= bar_dt:
            out.append({
                "title": title,
                "source": "Replay Wire",
                "sentiment": sentiment,
                "category": cat,
                "impact": impact,
                "published": pub.isoformat(),
            })
    return out


# ---------------------------------------------------------------------------
# Causal option surface
# ---------------------------------------------------------------------------
class CausalOptionSurface:
    def __init__(self, d: date, expiry: date, vix: float, pivots: dict[str, float], seed: int):
        self.d = d
        self.expiry = expiry
        self.vix = max(float(vix or 14), 9.0)
        self.pivots = pivots
        self.seed = seed
        self.strikes: list[float] = []
        self.oi_ce: dict[float, float] = {}
        self.oi_pe: dict[float, float] = {}
        self.start_ce: dict[float, float] = {}
        self.start_pe: dict[float, float] = {}
        self.vol_ce: dict[float, int] = {}
        self.vol_pe: dict[float, int] = {}
        self.open_ce: dict[float, float] = {}
        self.open_pe: dict[float, float] = {}
        self.prev_ce: dict[float, float] = {}
        self.prev_pe: dict[float, float] = {}
        self._init_strikes()

    def _init_strikes(self) -> None:
        # Anchored to the previous close, not the future session high/low.
        anchor = round((self.pivots.get("P") or 26000) / STRIKE_STEP) * STRIKE_STEP
        for offset in range(-STRIKE_COUNT_EACH_SIDE, STRIKE_COUNT_EACH_SIDE + 1):
            self.strikes.append(anchor + offset * STRIKE_STEP)
        rng = random.Random(self.seed)
        walls_ce = {round(self.pivots.get(k, 0) / STRIKE_STEP) * STRIKE_STEP for k in ("R1", "R2", "R3") if self.pivots.get(k)}
        walls_pe = {round(self.pivots.get(k, 0) / STRIKE_STEP) * STRIKE_STEP for k in ("S1", "S2", "S3") if self.pivots.get(k)}
        for strike in self.strikes:
            base_ce = 95_000 + rng.randint(-20_000, 35_000)
            base_pe = 95_000 + rng.randint(-20_000, 35_000)
            if strike in walls_ce:
                base_ce += rng.randint(380_000, 720_000)
            if strike in walls_pe:
                base_pe += rng.randint(380_000, 720_000)
            self.oi_ce[strike] = self.start_ce[strike] = float(max(base_ce, 25_000))
            self.oi_pe[strike] = self.start_pe[strike] = float(max(base_pe, 25_000))
            self.vol_ce[strike] = 0
            self.vol_pe[strike] = 0
            self.open_ce[strike] = 0.0
            self.open_pe[strike] = 0.0
            self.prev_ce[strike] = 0.0
            self.prev_pe[strike] = 0.0

    def _iv(self, spot: float, strike: float, option_type: str, realized_vol: float, i: int) -> float:
        m = (strike - spot) / spot
        smile = 95 * (abs(m) ** 0.7)
        skew = (max(-m, 0) * 230 if option_type == "PE" else max(m, 0) * 85)
        base = max(10.0, 0.62 * self.vix + 0.38 * max(realized_vol, 10.0))
        noise = math.sin((self.seed % 997) + i * 0.37 + strike * 0.011) * 0.18
        return max(9.0, base + smile + skew + noise)

    def evolve(self, i: int, bar: dict[str, Any], candles: list[dict[str, Any]]) -> dict[float, dict[str, Any]]:
        spot = float(bar["c"])
        bar_dt = datetime.fromtimestamp(bar["t"], IST)
        days = _time_to_expiry(bar_dt, self.expiry)
        # Realised volatility from returns that already happened.
        look = candles[max(0, i - 30): i + 1]
        closes = [float(c["c"]) for c in look]
        rets = [math.log(closes[j] / closes[j - 1]) for j in range(1, len(closes)) if closes[j - 1] > 0]
        realized = float(np.std(rets) * math.sqrt(375 * 252) * 100) if len(rets) > 2 else 12.0
        ret5 = 0.0
        if i >= 5:
            base_close = float(candles[i - 5]["c"])
            ret5 = (spot - base_close) / base_close if base_close else 0.0
        minute_frac = i / 375.0
        session_vol_factor = 1.5 - 1.0 * math.sin(math.pi * min(max(minute_frac, 0), 1))  # U-shape
        if minute_frac < 0.04 or minute_frac > 0.96:
            session_vol_factor *= 1.35
        rng = random.Random(self.seed * 100_000 + i)
        materially_up = ret5 > 0.00025
        materially_down = ret5 < -0.00025
        out: dict[float, dict[str, Any]] = {}
        for strike in self.strikes:
            offset = abs(strike - spot) / STRIKE_STEP
            flow = (750 + 1_450 * abs(ret5) * 900) * math.exp(-offset / 5.0) * session_vol_factor
            flow = max(flow, 80)
            near_res = any(abs(strike - self.pivots.get(k, -1e9)) <= 25 for k in ("R1", "R2", "R3"))
            near_sup = any(abs(strike - self.pivots.get(k, -1e9)) <= 25 for k in ("S1", "S2", "S3"))
            # CE OI: writing on declines / at resistance, unwinding on advances.
            dce = 0.0
            dpe = 0.0
            if materially_down:
                if strike >= spot - 50:
                    dce += flow * 1.05
                if strike <= spot + 50:
                    dpe -= flow * 0.9
            elif materially_up:
                if strike >= spot - 50:
                    dce -= flow * 0.95
                if strike <= spot + 50:
                    dpe += flow * 0.9
            else:
                dce += flow * (0.15 if strike >= spot else -0.05)
                dpe += flow * (0.15 if strike <= spot else -0.05)
            if near_res and not materially_up:
                dce += flow * 0.55       # defence of resistance
            if near_sup and not materially_down:
                dpe += flow * 0.55       # defence of support
            # Deterministic heterogeneity across strikes.
            dce += rng.uniform(-0.25, 0.25) * flow
            dpe += rng.uniform(-0.25, 0.25) * flow
            self.oi_ce[strike] = max(25_000.0, self.oi_ce[strike] + dce)
            self.oi_pe[strike] = max(25_000.0, self.oi_pe[strike] + dpe)
            self.vol_ce[strike] += int(max(flow * 1.4, 100) * (1.0 if abs(strike - spot) <= 200 else 0.35))
            self.vol_pe[strike] += int(max(flow * 1.3, 100) * (1.0 if abs(strike - spot) <= 200 else 0.35))

            legs = {}
            for opt, oi, start_oi, volume, open_map, prev_map in (
                ("CE", self.oi_ce[strike], self.start_ce[strike], self.vol_ce[strike], self.open_ce, self.prev_ce),
                ("PE", self.oi_pe[strike], self.start_pe[strike], self.vol_pe[strike], self.open_pe, self.prev_pe),
            ):
                iv = self._iv(spot, strike, opt, realized, i)
                px, greeks = _bs(spot, strike, iv, days, opt)
                px = _tick(px)
                if i == 0 or open_map[strike] <= 0:
                    open_map[strike] = px
                if prev_map[strike] <= 0:
                    prev_map[strike] = px
                spread_pct = 0.10 + offset * 0.045 + (0.12 if minute_frac < 0.05 or minute_frac > 0.95 else 0.0) + 0.06 * abs(math.sin(strike + i))
                spread = max(0.05, px * spread_pct / 100)
                bid = _tick(px - spread / 2, "down")
                ask = _tick(px + spread / 2, "up")
                mid = round((bid + ask) / 2, 2)
                day_open = open_map[strike] or px
                chg_pct = (px - day_open) / day_open * 100 if day_open else 0.0
                depth = max(500, int(18_000 / (1 + offset * 0.5) * (0.6 + 0.4 * session_vol_factor)))
                legs[opt.lower()] = {
                    "oi": int(oi),
                    "chg_oi": int(oi - start_oi),
                    "prev_oi": int(start_oi),
                    "ltp": px,
                    "iv": round(iv, 2),
                    "volume": int(volume),
                    "bid": bid,
                    "ask": ask,
                    "mid": mid,
                    "spread_pct": round((ask - bid) / mid * 100, 3) if mid else 999,
                    "bid_qty": depth,
                    "ask_qty": max(500, depth - rng.randint(-300, 300)),
                    "change_pct": round(chg_pct, 2),
                    "delta": greeks["delta"],
                    "gamma": greeks["gamma"],
                    "theta": greeks["theta"],
                }
            out[strike] = {"strike": strike, **legs}
        return out


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------
class ReplaySession:
    def __init__(self, d_iso: str, source: str = "auto"):
        self.data = load_session_data(d_iso, source)
        self.d = date.fromisoformat(d_iso)
        self.candles: list[dict[str, Any]] = self.data["candles"]
        self.prior = self.data["prior"]
        self.pivots = build_pivot_set(self.prior["high"], self.prior["low"], self.prior["close"], "Previous Day")
        self.week = aggregate_week(self.data.get("prior_week") or [])
        self.weekly_pivots = build_pivot_set(self.week["high"], self.week["low"], self.week["close"], "Previous Week") if self.week else None
        self.expiry_meta = self.data["expiry"]
        self.expiry_date = date.fromisoformat(self.expiry_meta["date"])
        self.surface = CausalOptionSurface(
            self.d, self.expiry_date, self.data["vix"], self.pivots["fib"],
            seed=self.d.toordinal() + (0 if self.data["source"] == "yfinance" else 7919),
        )
        self.chains: dict[int, dict[float, dict[str, Any]]] = {}
        self._build_chains()

    def _build_chains(self) -> None:
        for i, bar in enumerate(self.candles):
            self.chains[i] = self.surface.evolve(i, bar, self.candles)

    @property
    def source(self) -> str:
        return self.data["source"]

    def bar(self, i: int) -> dict[str, Any]:
        return self.candles[max(0, min(i, len(self.candles) - 1))]

    def raw_chain(self, i: int) -> dict[str, Any]:
        i = max(0, min(i, len(self.candles) - 1))
        spot = float(self.candles[i]["c"])
        return {
            "expiry": self.expiry_meta["date"],
            "expiries": [e["date"] for e in nifty_expiries(self.d, 4)],
            "spot": spot,
            "strikes": [self.chains[i][s] for s in self.surface.strikes],
            "source": "replay_causal",
        }

    def quote(self, i: int, strike: float, option_type: str) -> dict[str, Any] | None:
        i = max(0, min(i, len(self.candles) - 1))
        row = self.chains[i].get(float(strike))
        if not row:
            return None
        leg = row[option_type.lower()]
        bar = self.candles[i]
        return {
            "bid": leg["bid"], "ask": leg["ask"], "ltp": leg["ltp"], "mid": leg["mid"],
            "spread_pct": leg["spread_pct"], "ts": datetime.fromtimestamp(bar["t"], IST).isoformat(),
            "source": self.data["source"], "strike": float(strike), "option_type": option_type.upper(),
        }

    def option_bar(self, i: int, strike: float, option_type: str) -> dict[str, Any] | None:
        """Reconstruct the option's intrabar OHLC from the underlying bar.

        The causal chain only stores one premium per minute. To evaluate SL/TP
        realistically we reprice the option at the underlying bar's O/H/L/C with
        the same IV and time-to-expiry. This is the option-premium bar the paper
        broker sees; it is not the spot bar.
        """
        i = max(0, min(i, len(self.candles) - 1))
        row = self.chains[i].get(float(strike))
        if not row:
            return None
        leg = row[option_type.lower()]
        iv = float(leg.get("iv") or 14)
        bar = self.candles[i]
        bar_dt = datetime.fromtimestamp(bar["t"], IST)
        days = _time_to_expiry(bar_dt, self.expiry_date)
        prices = {}
        for key in ("o", "h", "l", "c"):
            px, _ = _bs(float(bar[key]), float(strike), iv, days, option_type)
            prices[key] = px
        return {
            "t": bar["t"],
            "o": round(prices["o"], 2),
            "h": round(max(prices["h"], prices["l"], prices["o"], prices["c"]), 2),
            "l": round(min(prices["h"], prices["l"], prices["o"], prices["c"]), 2),
            "c": round(prices["c"], 2),
        }

    def snapshot(self, i: int) -> dict[str, Any]:
        i = max(0, min(i, len(self.candles) - 1))
        bar = self.candles[i]
        bar_dt = datetime.fromtimestamp(bar["t"], IST)
        candles_1m = self.candles[: i + 1]
        tfs = {1: candles_1m, 3: resample(candles_1m, 3), 5: resample(candles_1m, 5), 15: resample(candles_1m, 15)}
        warm = getattr(self, "warm_candles", None) or []
        warm_tfs = {
            tf: (resample(warm, tf) + data) if warm else data
            for tf, data in tfs.items()
        }
        indicators = {f"{tf}m": compute_indicators(data, tf) for tf, data in warm_tfs.items()}
        for tf, data in tfs.items():
            session_ind = compute_indicators(data, tf)
            for key in ("vwap", "opening_range", "volume_z"):
                indicators[f"{tf}m"][key] = session_ind.get(key)
            indicators[f"{tf}m"]["warmup_bars"] = len(warm_tfs[tf]) - len(data)
        patterns = {f"{tf}m": scan_patterns(data[-60:], 45) for tf, data in tfs.items()}
        for tf, data in tfs.items():
            offset = max(0, len(data) - 60)
            for p in patterns[f"{tf}m"]:
                p["index"] += offset
        spot = float(bar["c"])
        chain = analyze_chain(self.raw_chain(i), spot)
        news = _replay_news(self.d, bar_dt, spot, self.prior["close"])
        session = session_phase(bar_dt)
        risk = event_risk(news, self.data["vix"], session, self.d)
        regime = vix_regime(self.data["vix"], self.data.get("vix_change_pct"))
        ctx = {
            "reference": "spot", "reference_price": spot,
            "nearest": nearest_level(spot, self.pivots["levels"]),
            "in_band": levels_in_band(spot, self.pivots["levels"], 22.0),
            "band_points": 22.0,
        }
        exp_dt = datetime.fromisoformat(self.expiry_meta["date"])
        basis = max(4.0, (exp_dt.date() - self.d).days * spot * 0.00025)
        day_high = max(c["h"] for c in candles_1m)
        day_low = min(c["l"] for c in candles_1m)
        is_real = self.data["source"] == "yfinance"
        source_label = "Historical replay · real spot 1m" if is_real else f"Historical replay · {self.data['scenario']} session"
        feed = {
            "ok": True,
            "severity": "warn",
            "feed_label": "REPLAY · PIT",
            "spot_age_s": 0.0,
            "chain_age_s": 0.0,
            "reason": f"Point-in-time replay tick {bar_dt.strftime('%H:%M')} IST. Only information available at this timestamp is used.",
        }
        snap = {
            "meta": {
                "source": f"replay_{self.data['source']}",
                "source_label": source_label,
                "simulated": True,
                "scenario": self.data.get("scenario"),
                "now_ist": bar_dt.isoformat(),
                "real_ist": datetime.now(IST).isoformat(),
                "trading_date": self.d.isoformat(),
                "live_error": None,
                "feed_health": feed,
                "pivot_ref": "spot",
                "data_note": self.data.get("data_note"),
                "replay": {
                    "date": self.d.isoformat(),
                    "bar_index": i,
                    "bar_time": bar_dt.isoformat(),
                    "info_cutoff": bar_dt.isoformat(),
                    "bars_visible": i + 1,
                    "lookahead": False,
                    "option_surface": "causal_reconstructed",
                    "spot_source": self.data["source"],
                },
            },
            "spot": {
                "price": round(spot, 2),
                "change": round(spot - self.data["open"], 2),
                "change_pct": round((spot - self.data["open"]) / self.data["open"] * 100, 2),
                "open": self.data["open"],
                "high": round(day_high, 2),
                "low": round(day_low, 2),
                "prev_close": self.prior["close"],
            },
            "futures": {
                "price": round(spot + basis, 2),
                "change_pct": round((spot + basis - self.prior["close"]) / self.prior["close"] * 100, 2),
                "basis": round(basis, 2),
            },
            "vix": {
                "level": self.data["vix"],
                "change_pct": self.data.get("vix_change_pct"),
                "regime": regime,
            },
            "session": session,
            "expiry": self.expiry_meta,
            "expiries": nifty_expiries(self.d, 5),
            "candles": {f"{tf}m": data for tf, data in tfs.items()},
            "scalp_candles": {f"{tf}m": warm_tfs[tf] for tf in (1, 3, 5)},
            "indicators": indicators,
            "patterns": patterns,
            "pivots": {
                "day": self.pivots,
                "weekly": self.weekly_pivots,
                "context": ctx,
            },
            "option_chain": chain,
            "news": {
                "items": news,
                "source": "replay",
                "fetched_at": bar_dt.isoformat(),
                "event_risk": risk,
            },
            "event_risk": risk,
            "regime": regime,
            "warnings": [
                {
                    "level": "warn",
                    "text": (
                        "Historical replay: point-in-time snapshot, no future bars/OI/news. "
                        "Options are reconstructed causally with Black-Scholes and a causal OI model."
                    ),
                }
            ],
        }
        from backend.market.sentiment import market_sentiment
        snap["sentiment"] = market_sentiment(snap)
        return snap

    def decision_info(self, snap: dict[str, Any]) -> dict[str, Any]:
        ind = (snap.get("indicators") or {}).get("5m") or {}
        htf = (snap.get("indicators") or {}).get("15m") or {}
        sent = snap.get("sentiment") or {}
        chain = snap.get("option_chain") or {}
        pat = None
        pats = (snap.get("patterns") or {}).get("5m") or []
        if pats:
            last = max(pats, key=lambda p: (p.get("strength", 0), p.get("index", 0)))
            pat = last.get("name")
        return {
            "spot": snap["spot"]["price"],
            "vix": snap["vix"]["level"],
            "session": snap["session"]["label"],
            "pcr": chain.get("pcr"),
            "max_pain": chain.get("max_pain"),
            "support_wall": (chain.get("walls") or {}).get("support_strike"),
            "resistance_wall": (chain.get("walls") or {}).get("resistance_strike"),
            "nearest_level": ((snap.get("pivots") or {}).get("context") or {}).get("nearest"),
            "adx": (ind.get("adx") or {}).get("adx"),
            "atr": ind.get("atr14"),
            "rsi": ind.get("rsi14"),
            "vwap": (ind.get("vwap") or {}).get("vwap"),
            "ema_alignment": ind.get("ema_alignment"),
            "volume_z": ind.get("volume_z"),
            "pattern": pat,
            "event_risk": (snap.get("event_risk") or {}).get("level"),
            "feed": (snap.get("meta") or {}).get("feed_health", {}).get("feed_label"),
            "sentiment_score": sent.get("score"),
            "sentiment_label": sent.get("label"),
            "sentiment_source": sent.get("source"),
            "htf_ema": htf.get("ema_alignment"),
            "htf_rsi": htf.get("rsi14"),
            "anchor": (ind.get("vwap") or {}).get("vwap"),
            "anchor_proxy": (ind.get("vwap") or {}).get("proxy"),
            "volume_proxy": "equal_weight" if (ind.get("vwap") or {}).get("proxy") else "volume",
            "bars_visible": ((snap.get("meta") or {}).get("replay") or {}).get("bars_visible"),
            "info_cutoff": ((snap.get("meta") or {}).get("replay") or {}).get("info_cutoff"),
        }
