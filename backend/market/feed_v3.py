"""Upstox Market Data Feed V3 client.

The REST feed is snapshot-based; this module keeps one WebSocket connection to
Upstox, decodes the protobuf feed, and publishes:

* the live Nifty index quote (including pre-open / auction prices),
* rolling 1m candles built from ticks, aggregated to 3m/5m/15m,
* live ATM option quotes (LTP, bid/ask, OI, IV and Greeks).

It is read-only. No order endpoint is touched. The connection is optional: the
rest of the app keeps working on the REST snapshot whenever the feed is down.
"""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
import threading
import time
from datetime import datetime
from typing import Any

try:
    import websockets
except Exception:  # pragma: no cover - optional dependency
    websockets = None  # type: ignore[assignment]

try:
    from backend.market import MarketDataFeedV3_pb2 as pb
except Exception:  # pragma: no cover - optional dependency
    pb = None  # type: ignore[assignment]

from backend.market import upstox
from backend.market.calendar import IST, session_phase

log = logging.getLogger(__name__)
NIFTY_KEY = "NSE_INDEX|Nifty 50"
MAX_KEYS = 1800


def _fmt_time(ts: int) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%H:%M")


class FeedV3:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._task: asyncio.Task | None = None
        self._ws = None
        self._stopping = False
        self._seeded = False
        self._index: dict[str, Any] = {}
        self._candles_1m: list[dict[str, Any]] = []
        self._current: dict[str, Any] | None = None
        self._option_ticks: dict[str, dict[str, Any]] = {}
        self._option_keys: set[str] = set()
        self._subscribed: set[str] = set()
        self._last_tick_mono = 0.0
        self._status: dict[str, Any] = {
            "enabled": bool(websockets is not None and pb is not None),
            "connected": False,
            "mode": "v3",
            "subscribed": 0,
            "options": 0,
            "reconnects": 0,
            "last_error": None,
            "market_status": {},
            "last_message_ts": None,
        }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if websockets is None or pb is None:
            self._set_status(
                connected=False,
                last_error="Feed V3 dependencies are missing. Run ./setup.sh to install websockets and protobuf.",
            )
            return
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stopping = True
        ws = self._ws
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except Exception:
                pass
        with self._lock:
            self._status["connected"] = False

    def _set_status(self, **patch: Any) -> None:
        with self._lock:
            self._status.update(patch)

    async def _run(self) -> None:
        backoff = 3
        while not self._stopping:
            try:
                if not upstox.configured():
                    self._set_status(connected=False, last_error="Upstox token not configured.")
                    await asyncio.sleep(20)
                    continue
                await self._seed()
                await self._stream()
                backoff = 3
            except asyncio.CancelledError:
                break
            except Exception as exc:
                with self._lock:
                    self._status["connected"] = False
                    self._status["last_error"] = f"{type(exc).__name__}: {exc}"
                    self._status["reconnects"] = int(self._status.get("reconnects") or 0) + 1
                log.warning("Market Data Feed V3: %s", exc)
                await asyncio.sleep(backoff)
                backoff = min(30, backoff * 2)

    async def _seed(self) -> None:
        if self._seeded:
            return
        try:
            rows = await asyncio.to_thread(upstox.fetch_intraday_1m)
            today = datetime.now(IST).date()
            rows = [
                c for c in rows
                if datetime.fromtimestamp(int(c["t"]), IST).date() == today
            ]
            with self._lock:
                self._candles_1m = rows[-1200:]
            self._seeded = True
        except Exception as exc:
            log.debug("feed seed failed: %s", exc)

    async def _stream(self) -> None:
        auth = await asyncio.to_thread(upstox._get, "/v3/feed/market-data-feed/authorize")
        data = auth.get("data") or {}
        uri = data.get("authorized_redirect_uri") or data.get("authorizedRedirectUri")
        if not uri:
            raise RuntimeError("Upstox did not return a feed redirect URI.")
        # The authorized host presents a valid certificate; keep normal TLS
        # verification (the official sample disables it, we do not need to).
        ssl_context = ssl.create_default_context()
        async with websockets.connect(
            uri,
            ssl=ssl_context,
            open_timeout=15,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=20,
            max_size=2**23,
        ) as ws:
            self._ws = ws
            self._set_status(connected=True, last_error=None)
            with self._lock:
                self._subscribed = set()
            await asyncio.sleep(0.5)
            await self._sync_subscriptions(ws)
            while not self._stopping:
                raw: bytes | None = None
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                except asyncio.TimeoutError:
                    raw = None
                if raw:
                    try:
                        self._handle(raw)
                    except Exception as exc:
                        log.debug("feed decode failed: %s", exc)
                await self._sync_subscriptions(ws)

    async def _sync_subscriptions(self, ws) -> None:
        with self._lock:
            wanted = {NIFTY_KEY, *self._option_keys}
            if len(wanted) > MAX_KEYS:
                wanted = {NIFTY_KEY, *sorted(self._option_keys)[: MAX_KEYS - 1]}
            add = wanted - self._subscribed
            remove = self._subscribed - wanted
        if add:
            await ws.send(json.dumps({
                "guid": f"sub-{int(time.time() * 1000)}",
                "method": "sub",
                "data": {"mode": "full", "instrumentKeys": sorted(add)},
            }).encode("utf-8"))
        if remove:
            await ws.send(json.dumps({
                "guid": f"unsub-{int(time.time() * 1000)}",
                "method": "unsub",
                "data": {"instrumentKeys": sorted(remove)},
            }).encode("utf-8"))
        if add or remove:
            with self._lock:
                self._subscribed = (self._subscribed | add) - remove
                self._status["subscribed"] = len(self._subscribed)
                self._status["options"] = len(self._option_keys)

    # ------------------------------------------------------------------
    # Decode
    # ------------------------------------------------------------------
    def _handle(self, raw: bytes) -> None:
        msg = pb.FeedResponse()
        msg.ParseFromString(raw)
        now_ms = int(msg.currentTs or time.time() * 1000)
        market_status: dict[str, str] = {}
        if msg.HasField("marketInfo"):
            for segment, value in msg.marketInfo.segmentStatus.items():
                try:
                    market_status[segment] = pb.MarketStatus.Name(value)
                except Exception:
                    market_status[segment] = str(value)
        with self._lock:
            self._last_tick_mono = time.monotonic()
            self._status["last_message_ts"] = now_ms / 1000
            if market_status:
                self._status["market_status"] = market_status
        for key, feed in msg.feeds.items():
            try:
                if key == NIFTY_KEY:
                    self._handle_index(feed, now_ms)
                else:
                    self._handle_option(key, feed, now_ms)
            except Exception as exc:
                log.warning("feed parse failed for %s: %s", key, exc)

    def _handle_index(self, feed, now_ms: int) -> None:
        ltpc = None
        ohlc_rows = []
        if feed.HasField("fullFeed"):
            full = feed.fullFeed
            if full.HasField("indexFF"):
                ltpc = full.indexFF.ltpc
                ohlc_rows = list(full.indexFF.marketOHLC.ohlc)
            elif full.HasField("marketFF"):
                ltpc = full.marketFF.ltpc
                ohlc_rows = list(full.marketFF.marketOHLC.ohlc)
        elif feed.HasField("ltpc"):
            ltpc = feed.ltpc
        if ltpc is None:
            return
        ltp = float(ltpc.ltp or 0)
        iep = 0.0
        try:
            if ltpc.HasField("iep"):
                iep = float(ltpc.iep.value or 0)
        except Exception:
            iep = 0.0
        if ltp <= 0 and iep > 0:
            ltp = iep
        cp = float(ltpc.cp or 0)
        day = next((o for o in ohlc_rows if o.interval == "1d"), None)
        i1 = next((o for o in ohlc_rows if o.interval == "I1"), None)
        ts = int(ltpc.ltt or now_ms) / 1000.0
        with self._lock:
            self._index = {
                "ltp": ltp,
                "cp": cp,
                "ts": ts,
                "day": {
                    "open": float(day.open) if day else ltp,
                    "high": float(day.high) if day else ltp,
                    "low": float(day.low) if day else ltp,
                    "close": float(day.close) if day else ltp,
                    "volume": int(day.vol or 0) if day else 0,
                } if day else {},
            }
            if i1 is not None:
                self._upsert_1m({
                    "t": int(i1.ts // 1000),
                    "time": _fmt_time(int(i1.ts // 1000)),
                    "o": float(i1.open), "h": float(i1.high),
                    "l": float(i1.low), "c": float(i1.close),
                    "v": int(i1.vol or 0),
                })
            self._update_current(ltp, now_ms)

    def _handle_option(self, key: str, feed, now_ms: int) -> None:
        ltpc = None
        greeks = None
        depth = None
        oi = 0.0
        iv = 0.0
        vtt = 0
        if feed.HasField("fullFeed"):
            full = feed.fullFeed
            if full.HasField("marketFF"):
                mf = full.marketFF
                ltpc = mf.ltpc
                greeks = mf.optionGreeks
                depth = mf.marketLevel.bidAskQuote
                oi = float(mf.oi or 0)
                iv = float(mf.iv or 0)
                vtt = int(mf.vtt or 0)
        elif feed.HasField("firstLevelWithGreeks"):
            fl = feed.firstLevelWithGreeks
            ltpc = fl.ltpc
            greeks = fl.optionGreeks
            depth = [fl.firstDepth] if fl.firstDepth else []
            oi = float(fl.oi or 0)
            iv = float(fl.iv or 0)
            vtt = int(fl.vtt or 0)
        elif feed.HasField("ltpc"):
            ltpc = feed.ltpc
        if ltpc is None:
            return
        first = depth[0] if depth else None
        bid = float(first.bidP or 0) if first else 0.0
        ask = float(first.askP or 0) if first else 0.0
        bid_qty = int(first.bidQ or 0) if first else 0
        ask_qty = int(first.askQ or 0) if first else 0
        with self._lock:
            self._option_ticks[key] = {
                "ltp": float(ltpc.ltp or 0),
                "cp": float(ltpc.cp or 0),
                "ltt": int(ltpc.ltt or now_ms),
                "bid": bid, "ask": ask,
                "bid_qty": bid_qty, "ask_qty": ask_qty,
                "oi": oi, "iv": iv, "volume": vtt,
                "delta": float(getattr(greeks, "delta", 0) or 0) if greeks else 0.0,
                "gamma": float(getattr(greeks, "gamma", 0) or 0) if greeks else 0.0,
                "theta": float(getattr(greeks, "theta", 0) or 0) if greeks else 0.0,
                "vega": float(getattr(greeks, "vega", 0) or 0) if greeks else 0.0,
                "ts": now_ms / 1000.0,
            }

    # ------------------------------------------------------------------
    # Candles
    # ------------------------------------------------------------------
    def _upsert_1m(self, bar: dict[str, Any]) -> None:
        t = int(bar["t"])
        bars = [b for b in self._candles_1m if int(b["t"]) != t]
        bars.append(bar)
        bars.sort(key=lambda b: b["t"])
        self._candles_1m = bars[-1200:]

    def _find_1m(self, t: int) -> dict[str, Any] | None:
        for bar in reversed(self._candles_1m):
            if int(bar["t"]) == t:
                return bar
        return None

    def _update_current(self, ltp: float, now_ms: int) -> None:
        if ltp <= 0:
            return
        bucket = (now_ms // 60_000) * 60_000
        t = bucket // 1000
        if self._current is None or int(self._current["t"]) != t:
            prior = self._find_1m(t)
            if prior:
                self._current = {
                    "t": t, "time": _fmt_time(t),
                    "o": prior["o"], "h": max(prior["h"], ltp),
                    "l": min(prior["l"], ltp), "c": ltp, "v": prior.get("v", 0),
                }
            else:
                self._current = {
                    "t": t, "time": _fmt_time(t),
                    "o": ltp, "h": ltp, "l": ltp, "c": ltp, "v": 0,
                }
        else:
            self._current["h"] = max(self._current["h"], ltp)
            self._current["l"] = min(self._current["l"], ltp)
            self._current["c"] = ltp
        self._upsert_1m(self._current)

    def _aggregate(self, seconds: int) -> list[dict[str, Any]]:
        out: dict[int, dict[str, Any]] = {}
        for c in self._candles_1m:
            t = int(c["t"]) - int(c["t"]) % seconds
            bar = out.get(t)
            if bar is None:
                out[t] = {
                    "t": t, "time": _fmt_time(t),
                    "o": c["o"], "h": c["h"], "l": c["l"],
                    "c": c["c"], "v": c.get("v", 0),
                }
            else:
                bar["h"] = max(bar["h"], c["h"])
                bar["l"] = min(bar["l"], c["l"])
                bar["c"] = c["c"]
                bar["v"] += c.get("v", 0)
        return [out[k] for k in sorted(out)]

    # ------------------------------------------------------------------
    # Public views
    # ------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._index:
                return None
            age = max(0.0, time.monotonic() - self._last_tick_mono)
            index = dict(self._index)
            candles = [dict(c) for c in self._candles_1m]
        if not candles:
            return None
        ts = float(index.get("ts") or 0)
        return {
            "fresh": age <= 8.0,
            "age_s": round(age, 2),
            "spot": float(index.get("ltp") or 0),
            "prev_close": float(index.get("cp") or 0),
            "ts": int(ts),
            "day": dict(index.get("day") or {}),
            "candles_1m": candles,
        }

    def live_payload(self) -> dict[str, Any] | None:
        snap = self.snapshot()
        if not snap:
            return None
        now = datetime.now(IST)
        price = snap["spot"]
        prev = snap["prev_close"] or price
        change = price - prev
        day = snap.get("day") or {}
        age = snap["age_s"]
        return {
            "event": "tick",
            "ts": now.isoformat(),
            "spot": {
                "price": round(price, 2),
                "change": round(change, 2),
                "change_pct": round((change / prev) * 100, 2) if prev else 0.0,
                "open": day.get("open"),
                "high": day.get("high"),
                "low": day.get("low"),
                "prev_close": prev,
            },
            "candles": {
                "1m": self._aggregate(60),
                "3m": self._aggregate(180),
                "5m": self._aggregate(300),
                "15m": self._aggregate(900),
            },
            "session": session_phase(now),
            "feed_health": {
                "ok": snap["fresh"],
                "severity": "ok" if snap["fresh"] else "warn",
                "feed_label": f"FEED V3 <{max(1, int(age) + 1)}s",
                "spot_age_s": age,
                "reason": "Upstox Market Data Feed V3 (tick stream).",
            },
            "feed_v3": self.status(),
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            out = dict(self._status)
            age = max(0.0, time.monotonic() - self._last_tick_mono) if self._last_tick_mono else None
            out["last_tick_age_s"] = round(age, 2) if age is not None else None
            out["candles_1m"] = len(self._candles_1m)
            out["index_ready"] = bool(self._index)
            out["spot"] = self._index.get("ltp") if self._index else None
            out["last_candle"] = self._candles_1m[-1] if self._candles_1m else None
            return out

    def overlay_snapshot(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Refresh a (possibly cached) REST snapshot with the live feed.

        The base chain/VIX/news can be a few seconds old; index price, candles
        and ATM option quotes are replaced on every call so fast decision scans
        do not need a full REST fetch each time.
        """
        chain = raw.get("option_chain")
        if chain:
            self.apply_chain(chain)
            self.update_option_keys(chain)
        raw["feed_v3"] = self.status()
        snap = self.snapshot()
        if not snap or not snap.get("fresh") or not snap.get("spot"):
            return raw
        price = float(snap["spot"])
        prev = float(snap.get("prev_close") or price)
        raw["spot"] = round(price, 2)
        raw["spot_change"] = round(price - prev, 2)
        raw["spot_change_pct"] = round((price - prev) / prev * 100, 2) if prev else 0.0
        raw["prev_close"] = prev
        day = snap.get("day") or {}
        if day:
            raw["day_open"] = day.get("open") or raw.get("day_open")
            raw["day_high"] = day.get("high") or raw.get("day_high")
            raw["day_low"] = day.get("low") or raw.get("day_low")
        candles = snap.get("candles_1m") or []
        if candles:
            raw["candles_1m"] = candles
            try:
                raw["trading_date"] = datetime.fromtimestamp(int(candles[-1]["t"]), IST).date().isoformat()
            except Exception:
                pass
        timestamps = dict(raw.get("timestamps") or {})
        timestamps["spot"] = snap.get("ts") or time.time()
        raw["timestamps"] = timestamps
        raw["source"] = "upstox"
        raw["source_label"] = "Upstox V3"
        return raw

    # ------------------------------------------------------------------
    # Option overlay
    # ------------------------------------------------------------------
    def update_option_keys(self, chain: dict[str, Any]) -> None:
        spot = float(chain.get("spot") or 0)
        rows = chain.get("strikes") or []
        if not rows:
            return
        picked = sorted(rows, key=lambda r: abs(float(r.get("strike") or 0) - spot))[:21]
        keys: set[str] = set()
        for row in picked:
            for side in ("ce", "pe"):
                key = (row.get(side) or {}).get("instrument_key")
                if key:
                    keys.add(str(key))
        with self._lock:
            if keys != self._option_keys:
                self._option_keys = keys

    def apply_chain(self, chain: dict[str, Any]) -> None:
        with self._lock:
            ticks = dict(self._option_ticks)
        if not ticks:
            return
        now = time.time()
        for row in chain.get("strikes") or []:
            for side in ("ce", "pe"):
                leg = row.get(side)
                if not leg:
                    continue
                key = leg.get("instrument_key")
                tick = ticks.get(str(key)) if key else None
                if not tick or now - float(tick.get("ts") or 0) > 20:
                    continue
                ltp = float(tick.get("ltp") or 0)
                bid = float(tick.get("bid") or 0)
                ask = float(tick.get("ask") or 0)
                if ltp <= 0:
                    continue
                if bid <= 0:
                    bid = ltp
                if ask <= 0:
                    ask = ltp
                mid = (bid + ask) / 2 if bid and ask else ltp
                cp = float(tick.get("cp") or 0)
                prev_oi = float(leg.get("prev_oi") or 0)
                oi = float(tick.get("oi") or 0)
                iv = float(tick.get("iv") or 0)
                leg.update({
                    "ltp": round(ltp, 2),
                    "bid": round(bid, 2),
                    "ask": round(ask, 2),
                    "mid": round(mid, 2),
                    "spread_pct": round((ask - bid) / mid * 100, 3) if mid > 0 and ask >= bid else 999.0,
                    "bid_qty": int(tick.get("bid_qty") or 0),
                    "ask_qty": int(tick.get("ask_qty") or 0),
                    "oi": int(oi),
                    "chg_oi": int(oi - prev_oi),
                    "volume": int(tick.get("volume") or 0),
                    "iv": round(iv * 100 if 0 < iv <= 3 else iv, 2),
                    "delta": round(float(tick.get("delta") or 0), 4),
                    "gamma": round(float(tick.get("gamma") or 0), 6),
                    "theta": round(float(tick.get("theta") or 0), 2),
                    "change_pct": round((ltp - cp) / cp * 100, 2) if cp else leg.get("change_pct"),
                    "feed": "v3",
                })


feed_v3 = FeedV3()
