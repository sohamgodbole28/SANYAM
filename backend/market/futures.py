"""Front-month Nifty futures instrument resolution and intraday candles.

The scalping methodology uses Nifty spot for EMA/RSI/ADX/ATR signals, but Nifty
spot (an index) has no real volume. VWAP and volume confirmation therefore come
from the current-month Nifty futures contract, as recommended in the scalping
spec.

Everything here is read-only and best-effort: if the instruments master or the
futures candle endpoint is unavailable, callers fall back to the spot proxy and
label the source honestly.
"""

from __future__ import annotations

import gzip
import json
import logging
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.market import upstox
from backend.market.calendar import IST, previous_trading_day

log = logging.getLogger(__name__)

_UNIVERSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
_CACHE_FILE = Path("data/instruments_nse.json")
_UNIVERSE_TTL = 6 * 3600.0
_CANDLE_TTL = 5.0
_HIST_CACHE: dict[str, list[dict[str, Any]]] = {}

_state: dict[str, Any] = {
    "universe_ts": 0.0,
    "contract": None,
    "candles": [],
    "candles_ts": 0.0,
    "error": None,
}


def _load_universe() -> list[dict[str, Any]]:
    now = time.time()
    if _state.get("universe") and now - float(_state.get("universe_ts") or 0) < _UNIVERSE_TTL:
        return _state["universe"]
    if _CACHE_FILE.exists() and now - _CACHE_FILE.stat().st_mtime < _UNIVERSE_TTL:
        try:
            rows = json.loads(_CACHE_FILE.read_text())
            if isinstance(rows, list) and rows:
                _state["universe"] = rows
                _state["universe_ts"] = now
                return rows
        except Exception:
            pass
    try:
        import httpx

        with httpx.Client(timeout=25, follow_redirects=True) as client:
            resp = client.get(_UNIVERSE_URL, headers={"User-Agent": "NiftySignal/1.0"})
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")
        raw = resp.content
        try:
            raw = gzip.decompress(raw)
        except Exception:
            pass
        rows = json.loads(raw.decode("utf-8"))
        if not isinstance(rows, list):
            raise RuntimeError("instrument master is not a list")
        _CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_FILE.write_text(json.dumps(rows))
        _state["universe"] = rows
        _state["universe_ts"] = now
        _state["error"] = None
        return rows
    except Exception as exc:
        _state["error"] = f"instruments: {exc}"
        log.info("Nifty futures instrument master unavailable: %s", exc)
        return _state.get("universe") or []


def front_month_contract(trade_date: datetime | None = None) -> dict[str, Any] | None:
    """Resolve the nearest unexpired NIFTY futures contract."""
    now = trade_date or datetime.now(IST)
    now_ms = int(now.astimezone(timezone.utc).timestamp() * 1000)
    rows = _load_universe()
    candidates = []
    for row in rows:
        if row.get("segment") != "NSE_FO" or row.get("instrument_type") != "FUT":
            continue
        symbol = str(row.get("trading_symbol") or "")
        # Exact Nifty futures only (exclude NIFTYFPI / NIFTYNXT50 / BANKNIFTY).
        if not (symbol == "NIFTY FUT" or symbol.startswith("NIFTY FUT ")):
            continue
        exp = row.get("expiry")
        if not exp or int(exp) < now_ms:
            continue
        candidates.append({
            "instrument_key": row.get("instrument_key"),
            "trading_symbol": symbol,
            "expiry_ms": int(exp),
            "expiry": datetime.fromtimestamp(int(exp) / 1000, IST).date().isoformat(),
        })
    if not candidates:
        return None
    candidates.sort(key=lambda c: c["expiry_ms"])
    return candidates[0]


def _fetch_candles() -> list[dict[str, Any]]:
    contract = front_month_contract()
    if not contract:
        return []
    key = str(contract.get("instrument_key") or "")
    if not key:
        return []
    encoded = urllib.parse.quote(key, safe="")
    data = upstox._get(f"/v3/historical-candle/intraday/{encoded}/minutes/1")
    rows = ((data.get("data") or {}).get("candles")) or []
    return upstox._candles(rows)


def fetch_historical_1m(d: Any) -> list[dict[str, Any]]:
    """Prior-session futures candles, used to warm EMA/ADX/RSI at the open."""
    iso = str(d)[:10]
    if iso in _HIST_CACHE:
        return _HIST_CACHE[iso]
    contract = front_month_contract()
    if not contract:
        return []
    key = str(contract.get("instrument_key") or "")
    if not key:
        return []
    encoded = urllib.parse.quote(key, safe="")
    data = upstox._get(f"/v3/historical-candle/{encoded}/minutes/1/{iso}/{iso}")
    out = upstox._candles(((data.get("data") or {}).get("candles")))
    _HIST_CACHE[iso] = out
    return out


def snapshot(force: bool = False) -> dict[str, Any]:
    """Cached front-month futures quote + intraday 1m candles (with volume)."""
    now = time.time()
    contract = front_month_contract()
    if not contract:
        return {"available": False, "error": _state.get("error") or "no Nifty futures contract", "candles": []}
    history: list[dict[str, Any]] = []
    try:
        history = fetch_historical_1m(previous_trading_day(datetime.now(IST).date()))
    except Exception as exc:
        log.debug("futures history unavailable: %s", exc)
    if not force and _state.get("candles") and now - float(_state.get("candles_ts") or 0) < _CANDLE_TTL:
        return {
            "available": True,
            "contract": contract,
            "candles": _state["candles"],
            "history": history,
            "price": float(_state["candles"][-1]["c"]) if _state["candles"] else None,
        }
    try:
        candles = _fetch_candles()
        _state["candles"] = candles
        _state["candles_ts"] = now
        _state["error"] = None
        return {
            "available": bool(candles),
            "contract": contract,
            "candles": candles,
            "history": history,
            "price": float(candles[-1]["c"]) if candles else None,
        }
    except Exception as exc:
        _state["error"] = f"futures candles: {exc}"
        log.info("Nifty futures candles unavailable: %s", exc)
        candles = _state.get("candles") or []
        return {
            "available": bool(candles),
            "contract": contract,
            "candles": candles,
            "history": history,
            "price": float(candles[-1]["c"]) if candles else None,
            "error": _state.get("error"),
        }
