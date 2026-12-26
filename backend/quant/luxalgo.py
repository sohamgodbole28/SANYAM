"""LuxAlgo Smart Money Concepts (SMC) engine — independent of Sanyam.

This module implements the concepts from the 2026 LuxAlgo Smart Money
Concepts setting walk-through:

* internal and swing market structure (BOS / CHoCH),
* coloured-candle trend from structure,
* internal and swing order blocks (ATR filter, high/low or close mitigation),
* equal highs / equal lows (bar confirmation + sensitivity),
* fair value gaps with an automatic ATR size threshold,
* daily / weekly / monthly highs & lows,
* premium / discount / equilibrium zones,
* confluence filter and 2:1 (scalp) / 3:1 (swing) reward:risk.

It reads only price candles and option-chain quotes for contract execution.
It never imports the Sanyam pivot/EMA/scalp engine, and its results are
tagged ``engine_mode="luxalgo"`` so both decision streams stay isolated.
Paper only; this module never places a real order.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

from backend.config import NIFTY_LOT_SIZE
from backend.market.calendar import IST
from backend.quant.lux_config import lux_config
from backend.quant.microstructure import charge_gate, expiry_gate
from backend.quant.optionchain import premium_candidates
from backend.quant.sizing import size_scalp_position

ENGINE_MODE = "luxalgo"
ENGINE_LABEL = "LuxAlgo SMC"


def _f(x: Any, default: float = 0.0) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _weight(cfg: dict[str, Any], name: str, default: float) -> int | float:
    weights = cfg.get("weights") if isinstance(cfg.get("weights"), dict) else {}
    value = _f(weights.get(name), default)
    return int(value) if float(value).is_integer() else round(value, 2)


def _tier_for(score: Any, cfg: dict[str, Any]) -> str:
    s = _f(score)
    if s >= _f(cfg.get("tier_a_min"), 75.0):
        return "A"
    if s >= _f(cfg.get("tier_b_min"), 60.0):
        return "B"
    if s >= _f(cfg.get("tier_c_min"), 45.0):
        return "C"
    return "D"


def _r(x: Any, n: int = 2) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
        if not math.isfinite(v):
            return None
        return round(v, n)
    except Exception:
        return None


def _hm(value: Any) -> int | None:
    if not value:
        return None
    try:
        parts = str(value).split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def _in_windows(now_hm: int | None, windows: list) -> bool:
    if now_hm is None:
        return False
    for win in windows or []:
        try:
            a, b = _hm(win[0]), _hm(win[1])
        except Exception:
            continue
        if a is not None and b is not None and a <= now_hm <= b:
            return True
    return False


def _entry_window(session: dict[str, Any]) -> dict[str, str]:
    now_hm = _hm(session.get("ist_time")) or (datetime.now(IST).hour * 60 + datetime.now(IST).minute)
    start = max(9 * 60 + 15, (now_hm // 5) * 5)
    end = min(15 * 60 + 20, start + 15)
    sh, sm = divmod(start, 60)
    eh, em = divmod(end, 60)
    return {"start": f"{sh:02d}:{sm:02d}", "end": f"{eh:02d}:{em:02d}",
            "label": f"{sh:02d}:{sm:02d} – {eh:02d}:{em:02d} IST"}


# ---------------------------------------------------------------------------
# Candle preparation
# ---------------------------------------------------------------------------
def _bucket_ts(ts: float, minutes: int) -> int:
    dt = datetime.fromtimestamp(float(ts), IST)
    day_start = dt.replace(hour=9, minute=15, second=0, microsecond=0)
    delta = int((dt - day_start).total_seconds() // 60)
    if delta < 0:
        return int(ts) - int(ts) % (minutes * 60)
    return int(day_start.timestamp()) + (delta // minutes) * minutes * 60


def _resample(bars: list[dict[str, Any]], minutes: int) -> list[dict[str, Any]]:
    buckets: dict[int, dict[str, Any]] = {}
    for c in bars or []:
        try:
            t = float(c["t"])
            bt = _bucket_ts(t, minutes)
            o, h, l, cl = _f(c["o"]), _f(c["h"]), _f(c["l"]), _f(c["c"])
            v = _f(c.get("v"))
        except Exception:
            continue
        b = buckets.get(bt)
        if b is None:
            dt = datetime.fromtimestamp(bt, IST)
            buckets[bt] = {"t": bt, "time": dt.strftime("%H:%M"),
                           "o": o, "h": h, "l": l, "c": cl, "v": v, "bars": 1}
        else:
            b["h"] = max(b["h"], h)
            b["l"] = min(b["l"], l)
            b["c"] = cl
            b["v"] += v
            b["bars"] += 1
    return [buckets[k] for k in sorted(buckets)]


def _drop_forming(snap: dict[str, Any], bars: list[dict[str, Any]], minutes: int) -> list[dict[str, Any]]:
    """Keep completed bars only when the snapshot clock is available."""
    meta = snap.get("meta") or {}
    if not bars:
        return []
    if bool(meta.get("simulated")) or bool(meta.get("replay")):
        return list(bars)
    try:
        now_iso = meta.get("now_ist") or meta.get("real_ist")
        if not now_iso:
            return list(bars)
        now_ts = datetime.fromisoformat(str(now_iso)).timestamp()
        last_t = float(bars[-1]["t"])
        if now_ts < last_t + minutes * 60 - 2:
            return list(bars[:-1]) or list(bars)
    except Exception:
        pass
    return list(bars)


def _primary_series(snap: dict[str, Any], cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    tf = str(cfg.get("timeframe") or "5m")
    tf_min = {"1m": 1, "3m": 3, "5m": 5, "15m": 15}.get(tf, 5)
    warm = (snap.get("scalp_candles") or {}).get(tf) or []
    current = (snap.get("candles") or {}).get(tf) or []
    bars = warm if len(warm) >= len(current) and len(warm) >= 30 else current
    return _drop_forming(snap, bars, tf_min), tf_min


def _htf_series(snap: dict[str, Any], primary: list[dict[str, Any]], tf_min: int,
                cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    htf = str(cfg.get("htf") or "15m")
    htf_min = {"5m": 5, "15m": 15, "30m": 30, "1h": 60}.get(htf, 15)
    if primary:
        factor = max(1, htf_min // max(tf_min, 1))
        bars = primary if factor == 1 else _resample(primary, htf_min)
        if len(bars) >= 12:
            return _drop_forming(snap, bars, htf_min), htf_min
    fallback = (snap.get("candles") or {}).get(htf) or []
    return _drop_forming(snap, fallback, htf_min), htf_min


# ---------------------------------------------------------------------------
# Indicator primitives
# ---------------------------------------------------------------------------
def _atr_series(bars: list[dict[str, Any]], period: int = 14) -> list[float]:
    period = max(2, int(period or 14))
    n = len(bars)
    if n == 0:
        return []
    trs: list[float] = []
    out: list[float] = []
    for i, b in enumerate(bars):
        prev_c = _f(bars[i - 1]["c"]) if i else _f(b["c"])
        tr = max(_f(b["h"]) - _f(b["l"]),
                 abs(_f(b["h"]) - prev_c),
                 abs(_f(b["l"]) - prev_c))
        trs.append(max(tr, 0.01))
        if len(trs) > period:
            trs.pop(0)
        out.append(sum(trs) / len(trs))
    return out


def _swing_points(bars: list[dict[str, Any]], length: int) -> list[dict[str, Any]]:
    length = max(1, int(length or 1))
    n = len(bars)
    points: list[dict[str, Any]] = []
    if n < 2 * length + 1:
        return points
    for i in range(length, n - length):
        hi = _f(bars[i]["h"])
        lo = _f(bars[i]["l"])
        left_hi = max(_f(bars[j]["h"]) for j in range(i - length, i))
        right_hi = max(_f(bars[j]["h"]) for j in range(i + 1, i + length + 1))
        left_lo = min(_f(bars[j]["l"]) for j in range(i - length, i))
        right_lo = min(_f(bars[j]["l"]) for j in range(i + 1, i + length + 1))
        if hi > left_hi and hi >= right_hi:
            points.append({"index": i, "price": hi, "kind": "high",
                           "t": bars[i]["t"], "time": bars[i].get("time")})
        if lo < left_lo and lo <= right_lo:
            points.append({"index": i, "price": lo, "kind": "low",
                           "t": bars[i]["t"], "time": bars[i].get("time")})
    return points


def _analyze_structure(bars: list[dict[str, Any]], length: int, atr: list[float],
                       cfg: dict[str, Any], kind: str) -> dict[str, Any]:
    n = len(bars)
    empty = {
        "kind": kind, "trend": "neutral", "events": [], "last_event": None,
        "last_bos": None, "last_choch": None, "swing_high": None, "swing_low": None,
        "swing_points": [], "order_blocks": [], "ready": False,
    }
    if n < 2 * length + 2:
        return empty
    points = _swing_points(bars, length)
    highs: dict[int, list[dict[str, Any]]] = {}
    lows: dict[int, list[dict[str, Any]]] = {}
    for p in points:
        confirm = p["index"] + length
        if confirm >= n:
            continue
        if p["kind"] == "high":
            highs.setdefault(confirm, []).append(p)
        else:
            lows.setdefault(confirm, []).append(p)

    events: list[dict[str, Any]] = []
    trend = "neutral"
    active_high: dict[str, Any] | None = None
    active_low: dict[str, Any] | None = None
    last_event_idx = -1

    for i, b in enumerate(bars):
        for p in highs.get(i, []):
            if p["index"] > last_event_idx and (active_high is None or p["index"] > active_high["index"]):
                active_high = p
        for p in lows.get(i, []):
            if p["index"] > last_event_idx and (active_low is None or p["index"] > active_low["index"]):
                active_low = p
        close = _f(b["c"])
        if active_high is not None and close > active_high["price"] + 1e-9:
            etype = "CHoCH" if trend in {"bearish", "neutral"} else "BOS"
            start = max(0, i - max(6, length * 3))
            origin_low = min(_f(bars[j]["l"]) for j in range(start, i + 1))
            ev = {
                "type": etype, "bias": "bullish", "level": _f(active_high["price"]),
                "level_index": int(active_high["index"]), "bar_index": i,
                "t": b["t"], "time": b.get("time"), "close": close,
                "origin_price": origin_low, "prev_trend": trend,
                "kind": kind, "atr": atr[i] if i < len(atr) else 0.0,
            }
            events.append(ev)
            trend = "bullish"
            last_event_idx = i
            active_high = None
        elif active_low is not None and close < active_low["price"] - 1e-9:
            etype = "CHoCH" if trend in {"bullish", "neutral"} else "BOS"
            start = max(0, i - max(6, length * 3))
            origin_high = max(_f(bars[j]["h"]) for j in range(start, i + 1))
            ev = {
                "type": etype, "bias": "bearish", "level": _f(active_low["price"]),
                "level_index": int(active_low["index"]), "bar_index": i,
                "t": b["t"], "time": b.get("time"), "close": close,
                "origin_price": origin_high, "prev_trend": trend,
                "kind": kind, "atr": atr[i] if i < len(atr) else 0.0,
            }
            events.append(ev)
            trend = "bearish"
            last_event_idx = i
            active_low = None

    # Most recent confirmed swing high/low for the dealing range.
    confirmed_highs = [p for p in points if p["kind"] == "high" and p["index"] + length < n]
    confirmed_lows = [p for p in points if p["kind"] == "low" and p["index"] + length < n]
    swing_high = confirmed_highs[-1] if confirmed_highs else None
    swing_low = confirmed_lows[-1] if confirmed_lows else None

    order_blocks = _build_order_blocks(bars, events, atr, cfg, kind)
    for ev in events:
        ev.pop("atr", None)
    return {
        "kind": kind, "trend": trend, "events": events[-12:],
        "all_event_count": len(events),
        "last_event": events[-1] if events else None,
        "last_bos": next((e for e in reversed(events) if e["type"] == "BOS"), None),
        "last_choch": next((e for e in reversed(events) if e["type"] == "CHoCH"), None),
        "swing_high": ({"price": swing_high["price"], "index": swing_high["index"],
                        "t": swing_high["t"], "time": swing_high.get("time")}
                       if swing_high else None),
        "swing_low": ({"price": swing_low["price"], "index": swing_low["index"],
                       "t": swing_low["t"], "time": swing_low.get("time")}
                      if swing_low else None),
        "swing_points": points[-24:],
        "order_blocks": order_blocks,
        "ready": True,
    }


def _build_order_blocks(bars: list[dict[str, Any]], events: list[dict[str, Any]],
                        atr: list[float], cfg: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    if kind == "internal" and not bool(cfg.get("internal_order_blocks", True)):
        return []
    if kind == "swing" and not bool(cfg.get("swing_order_blocks", True)):
        return []
    n = len(bars)
    out: list[dict[str, Any]] = []
    prev_event_idx = -1
    for ev_idx, ev in enumerate(events):
        i = int(ev["bar_index"])
        bias = ev["bias"]
        lookback_start = max(0, min(i - 1, max(prev_event_idx + 1, i - 12)))
        prev_event_idx = i
        ob_idx = None
        for j in range(i - 1, lookback_start - 1, -1):
            o, c = _f(bars[j]["o"]), _f(bars[j]["c"])
            if bias == "bullish" and c < o:
                ob_idx = j
                break
            if bias == "bearish" and c > o:
                ob_idx = j
                break
        if ob_idx is None:
            continue
        b = bars[ob_idx]
        low, high = _f(b["l"]), _f(b["h"])
        rng = high - low
        atr_val = atr[i] if i < len(atr) else (atr[-1] if atr else 0.0)
        if cfg.get("ob_filter", "atr") == "atr" and atr_val > 0:
            if rng < _f(cfg.get("ob_atr_min"), 0.35) * atr_val:
                continue
        touched = False
        touched_idx = None
        invalidated = False
        invalidated_idx = None
        mitigation = str(cfg.get("ob_mitigation") or "high_low")
        for k in range(i + 1, n):
            bb = bars[k]
            if bias == "bullish":
                if _f(bb["l"]) <= high:
                    touched = True
                    touched_idx = touched_idx if touched_idx is not None else k
                if (mitigation == "close" and _f(bb["c"]) < low) or (mitigation != "close" and _f(bb["l"]) < low):
                    invalidated = True
                    invalidated_idx = k
                    break
            else:
                if _f(bb["h"]) >= low:
                    touched = True
                    touched_idx = touched_idx if touched_idx is not None else k
                if (mitigation == "close" and _f(bb["c"]) > high) or (mitigation != "close" and _f(bb["h"]) > high):
                    invalidated = True
                    invalidated_idx = k
                    break
        out.append({
            "id": f"{kind}-ob-{len(out)+1}",
            "kind": kind, "bias": bias, "event_type": ev["type"],
            "created_index": i, "created_time": ev.get("time"),
            "created_t": ev.get("t"),
            "ob_index": ob_idx, "ob_time": b.get("time"),
            "low": round(low, 2), "high": round(high, 2),
            "mid": round((low + high) / 2, 2),
            "range": round(rng, 2),
            "range_atr": round(rng / atr_val, 2) if atr_val else None,
            "mitigation": mitigation,
            "touched": touched, "touched_index": touched_idx,
            "invalidated": invalidated, "invalidated_index": invalidated_idx,
            "active": not invalidated,
            "age_bars": n - 1 - i,
        })
    # Keep the most recent relevant blocks. The video caps swing OB at 3.
    cap = max(1, int(cfg.get("swing_order_blocks_max", 3))) if kind == "swing" else 6
    max_age = max(1, int(cfg.get("ob_max_age_bars", 60) or 60))
    active = [ob for ob in out if ob["active"] and int(ob.get("age_bars") or 0) <= max_age][-cap:]
    recent_invalid = [ob for ob in out if not ob["active"]][-2:]
    return active + recent_invalid


def _equal_levels(bars: list[dict[str, Any]], cfg: dict[str, Any], atr_val: float) -> tuple[list[dict], list[dict]]:
    if not bool(cfg.get("equal_highs_lows", True)):
        return [], []
    n = len(bars)
    if n < 12:
        return [], []
    confirm = max(2, int(cfg.get("equal_bar_confirm", 5)))
    sensitivity = _f(cfg.get("equal_sensitivity"), 0.15)
    # LuxAlgo's 0–1 sensitivity is ATR-normalised; index points need a little
    # room so genuine equal highs/lows on Nifty 5m are grouped.
    tol = max(0.5, sensitivity * max(atr_val, 1.0) * 2.0)
    points = _swing_points(bars, min(confirm, max(2, n // 8)))
    highs = [p for p in points if p["kind"] == "high"]
    lows = [p for p in points if p["kind"] == "low"]

    def cluster(points_in: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
        groups: list[list[dict[str, Any]]] = []
        used: set[int] = set()
        for idx, p in enumerate(points_in):
            if idx in used:
                continue
            grp = [p]
            for j in range(idx + 1, len(points_in)):
                if j in used:
                    continue
                if abs(points_in[j]["price"] - p["price"]) <= tol and 2 <= points_in[j]["index"] - p["index"] <= 100:
                    grp.append(points_in[j])
                    used.add(j)
            if len(grp) >= 2:
                used.add(idx)
                groups.append(grp)
        out = []
        for g in groups:
            avg_price = sum(x["price"] for x in g) / len(g)
            last_idx = max(x["index"] for x in g)
            if n - 1 - last_idx > 110:
                continue
            level = max(x["price"] for x in g) if kind == "equal_highs" else min(x["price"] for x in g)
            # Interaction after the second touch.
            later = bars[last_idx + 1:]
            swept_recent = False
            broken = False
            touched_recent = False
            for k, b in enumerate(later):
                hi, lo, cl = _f(b["h"]), _f(b["l"]), _f(b["c"])
                if kind == "equal_highs":
                    if hi > level + tol * 0.15:
                        if cl < level:
                            if len(later) - 1 - k <= 4:
                                swept_recent = True
                        else:
                            broken = True
                else:
                    if lo < level - tol * 0.15:
                        if cl > level:
                            if len(later) - 1 - k <= 4:
                                swept_recent = True
                        else:
                            broken = True
                if len(later) - 1 - k <= 2:
                    touched_recent = touched_recent or abs((hi if kind == "equal_highs" else lo) - level) <= tol
            recent_high = max(_f(b["h"]) for b in bars[-3:])
            recent_low = min(_f(b["l"]) for b in bars[-3:])
            if kind == "equal_highs" and recent_high > level + tol * 0.15 and _f(bars[-1]["c"]) < level:
                swept_recent = True
            if kind == "equal_lows" and recent_low < level - tol * 0.15 and _f(bars[-1]["c"]) > level:
                swept_recent = True
            out.append({
                "kind": kind, "level": round(level, 2), "touches": len(g),
                "touch_times": [x.get("time") for x in g],
                "first_index": min(x["index"] for x in g),
                "last_index": last_idx,
                "last_t": bars[last_idx]["t"],
                "tolerance": round(tol, 2),
                "swept_recent": swept_recent, "broken": broken,
                "touched_recent": touched_recent,
                "side": "resistance" if kind == "equal_highs" else "support",
            })
        return out[-6:]

    return cluster(highs, "equal_highs"), cluster(lows, "equal_lows")


def _fair_value_gaps(bars: list[dict[str, Any]], cfg: dict[str, Any], atr: list[float]) -> list[dict[str, Any]]:
    if not bool(cfg.get("fvg", True)):
        return []
    n = len(bars)
    out: list[dict[str, Any]] = []
    auto = bool(cfg.get("fvg_auto_threshold", True))
    atr_min = _f(cfg.get("fvg_atr_min"), 0.20)
    for i in range(2, n):
        a, b, c = bars[i - 2], bars[i - 1], bars[i]
        atr_val = atr[i] if i < len(atr) else (atr[-1] if atr else 0.0)
        gap = None
        if _f(c["l"]) > _f(a["h"]) and _f(b["c"]) > _f(b["o"]):
            gap = ("bullish", _f(a["h"]), _f(c["l"]))
        elif _f(c["h"]) < _f(a["l"]) and _f(b["c"]) < _f(b["o"]):
            gap = ("bearish", _f(c["h"]), _f(a["l"]))
        if gap is None:
            continue
        bias, low, high = gap
        rng = high - low
        if rng <= 0:
            continue
        if auto and atr_val > 0 and rng < atr_min * atr_val:
            continue
        touched = False
        touched_idx = None
        filled = False
        filled_idx = None
        for k in range(i + 1, n):
            bb = bars[k]
            if bias == "bullish":
                if _f(bb["l"]) <= high:
                    touched = True
                    touched_idx = touched_idx if touched_idx is not None else k
                if _f(bb["l"]) <= low:
                    filled = True
                    filled_idx = k
                    break
            else:
                if _f(bb["h"]) >= low:
                    touched = True
                    touched_idx = touched_idx if touched_idx is not None else k
                if _f(bb["h"]) >= high:
                    filled = True
                    filled_idx = k
                    break
        out.append({
            "id": f"fvg-{len(out)+1}", "bias": bias,
            "low": round(low, 2), "high": round(high, 2),
            "mid": round((low + high) / 2, 2), "range": round(rng, 2),
            "range_atr": round(rng / atr_val, 2) if atr_val else None,
            "created_index": i, "created_time": c.get("time"),
            "created_t": c.get("t"),
            "touched": touched, "touched_index": touched_idx,
            "filled": filled, "filled_index": filled_idx,
            "active": not filled,
            "age_bars": n - 1 - i,
            "recent_touched": bool(touched_idx is not None and (n - 1 - touched_idx) <= 4),
            "extend_bars": int(cfg.get("fvg_extend_bars", 1)),
        })
    active = [g for g in out if g["active"]][-8:]
    recent_filled = [g for g in out if not g["active"] and (n - 1 - int(g["filled_index"] or 0)) <= 3][-2:]
    return active + recent_filled


def _mtf_levels(snap: dict[str, Any], primary: list[dict[str, Any]],
                cfg: dict[str, Any]) -> dict[str, Any]:
    meta = snap.get("meta") or {}
    trading_date = str(meta.get("trading_date") or "")[:10]
    pivots = snap.get("pivots") or {}
    supplied = snap.get("mtf_levels") or {}
    enabled = bool(cfg.get("mtf_highs_lows", True))
    allowed = set(cfg.get("mtf_include") or ["daily", "weekly", "monthly"])
    out: dict[str, Any] = {
        "daily": {"high": None, "low": None, "label": "Previous Day", "available": False},
        "weekly": {"high": None, "low": None, "label": "Previous Week", "available": False},
        "monthly": {"high": None, "low": None, "label": "Previous Month", "available": False},
    }

    day_src = ((pivots.get("day") or {}).get("source_ohlc") or {})
    daily = supplied.get("daily") if isinstance(supplied.get("daily"), dict) else None
    if not enabled or "daily" not in allowed:
        pass
    elif daily and daily.get("high") is not None:
        out["daily"] = {"high": _r(daily.get("high")), "low": _r(daily.get("low")),
                        "label": "Previous Day", "available": True}
    elif day_src.get("high") is not None:
        out["daily"] = {"high": _r(day_src.get("high")), "low": _r(day_src.get("low")),
                        "label": "Previous Day", "available": True}
    else:
        # Fallback: aggregate the most recent completed session in warm bars.
        groups: dict[str, list[dict[str, Any]]] = {}
        for b in primary:
            try:
                d = datetime.fromtimestamp(float(b["t"]), IST).date().isoformat()
            except Exception:
                continue
            groups.setdefault(d, []).append(b)
        prior_days = sorted(d for d in groups if not trading_date or d < trading_date)
        if prior_days:
            g = groups[prior_days[-1]]
            out["daily"] = {"high": _r(max(_f(x["h"]) for x in g)),
                            "low": _r(min(_f(x["l"]) for x in g)),
                            "label": "Previous Day", "available": True}

    week_src = ((pivots.get("weekly") or {}).get("source_ohlc") or {})
    weekly = supplied.get("weekly") if isinstance(supplied.get("weekly"), dict) else None
    if not enabled or "weekly" not in allowed:
        pass
    elif weekly and weekly.get("high") is not None:
        out["weekly"] = {"high": _r(weekly.get("high")), "low": _r(weekly.get("low")),
                         "label": "Previous Week", "available": True}
    elif week_src.get("high") is not None:
        out["weekly"] = {"high": _r(week_src.get("high")), "low": _r(week_src.get("low")),
                         "label": "Previous Week", "available": True}

    monthly = supplied.get("monthly") if isinstance(supplied.get("monthly"), dict) else None
    if enabled and "monthly" in allowed and monthly and monthly.get("high") is not None:
        out["monthly"] = {"high": _r(monthly.get("high")), "low": _r(monthly.get("low")),
                          "label": "Previous Month", "available": True}
    return out


def _premium_discount(spot: float, swing: dict[str, Any],
                      primary: list[dict[str, Any]]) -> dict[str, Any]:
    sh = (swing.get("swing_high") or {}).get("price")
    sl = (swing.get("swing_low") or {}).get("price")
    recent = primary[-30:] or primary
    recent_high = max((_f(b["h"]) for b in recent), default=spot)
    recent_low = min((_f(b["l"]) for b in recent), default=spot)
    # Use the latest confirmed swing range, extending it when price breaks out
    # so the dealing range never becomes stale after a BOS/CHoCH.
    high = max(_f(sh, recent_high), recent_high, spot)
    low = min(_f(sl, recent_low), recent_low, spot)
    if high <= low:
        high = spot + 20.0
        low = spot - 20.0
    span = high - low
    pct = (spot - low) / span if span > 0 else 0.5
    pct = _clamp(pct, 0.0, 1.0)
    zone = "premium" if pct > 0.55 else ("discount" if pct < 0.45 else "equilibrium")
    half = "premium" if pct >= 0.5 else "discount"
    # Short-term dealing range (last ~1 hour of completed 5m bars). After a BOS
    # in a trend, the retest leg often sits in premium/discount of the recent
    # impulse leg even while the whole-day range is stretched to an extreme.
    short = primary[-12:] if primary else []
    if len(short) >= 4:
        sh_short = max(max(_f(b["h"]) for b in short), spot)
        sl_short = min(min(_f(b["l"]) for b in short), spot)
    else:
        sh_short, sl_short = high, low
    short_span = sh_short - sl_short
    short_pct = _clamp((spot - sl_short) / short_span, 0.0, 1.0) if short_span > 0 else pct
    short_zone = "premium" if short_pct > 0.55 else ("discount" if short_pct < 0.45 else "equilibrium")
    return {
        "range_high": round(high, 2), "range_low": round(low, 2),
        "equilibrium": round(low + span * 0.5, 2),
        "position_pct": round(pct, 3), "zone": zone, "half": half,
        "premium": round(low + span * 0.55, 2),
        "discount": round(low + span * 0.45, 2),
        "short_range_high": round(sh_short, 2), "short_range_low": round(sl_short, 2),
        "short_term_position_pct": round(short_pct, 3), "short_term_zone": short_zone,
        # Favorable on either the major dealing range or the recent impulse leg.
        "long_favorable": bool(pct <= 0.55 or short_pct <= 0.55),
        "short_favorable": bool(pct >= 0.45 or short_pct >= 0.45),
        "spot": round(spot, 2),
    }


def _event_recent(event: dict[str, Any] | None, last_t: float, window_seconds: float) -> bool:
    if not event:
        return False
    try:
        return (last_t - float(event.get("t") or 0)) <= window_seconds + 1e-6
    except Exception:
        return False


def _nearest_ob(obs: list[dict[str, Any]], bias: str, spot: float, atr_val: float) -> tuple[dict | None, bool]:
    best = None
    best_dist = None
    near = False
    for ob in obs:
        if ob.get("bias") != bias or not ob.get("active"):
            continue
        low, high = _f(ob.get("low")), _f(ob.get("high"))
        if bias == "bullish":
            if spot < low - 0.6 * atr_val or spot > high + 1.2 * atr_val:
                continue
            dist = 0.0 if low <= spot <= high else (low - spot if spot < low else spot - high)
            touch_ok = low - 0.6 * atr_val <= spot <= high + 0.25 * atr_val
        else:
            if spot > high + 0.6 * atr_val or spot < low - 1.2 * atr_val:
                continue
            dist = 0.0 if low <= spot <= high else (high - spot if spot > high else spot - high)
            touch_ok = low - 0.25 * atr_val <= spot <= high + 0.6 * atr_val
        if best_dist is None or dist < best_dist:
            best, best_dist = ob, dist
            near = touch_ok
    return best, near


def _nearest_fvg(gaps: list[dict[str, Any]], bias: str, spot: float,
                 atr_val: float) -> tuple[dict | None, bool]:
    best = None
    best_dist = None
    near = False
    for g in gaps:
        if g.get("bias") != bias or not g.get("active"):
            continue
        low, high = _f(g.get("low")), _f(g.get("high"))
        if bias == "bullish":
            if spot < low - 0.6 * atr_val or spot > high + 1.2 * atr_val:
                continue
            dist = 0.0 if low <= spot <= high else (low - spot if spot < low else spot - high)
            touch_ok = low - 0.6 * atr_val <= spot <= high + 0.25 * atr_val
        else:
            if spot > high + 0.6 * atr_val or spot < low - 1.2 * atr_val:
                continue
            dist = 0.0 if low <= spot <= high else (high - spot if spot > high else spot - high)
            touch_ok = low - 0.25 * atr_val <= spot <= high + 0.6 * atr_val
        if best_dist is None or dist < best_dist:
            best, best_dist = g, dist
            near = touch_ok
    return best, near


def analyze_luxalgo(snap: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute every LuxAlgo SMC indicator block for the snapshot."""
    cfg = lux_config(config)
    spot = _f((snap.get("spot") or {}).get("price"))
    primary, tf_min = _primary_series(snap, cfg)
    htf, htf_min = _htf_series(snap, primary, tf_min, cfg)
    atr5 = _atr_series(primary, int(cfg.get("atr_period") or 14))
    atr15 = _atr_series(htf, int(cfg.get("atr_period") or 14))
    atr_val = atr5[-1] if atr5 else 0.0
    if spot <= 0 and primary:
        spot = _f(primary[-1]["c"])
    internal = _analyze_structure(primary, int(cfg.get("internal_length") or 2), atr5, cfg, "internal")
    swing = _analyze_structure(htf, int(cfg.get("swing_length") or 3), atr15, cfg, "swing")
    equal_highs, equal_lows = _equal_levels(primary, cfg, atr_val)
    fvgs = _fair_value_gaps(primary, cfg, atr5)
    mtf = _mtf_levels(snap, primary, cfg)
    pd = _premium_discount(spot, swing, primary)
    colored = swing["trend"] if swing["trend"] != "neutral" else internal["trend"]
    if colored == "neutral":
        colored = "bullish" if (primary and _f(primary[-1]["c"]) >= _f(primary[-1]["o"])) else "bearish"
    last_t = float(primary[-1]["t"]) if primary else 0.0
    return {
        "engine_mode": ENGINE_MODE,
        "engine_label": ENGINE_LABEL,
        "config": cfg,
        "generated_at": datetime.now(IST).isoformat(),
        "timeframe": str(cfg.get("timeframe") or "5m"),
        "htf": str(cfg.get("htf") or "15m"),
        "bars": len(primary), "htf_bars": len(htf),
        "last_bar_time": primary[-1].get("time") if primary else None,
        "last_bar_t": last_t,
        "last_close": _r(primary[-1]["c"]) if primary else None,
        "last_bar": primary[-1] if primary else None,
        "_primary_tail": primary[-5:],
        "spot": round(spot, 2),
        "atr": round(atr_val, 2),
        "atr_htf": round(atr15[-1], 2) if atr15 else None,
        "colored_trend": colored,
        "internal": internal,
        "swing": swing,
        "order_blocks": {
            "internal": internal.get("order_blocks") or [],
            "swing": swing.get("order_blocks") or [],
        },
        "equal_highs": equal_highs,
        "equal_lows": equal_lows,
        "fvgs": fvgs,
        "premium_discount": pd,
        "mtf": mtf,
        "swing_points": internal.get("swing_points") or [],
    }


# ---------------------------------------------------------------------------
# Confluence checks
# ---------------------------------------------------------------------------
def _fx_side_checks(side: str, analysis: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    spot = _f(analysis.get("spot"))
    atr = max(_f(analysis.get("atr"), 1.0), 0.5)
    internal = analysis.get("internal") or {}
    swing = analysis.get("swing") or {}
    obs = analysis.get("order_blocks") or {}
    all_obs = list(obs.get("internal") or []) + list(obs.get("swing") or [])
    fvgs = analysis.get("fvgs") or []
    eq_h = analysis.get("equal_highs") or []
    eq_l = analysis.get("equal_lows") or []
    mtf = analysis.get("mtf") or {}
    pd = analysis.get("premium_discount") or {}
    last_t = _f(analysis.get("last_bar_t"))
    tf_sec = {"1m": 60, "3m": 180, "5m": 300, "15m": 900}.get(str(cfg.get("timeframe") or "5m"), 300)
    htf_sec = {"5m": 300, "15m": 900, "30m": 1800, "60m": 3600}.get(str(cfg.get("htf") or "15m"), 900)
    internal_win = tf_sec * max(1, int(cfg.get("event_recent_bars") or 4))
    swing_win = htf_sec * max(1, int(cfg.get("event_recent_bars") or 4) // 2)

    checks: list[dict[str, Any]] = []

    # 1. Swing structure
    s_ok = swing.get("trend") == side or (
        _event_recent(swing.get("last_event"), last_t, swing_win)
        and (swing.get("last_event") or {}).get("bias") == side
    )
    if side == "bullish":
        s_ok = s_ok and bool(cfg.get("show_swing_bos", True) or (swing.get("last_event") or {}).get("type") != "BOS")
    else:
        s_ok = s_ok and bool(cfg.get("show_swing_bos", True) or (swing.get("last_event") or {}).get("type") != "BOS")
    se = swing.get("last_event") or {}
    if not bool(cfg.get("swing_structure", True)):
        s_ok = True
        s_detail = "Swing structure module disabled (neutral)."
    else:
        s_detail = (f"15m/HTF trend {swing.get('trend', 'neutral')}; last {se.get('type', '—')} "
                    f"{se.get('bias', '—')} at {_r(se.get('level'), 2) or '—'}.")
    checks.append({
        "name": "swing_structure", "label": "Swing structure", "ok": bool(s_ok), "weight": _weight(cfg, "swing_structure", 16),
        "detail": s_detail,
    })

    # 2. Internal structure
    ie = internal.get("last_event") or {}
    i_ok = internal.get("trend") == side or (
        _event_recent(ie, last_t, internal_win) and ie.get("bias") == side
    )
    if not bool(cfg.get("internal_structure", True)):
        i_ok = True
        i_detail = "Internal structure module disabled (neutral)."
    else:
        i_detail = (f"5m/primary trend {internal.get('trend', 'neutral')}; last {ie.get('type', '—')} "
                    f"{ie.get('bias', '—')} at {_r(ie.get('level'), 2) or '—'}.")
    checks.append({
        "name": "internal_structure", "label": "Internal structure", "ok": bool(i_ok), "weight": _weight(cfg, "internal_structure", 14),
        "detail": i_detail,
    })

    # 3. Coloured candles / trend
    ct = analysis.get("colored_trend")
    checks.append({
        "name": "colored_candles", "label": "Coloured trend", "ok": ct == side, "weight": _weight(cfg, "colored_candles", 6),
        "detail": f"Structure-coloured candle trend is {ct}.",
    })

    # 4. Premium / discount
    if bool(cfg.get("premium_discount", True)):
        p_ok = bool(pd.get("long_favorable" if side == "bullish" else "short_favorable"))
        checks.append({
            "name": "premium_discount", "label": "Premium / discount",
            "ok": p_ok, "weight": _weight(cfg, "premium_discount", 12),
            "detail": f"Spot {spot:.2f} in {pd.get('zone')} ({_f(pd.get('position_pct')) * 100:.1f}% of major range "
                      f"{pd.get('range_low')}–{pd.get('range_high')}, EQ {pd.get('equilibrium')}); "
                      f"short-term leg {pd.get('short_term_zone')} "
                      f"({_f(pd.get('short_term_position_pct')) * 100:.1f}% of {pd.get('short_range_low')}–{pd.get('short_range_high')}).",
        })
    else:
        checks.append({"name": "premium_discount", "label": "Premium / discount", "ok": True,
                       "weight": _weight(cfg, "premium_discount", 12), "detail": "Premium/discount zone module disabled."})

    # 5. Order block
    ob, ob_near = _nearest_ob(all_obs, side, spot, atr)
    ob_enabled = bool(cfg.get("internal_order_blocks", True)) or bool(cfg.get("swing_order_blocks", True))
    if not ob_enabled:
        ob_ok = True
        detail = "Order block module disabled (neutral)."
    else:
        # _nearest_ob already rejects blocks outside the ATR proximity window.
        ob_ok = bool(ob is not None)
        detail = ("No active order block near price." if ob is None else
                  f"Active {ob.get('kind')} {ob.get('bias')} OB {ob.get('low')}–{ob.get('high')} nearby "
                  f"({ob.get('age_bars')} bars old, {'inside/near zone' if ob_near else 'approaching zone'}, "
                  f"touched={bool(ob.get('touched'))}).")
    checks.append({"name": "order_block", "label": "Order block", "ok": ob_ok, "weight": _weight(cfg, "order_block", 18), "detail": detail})

    # 6. Fair value gap
    fvg, fvg_near = _nearest_fvg(fvgs, side, spot, atr)
    if not bool(cfg.get("fvg", True)):
        fvg_ok = True
        detail = "Fair value gap module disabled (neutral)."
    else:
        # _nearest_fvg already enforces the proximity window.
        fvg_ok = bool(fvg is not None)
        detail = ("No active fair value gap near price." if fvg is None else
                  f"Active {fvg.get('bias')} FVG {fvg.get('low')}–{fvg.get('high')} nearby "
                  f"({fvg.get('age_bars')} bars old, {'inside/near zone' if fvg_near else 'approaching zone'}, "
                  f"touched={bool(fvg.get('touched'))}).")
    checks.append({"name": "fair_value_gap", "label": "Fair value gap", "ok": fvg_ok, "weight": _weight(cfg, "fair_value_gap", 12), "detail": detail})

    # 7. Equal highs / lows / liquidity. If no equal levels exist the module
    # is neutral; it only penalises opposing liquidity sitting right overhead.
    if not bool(cfg.get("equal_highs_lows", True)):
        liq_ok, liq_detail, best_eq = True, "Equal highs/lows module disabled (neutral).", None
    elif side == "bullish":
        swept = next((x for x in eq_l if x.get("swept_recent")), None)
        broken_h = next((x for x in eq_h if x.get("broken")), None)
        support = next((x for x in reversed(eq_l) if not x.get("broken") and _f(x.get("level")) <= spot + 0.3 * atr), None)
        overhead = next((x for x in eq_h if not x.get("broken") and 0 < _f(x.get("level")) - spot <= 0.6 * atr), None)
        if swept:
            liq_ok, liq_detail = True, f"Equal lows at {swept.get('level')} swept and reclaimed (bullish liquidity grab)."
        elif support:
            liq_ok, liq_detail = True, f"Equal lows at {support.get('level')} acting as support below price."
        elif broken_h:
            liq_ok, liq_detail = True, f"Equal highs at {broken_h.get('level')} broken (breakout continuation)."
        elif overhead:
            liq_ok, liq_detail = False, f"Equal highs at {overhead.get('level')} are immediate overhead resistance ({_f(overhead.get('level')) - spot:.1f} pts)."
        elif not eq_h and not eq_l:
            liq_ok, liq_detail = True, "No equal highs/lows detected — liquidity check neutral."
        else:
            liq_ok, liq_detail = True, "No opposing equal-high pool immediately overhead."
    else:
        swept = next((x for x in eq_h if x.get("swept_recent")), None)
        broken_l = next((x for x in eq_l if x.get("broken")), None)
        resistance = next((x for x in reversed(eq_h) if not x.get("broken") and _f(x.get("level")) >= spot - 0.3 * atr), None)
        below = next((x for x in eq_l if not x.get("broken") and 0 < spot - _f(x.get("level")) <= 0.6 * atr), None)
        if swept:
            liq_ok, liq_detail = True, f"Equal highs at {swept.get('level')} swept and rejected (bearish liquidity grab)."
        elif resistance:
            liq_ok, liq_detail = True, f"Equal highs at {resistance.get('level')} acting as resistance above price."
        elif broken_l:
            liq_ok, liq_detail = True, f"Equal lows at {broken_l.get('level')} broken (breakdown continuation)."
        elif below:
            liq_ok, liq_detail = False, f"Equal lows at {below.get('level')} are immediate support below ({spot - _f(below.get('level')):.1f} pts)."
        elif not eq_h and not eq_l:
            liq_ok, liq_detail = True, "No equal highs/lows detected — liquidity check neutral."
        else:
            liq_ok, liq_detail = True, "No opposing equal-low pool immediately below."
    checks.append({"name": "equal_highs_lows", "label": "Equal highs / lows", "ok": bool(liq_ok),
                   "weight": _weight(cfg, "equal_highs_lows", 5), "detail": liq_detail})
    if bool(cfg.get("equal_highs_lows", True)):
        best_eq = (swept or support or broken_h or overhead) if side == "bullish" else (swept or resistance or broken_l or below)

    # 8. MTF highs/lows: reward a defended/breakout level, and penalise price
    # pressing straight into an opposing daily/weekly/monthly level.
    mtf_ok = True
    mtf_boost = False
    mtf_parts = []
    primary_recent = analysis.get("_primary_tail") or []
    last_close = _f((primary_recent[-1] if primary_recent else {}).get("c"))
    last_low = min((_f(b["l"]) for b in primary_recent[-3:]), default=last_close)
    last_high = max((_f(b["h"]) for b in primary_recent[-3:]), default=last_close)
    closest_against = None
    for key in ("daily", "weekly", "monthly"):
        lv = mtf.get(key) or {}
        if not lv.get("available"):
            continue
        hi, lo = _f(lv.get("high")), _f(lv.get("low"))
        if hi <= 0 or lo <= 0:
            continue
        mtf_parts.append(f"{key} {lo:.0f}/{hi:.0f}")
        if side == "bullish":
            if lo - 0.35 * atr <= spot <= lo + 1.25 * atr and last_close > lo and last_low <= lo + 0.35 * atr:
                mtf_boost = True
            if lo < spot <= hi and last_close > hi and spot - hi <= 0.9 * atr and last_high > hi:
                mtf_boost = True
            dist_against = hi - spot
            if dist_against > 0 and dist_against <= 0.5 * atr:
                closest_against = min(closest_against, dist_against) if closest_against is not None else dist_against
        else:
            if hi - 1.25 * atr <= spot <= hi + 0.35 * atr and last_close < hi and last_high >= hi - 0.35 * atr:
                mtf_boost = True
            if lo < spot < hi and last_close < lo and lo - spot <= 0.9 * atr and last_low < lo:
                mtf_boost = True
            dist_against = spot - lo
            if dist_against > 0 and dist_against <= 0.5 * atr:
                closest_against = min(closest_against, dist_against) if closest_against is not None else dist_against
    if not bool(cfg.get("mtf_highs_lows", True)):
        mtf_ok = True
        detail = "MTF highs/lows module disabled (neutral)."
    else:
        if not any(bool((mtf.get(k) or {}).get("available")) for k in ("daily", "weekly", "monthly")):
            mtf_ok = False
        elif closest_against is not None and not mtf_boost:
            mtf_ok = False
        detail = ("Levels: " + (", ".join(mtf_parts) if mtf_parts else "daily/weekly/monthly unavailable"))
        if mtf_boost:
            detail += ". Price defended/broke a key MTF level."
        elif closest_against is not None:
            detail += f". Opposing MTF level only {closest_against:.1f} pts away."
        else:
            detail += ". Clear room from opposing MTF levels."
    checks.append({"name": "mtf_levels", "label": "MTF highs/lows", "ok": bool(mtf_ok), "weight": _weight(cfg, "mtf_levels", 9),
                   "detail": detail})

    # 9. Structural room / R:R (generic pre-check; exact gate is per setup)
    rr_min = _f(cfg.get("swing_min_rr" if cfg.get("mode") == "swing" else "min_rr"), 2.0)
    room = 0.0
    if side == "bullish":
        refs = [spot + 1e6]
        sh = (swing.get("swing_high") or {}).get("price")
        if sh and _f(sh) > spot:
            refs.append(_f(sh))
        for x in eq_h:
            if _f(x.get("level")) > spot:
                refs.append(_f(x.get("level")))
        for k in ("daily", "weekly", "monthly"):
            lv = mtf.get(k) or {}
            if lv.get("available") and _f(lv.get("high")) > spot:
                refs.append(_f(lv.get("high")))
        room = min(refs) - spot
        if room > 1e5:
            room = max(atr * 3.0, 1.0)
    else:
        refs = [spot - 1e6]
        sl = (swing.get("swing_low") or {}).get("price")
        if sl and _f(sl) < spot:
            refs.append(_f(sl))
        for x in eq_l:
            if _f(x.get("level")) < spot:
                refs.append(_f(x.get("level")))
        for k in ("daily", "weekly", "monthly"):
            lv = mtf.get(k) or {}
            if lv.get("available") and _f(lv.get("low")) < spot:
                refs.append(_f(lv.get("low")))
        room = spot - max(refs)
        if room > 1e5:
            room = max(atr * 3.0, 1.0)
    room_ok = room >= max(atr * 0.5 * rr_min, 1.0)
    checks.append({"name": "risk_reward_room", "label": "R:R room", "ok": bool(room_ok), "weight": _weight(cfg, "risk_reward_room", 8),
                   "detail": f"Structural room to next opposing level {room:.1f} pts vs {rr_min:.1f}R minimum."})

    total = sum(int(c["weight"]) for c in checks) or 1
    passed = sum(int(c["weight"]) for c in checks if c["ok"])
    score = round(passed / total * 100)
    tier = _tier_for(score, cfg)
    failed = [c["label"] for c in checks if not c["ok"]]
    return {
        "side": side, "score": int(score), "tier": tier,
        "passed": sum(1 for c in checks if c["ok"]), "total": len(checks),
        "checks": checks, "failed": failed,
        "passed_weight": passed, "total_weight": total,
        "room": round(room, 2),
        "order_block": ob, "fvg": fvg, "equal_level": best_eq,
    }


def analyze_luxalgo_full(snap: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analysis plus per-side LuxAlgo confluence scores for UI previews."""
    cfg = lux_config(config)
    analysis = analyze_luxalgo(snap, cfg)
    side_ctx = {side: _fx_side_checks(side, analysis, cfg) for side in ("bullish", "bearish")}
    analysis["side_scores"] = {
        side: {k: side_ctx[side][k] for k in
               ("score", "tier", "passed", "total", "failed", "checks", "room")}
        for side in ("bullish", "bearish")
    }
    bias = ("bullish" if side_ctx["bullish"]["score"] > side_ctx["bearish"]["score"]
            else "bearish" if side_ctx["bearish"]["score"] > side_ctx["bullish"]["score"]
            else "neutral")
    analysis["bias"] = bias
    analysis["confluence_bias"] = bias
    analysis["generated_at"] = datetime.now(IST).isoformat()
    return analysis


def _candidate(side: str, setup_id: str, name: str, logic: str, timeframe: str,
               trigger_name: str, trigger_price: float, stop_price: float,
               rr_required: float, bonus: float, extra: dict[str, Any],
               analysis: dict[str, Any], side_ctx: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any] | None:
    spot = _f(analysis.get("spot"))
    atr = max(_f(analysis.get("atr"), 1.0), 0.5)
    primary = extra.pop("_primary_bars", []) or []
    min_risk = _f(cfg.get("min_stop_atr"), 0.35) * atr
    max_risk = _f(cfg.get("max_stop_atr"), 2.6) * atr
    if side == "bullish":
        risk_pts = spot - stop_price
    else:
        risk_pts = stop_price - spot
    if risk_pts <= 0:
        return None
    if risk_pts < min_risk or risk_pts > max_risk:
        return None
    # Keep the setup side consistent with the last completed candle's rejection.
    last = primary[-1] if primary else None
    if last is not None:
        o, c, h, l = _f(last["o"]), _f(last["c"]), _f(last["h"]), _f(last["l"])
        mid = (h + l) / 2.0
        if side == "bullish":
            confirm = c > o or c >= mid
        else:
            confirm = c < o or c <= mid
        if not confirm:
            return None
    # Exact R:R room gate using the candidate's structural stop.
    rr_room = _f(side_ctx.get("room"), 0.0)
    if rr_room < rr_required * risk_pts * 0.75:
        return None
    score = _clamp(_f(side_ctx.get("score")) + bonus, 0, 98)
    extra = {**extra, "spot_sl": round(stop_price, 2), "spot_risk": round(risk_pts, 2),
             "rr": rr_required, "entry_spot": round(spot, 2)}
    # Do not reward chasing far beyond the trigger.
    spot_dist = abs(spot - trigger_price)
    if extra.get("entry_style") in {"structure_event", "bos_retest"} and spot_dist > 1.3 * atr:
        score = max(0, score - 7)
    targets = [
        {"name": f"{rr_required:.1f}R projection", "price": round(spot + (risk_pts * rr_required if side == "bullish" else -risk_pts * rr_required), 2)},
    ]
    # Add the next structural/MTF reference if it is beyond the R:R target.
    room_price = round(spot + side_ctx.get("room", 0) * (1 if side == "bullish" else -1), 2)
    if side == "bullish" and room_price > targets[0]["price"]:
        targets.append({"name": "Next opposing level", "price": room_price})
    if side == "bearish" and room_price < targets[0]["price"]:
        targets.append({"name": "Next opposing level", "price": room_price})
    parts = {c["name"]: {"points": int(c["weight"]) if c["ok"] else 0,
                         "max": int(c["weight"]), "note": c["detail"]}
             for c in side_ctx.get("checks") or []}
    setup = {
        "setup_id": setup_id, "name": name, "tag": extra.get("tag") or "LUX",
        "side": side, "option_type": "CE" if side == "bullish" else "PE",
        "logic": logic, "timeframe": timeframe,
        "trigger_level": {"name": trigger_name, "price": round(trigger_price, 2)},
        "targets": targets,
        "pattern": None, "bar_time": analysis.get("last_bar_time"),
        "spot_at_signal": spot, "atr": round(atr, 2),
        "score": int(round(score)), "required_confidence": int(_f(cfg.get("min_confidence"), 60)),
        "parts": parts, "oi_confirmation": None,
        "context": {**side_ctx, "market_scan": True, "engine_mode": ENGINE_MODE,
                    "bias": side, "checks": side_ctx.get("checks"),
                    "score": side_ctx.get("score"), "tier": side_ctx.get("tier"),
                    "passed": side_ctx.get("passed"), "total": side_ctx.get("total"),
                    "failed": side_ctx.get("failed")},
        "confluence": {"score": side_ctx.get("score"), "tier": side_ctx.get("tier"),
                       "passed": side_ctx.get("passed"), "total": side_ctx.get("total"),
                       "failed": side_ctx.get("failed")},
        "blocked_reasons": [], "warnings": [], "extra": extra,
    }
    return setup


def _candidate_set(snap: dict[str, Any], analysis: dict[str, Any], cfg: dict[str, Any],
                   primary: list[dict[str, Any]], side_ctx: dict[str, dict[str, Any]],
                   side: str) -> list[dict[str, Any]]:
    spot = _f(analysis.get("spot"))
    atr = max(_f(analysis.get("atr"), 1.0), 0.5)
    last_t = _f(analysis.get("last_bar_t"))
    tf_sec = 300 if str(cfg.get("timeframe") or "5m") == "5m" else 60
    htf_sec = 900
    internal_win = tf_sec * max(1, int(cfg.get("event_recent_bars") or 4))
    swing_win = htf_sec * max(1, int(cfg.get("event_recent_bars") or 4) // 2)
    buffer = max(0.12 * atr, 0.75)
    out: list[dict[str, Any]] = []
    obs = analysis.get("order_blocks") or {}
    all_obs = list(obs.get("internal") or []) + list(obs.get("swing") or [])
    fvgs = analysis.get("fvgs") or []
    eq_h = analysis.get("equal_highs") or []
    eq_l = analysis.get("equal_lows") or []
    internal = analysis.get("internal") or {}
    swing = analysis.get("swing") or {}
    pd = analysis.get("premium_discount") or {}
    mtf = analysis.get("mtf") or {}
    last = primary[-1] if primary else None
    prev = primary[-2] if len(primary) > 1 else None

    def add(sid: str, name: str, logic: str, timeframe: str, tname: str, tprice: float,
            stop: float, rr: float, bonus: float, tag: str, **extra: Any) -> None:
        setup = _candidate(side, sid, name, logic, timeframe, tname, tprice, stop, rr,
                           bonus, {**extra, "tag": tag, "_primary_bars": primary},
                           analysis, side_ctx[side], cfg)
        if setup is not None:
            out.append(setup)

    # 1. Recent internal/swing CHoCH reversals.
    for kind, struct, win, tf_label, rr, bonus_choch, bonus_bos in (
        ("internal", internal, internal_win, str(cfg.get("timeframe") or "5m"),
         _f(cfg.get("min_rr"), 2.0), 5.0, 3.0),
        ("swing", swing, swing_win, str(cfg.get("htf") or "15m"),
         _f(cfg.get("swing_min_rr"), 3.0), 7.0, 4.0),
    ):
        if not struct.get("ready"):
            continue
        if kind == "internal" and not bool(cfg.get("internal_structure", True)):
            continue
        if kind == "swing" and not bool(cfg.get("swing_structure", True)):
            continue
        ev = struct.get("last_event")
        if ev and ev.get("bias") == side and _event_recent(ev, last_t, win):
            level = _f(ev.get("level"))
            if ev.get("type") == "CHoCH":
                if not bool(cfg.get("show_internal_choch" if kind == "internal" else "show_swing_choch", True)):
                    continue
                stop = level - buffer if side == "bullish" else level + buffer
                # Prefer the event origin as the structural stop.
                origin = _f(ev.get("origin_price"))
                if side == "bullish" and 0 < origin < spot:
                    stop = min(stop, origin - buffer * 0.5)
                elif side == "bearish" and origin > spot:
                    stop = max(stop, origin + buffer * 0.5)
                if side == "bullish" and pd.get("zone") == "premium" and _f(pd.get("position_pct")) > 0.85:
                    pass
                add(f"lux_{kind}_choch", f"{kind.title()} CHoCH {side.title()}",
                    f"{kind.title()} structure changed to {side} at {level:.2f}; confluence {side_ctx[side]['passed']}/{side_ctx[side]['total']}.",
                    tf_label, f"{kind} CHoCH level", level, stop, rr, bonus_choch, "CHoCH",
                    entry_style="structure_event", event_type="CHoCH", event_kind=kind)
            elif ev.get("type") == "BOS":
                if not bool(cfg.get("show_internal_bos" if kind == "internal" else "show_swing_bos", True)):
                    continue
                # BOS continuation should be a retest/close near the broken level, not a far chase.
                if abs(spot - level) > 1.15 * atr:
                    continue
                stop = (min(level, _f(last["l"]) if last else level) - buffer) if side == "bullish" else (max(level, _f(last["h"]) if last else level) + buffer)
                add(f"lux_{kind}_bos", f"{kind.title()} BOS Continuation {side.title()}",
                    f"{kind.title()} BOS at {level:.2f}; price holding near the broken level.",
                    tf_label, f"{kind} BOS level", level, stop, rr, bonus_bos, "BOS",
                    entry_style="bos_retest", event_type="BOS", event_kind=kind)

    # 2. Order block retests.
    for ob in reversed(all_obs):
        if ob.get("bias") != side or not ob.get("active"):
            continue
        low, high = _f(ob.get("low")), _f(ob.get("high"))
        if low <= 0 or high <= 0:
            continue
        if side == "bullish":
            if spot < low - 0.35 * atr or spot > high + 0.75 * atr:
                continue
            if not (ob.get("touched") or low <= spot <= high + 0.25 * atr):
                continue
            # Rejection/close back above the block.
            if last and _f(last["c"]) < max(low, min(high, spot - 0.1 * atr)):
                continue
            stop = low - buffer
            rr = _f(cfg.get("swing_min_rr"), 3.0) if ob.get("kind") == "swing" else _f(cfg.get("min_rr"), 2.0)
            add(f"lux_{ob.get('kind')}_order_block", f"{ob.get('kind','').title()} Bullish Order Block Retest",
                f"Price retested the {ob.get('kind')} bullish order block {low:.2f}–{high:.2f} and held.",
                str(cfg.get("htf") if ob.get("kind") == "swing" else cfg.get("timeframe")),
                "Order block high", high, stop, rr,
                6.0 if ob.get("kind") == "swing" else 4.0, "OB",
                entry_style="order_block", ob_id=ob.get("id"), ob_kind=ob.get("kind"),
                ob_low=low, ob_high=high)
        else:
            if spot > high + 0.35 * atr or spot < low - 0.75 * atr:
                continue
            if not (ob.get("touched") or low - 0.25 * atr <= spot <= high):
                continue
            if last and _f(last["c"]) > min(high, max(low, spot + 0.1 * atr)):
                continue
            stop = high + buffer
            rr = _f(cfg.get("swing_min_rr"), 3.0) if ob.get("kind") == "swing" else _f(cfg.get("min_rr"), 2.0)
            add(f"lux_{ob.get('kind')}_order_block", f"{ob.get('kind','').title()} Bearish Order Block Retest",
                f"Price retested the {ob.get('kind')} bearish order block {low:.2f}–{high:.2f} and rejected.",
                str(cfg.get("htf") if ob.get("kind") == "swing" else cfg.get("timeframe")),
                "Order block low", low, stop, rr,
                6.0 if ob.get("kind") == "swing" else 4.0, "OB",
                entry_style="order_block", ob_id=ob.get("id"), ob_kind=ob.get("kind"),
                ob_low=low, ob_high=high)
        break  # only the freshest relevant block per side

    # 3. Fair value gap retests.
    for g in reversed(fvgs):
        if g.get("bias") != side or not g.get("active"):
            continue
        low, high = _f(g.get("low")), _f(g.get("high"))
        if side == "bullish":
            if spot < low - 0.25 * atr or spot > high + 0.75 * atr:
                continue
            if not (g.get("touched") or low - 0.2 * atr <= spot <= high + 0.25 * atr):
                continue
            if last and _f(last["c"]) < _f(last["o"]) and _f(last["c"]) < g.get("mid", high):
                continue
            stop = low - buffer
            add("lux_fvg", "Bullish Fair Value Gap Retest",
                f"Price tapped the bullish FVG {low:.2f}–{high:.2f} and held above it.",
                str(cfg.get("timeframe") or "5m"), "FVG high", high, stop,
                _f(cfg.get("min_rr"), 2.0), 2.5, "FVG",
                entry_style="fvg_retest", fvg_id=g.get("id"), fvg_low=low, fvg_high=high)
        else:
            if spot > high + 0.25 * atr or spot < low - 0.75 * atr:
                continue
            if not (g.get("touched") or low - 0.25 * atr <= spot <= high + 0.2 * atr):
                continue
            if last and _f(last["c"]) > _f(last["o"]) and _f(last["c"]) > g.get("mid", low):
                continue
            stop = high + buffer
            add("lux_fvg", "Bearish Fair Value Gap Retest",
                f"Price tapped the bearish FVG {low:.2f}–{high:.2f} and rejected it.",
                str(cfg.get("timeframe") or "5m"), "FVG low", low, stop,
                _f(cfg.get("min_rr"), 2.0), 2.5, "FVG",
                entry_style="fvg_retest", fvg_id=g.get("id"), fvg_low=low, fvg_high=high)
        break

    # 4. Equal highs / lows liquidity sweeps and reclaim.
    if side == "bullish":
        for lv in reversed(eq_l):
            if not lv.get("swept_recent"):
                continue
            level = _f(lv.get("level"))
            if last and _f(last["l"]) >= level:
                continue
            recent_low = min(_f(b["l"]) for b in primary[-4:])
            stop = recent_low - buffer
            add("lux_liquidity_sweep", "Equal Lows Liquidity Sweep (Bullish)",
                f"Sell-side liquidity below equal lows {level:.2f} was swept and price reclaimed the level.",
                str(cfg.get("timeframe") or "5m"), "Equal-low sweep level", level, stop,
                _f(cfg.get("min_rr"), 2.0), 6.0, "SWEEP",
                entry_style="liquidity_sweep", eq_level=level)
            break
    else:
        for lv in reversed(eq_h):
            if not lv.get("swept_recent"):
                continue
            level = _f(lv.get("level"))
            if last and _f(last["h"]) <= level:
                continue
            recent_high = max(_f(b["h"]) for b in primary[-4:])
            stop = recent_high + buffer
            add("lux_liquidity_sweep", "Equal Highs Liquidity Sweep (Bearish)",
                f"Buy-side liquidity above equal highs {level:.2f} was swept and price rejected the level.",
                str(cfg.get("timeframe") or "5m"), "Equal-high sweep level", level, stop,
                _f(cfg.get("min_rr"), 2.0), 6.0, "SWEEP",
                entry_style="liquidity_sweep", eq_level=level)
            break

    # 5. MTF highs/lows rejection / reclaim.
    mtf_keys = ("daily", "weekly", "monthly") if bool(cfg.get("mtf_highs_lows", True)) else ()
    allowed_mtf = set(cfg.get("mtf_include") or ["daily", "weekly", "monthly"])
    for key in mtf_keys:
        if key not in allowed_mtf:
            continue
        lv = mtf.get(key) or {}
        if not lv.get("available"):
            continue
        hi, lo = _f(lv.get("high")), _f(lv.get("low"))
        if hi <= 0 or lo <= 0:
            continue
        label = lv.get("label") or key
        recent = primary[-3:]
        if side == "bullish" and lo - 0.35 * atr <= spot <= lo + 1.2 * atr:
            if recent and min(_f(b["l"]) for b in recent) <= lo + 0.35 * atr and _f(last["c"]) > lo:
                stop = min(_f(b["l"]) for b in primary[-5:]) - buffer
                add("lux_mtf_level", f"{label} Low Support Reclaim (Bullish)",
                    f"Price defended the {label} low {lo:.2f} and reclaimed it.",
                    str(cfg.get("htf") or "15m"), f"{label} low", lo, stop,
                    _f(cfg.get("min_rr"), 2.0), 3.5, "MTF",
                    entry_style="mtf_level", mtf_key=key, mtf_level=lo)
                break
        if side == "bullish" and spot > hi and spot <= hi + 0.8 * atr:
            if recent and max(_f(b["h"]) for b in recent) > 0 and _f(last["c"]) > hi:
                stop = min(_f(b["l"]) for b in primary[-5:]) - buffer
                add("lux_mtf_level", f"{label} High Breakout (Bullish)",
                    f"Price broke and held above the {label} high {hi:.2f}.",
                    str(cfg.get("htf") or "15m"), f"{label} high", hi, stop,
                    _f(cfg.get("min_rr"), 2.0), 3.5, "MTF",
                    entry_style="mtf_level", mtf_key=key, mtf_level=hi)
                break
        if side == "bearish" and hi - 1.2 * atr <= spot <= hi + 0.35 * atr:
            if recent and max(_f(b["h"]) for b in recent) >= hi - 0.35 * atr and _f(last["c"]) < hi:
                stop = max(_f(b["h"]) for b in primary[-5:]) + buffer
                add("lux_mtf_level", f"{label} High Resistance Rejection (Bearish)",
                    f"Price rejected the {label} high {hi:.2f}.",
                    str(cfg.get("htf") or "15m"), f"{label} high", hi, stop,
                    _f(cfg.get("min_rr"), 2.0), 3.5, "MTF",
                    entry_style="mtf_level", mtf_key=key, mtf_level=hi)
                break
        if side == "bearish" and spot < lo and spot >= lo - 0.8 * atr:
            if recent and _f(last["c"]) < lo:
                stop = max(_f(b["h"]) for b in primary[-5:]) + buffer
                add("lux_mtf_level", f"{label} Low Breakdown (Bearish)",
                    f"Price broke and held below the {label} low {lo:.2f}.",
                    str(cfg.get("htf") or "15m"), f"{label} low", lo, stop,
                    _f(cfg.get("min_rr"), 2.0), 3.5, "MTF",
                    entry_style="mtf_level", mtf_key=key, mtf_level=lo)
                break

    if bool(cfg.get("premium_discount", True)):
        filtered = []
        pos = _f(pd.get("position_pct"))
        spos = _f(pd.get("short_term_position_pct", pos))
        for c in out:
            # Veto only when both the whole-day range and the recent leg are at
            # the adverse extreme (chasing premium longs / discount shorts).
            if side == "bullish" and pos > 0.88 and spos > 0.55:
                continue
            if side == "bearish" and pos < 0.12 and spos < 0.45:
                continue
            filtered.append(c)
        out = filtered
    out.sort(key=lambda c: c.get("score", 0), reverse=True)
    return out


# ---------------------------------------------------------------------------
# Contract selection (LuxAlgo-specific; shared option pricing/sizing only)
# ---------------------------------------------------------------------------
def choose_lux_contract(snap: dict[str, Any], setup: dict[str, Any], cfg: dict[str, Any],
                        risk: dict[str, Any] | None = None) -> dict[str, Any]:
    chain = snap.get("option_chain") or {}
    if not chain.get("available"):
        return {"error": "Option chain unavailable; LuxAlgo call cannot be priced."}
    risk = risk or {}
    spot = _f((snap.get("spot") or {}).get("price"))
    atm = _f(chain.get("atm") or round(spot / 50) * 50)
    option_type = setup["option_type"]
    extra = setup.get("extra") or {}
    spot_stop = _f(extra.get("spot_sl"))
    if not spot_stop:
        # fall back: derive from the structural target risk
        rr = max(_f(extra.get("rr"), 2.0), 0.1)
        spot_stop = spot - abs(spot - _f(setup.get("trigger_level", {}).get("price"))) / rr
    rr_req = max(_f(extra.get("rr"), 2.0), 1.0)
    budget = _f(risk.get("budget"), _f(risk.get("capital"), 20000.0)) or 20000.0
    max_loss = _f(risk.get("max_loss_per_trade"), 3000.0) or 3000.0
    max_lots = max(1, int(risk.get("scalp_max_lots") or risk.get("max_lots") or 1))
    max_spread = min(_f(cfg.get("max_spread_pct"), 1.5), _f(risk.get("max_spread_pct"), 1.5))
    min_premium = max(_f(cfg.get("min_premium"), 55.0), _f(risk.get("min_premium"), 55.0))
    max_stop_points = _f(cfg.get("max_stop_points"), 60.0)
    session = snap.get("session") or {}
    now_hm = _hm(session.get("ist_time"))
    itm_after = _hm(cfg.get("target_expiry_itm_after") or "13:00")
    expiry_pm = bool(session.get("is_expiry_day") and now_hm is not None and itm_after is not None and now_hm >= itm_after)
    cands = premium_candidates(chain, spot, option_type, atm, 3,
                               as_of=(snap.get("meta") or {}).get("trading_date"))
    evaluated = []
    for c in cands:
        strike = _f(c.get("strike"))
        entry = _f(c.get("ask") or c.get("premium"))
        if entry <= 0:
            continue
        delta = abs(_f(c.get("delta")))
        if option_type == "CE":
            true_itm = strike < spot
            offset_in = (atm - strike) / 50.0
        else:
            true_itm = strike > spot
            offset_in = (strike - atm) / 50.0
        is_atm = abs(strike - atm) < 1.0
        one_itm = abs(offset_in - 1.0) < 1e-6 and true_itm
        c = {**c, "moneyness": "ATM" if is_atm else ("ITM" if true_itm else "OTM")}
        reject = None
        if not (is_atm or one_itm):
            reject = "use ATM or 1-strike ITM only"
        elif expiry_pm and not true_itm:
            reject = "expiry-day afternoon: use ITM only"
        elif not (_f(cfg.get("delta_min"), 0.45) <= delta <= _f(cfg.get("delta_max"), 0.70)):
            reject = f"delta {delta:.2f} outside {cfg.get('delta_min', 0.45)}–{cfg.get('delta_max', 0.70)}"
        elif entry < min_premium:
            reject = "premium below minimum filter"
        if reject:
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": reject})
            continue
        raw_sl_points = abs(spot - spot_stop) * max(delta, 0.05)
        if raw_sl_points > max_stop_points + 0.01:
            evaluated.append({**c, "premium": entry, "ask": entry,
                              "reject": f"structural stop {raw_sl_points:.1f} pts above cap {max_stop_points:.0f}"})
            continue
        sl_points = max(5.0, min(max_stop_points, raw_sl_points))
        # Solve target points until net reward/risk after charges >= required R:R.
        target_points = sl_points * rr_req
        sizing = None
        friction = None
        for _ in range(160):
            sizing_try = size_scalp_position(entry, target_points, sl_points, budget, max_loss,
                                             max_lots, NIFTY_LOT_SIZE)
            if not sizing_try.get("ok"):
                sizing = sizing_try
                break
            sizing = sizing_try
            net_rr = _f(sizing_try["target"].get("net_profit")) / max(_f(sizing_try.get("sl_loss_net")), 1.0)
            if net_rr >= rr_req - 1e-6:
                break
            target_points += 0.5
        if not sizing or not sizing.get("ok"):
            evaluated.append({**c, "premium": entry, "ask": entry,
                              "reject": (sizing or {}).get("reason") or "sizing failed"})
            continue
        friction = charge_gate(entry, int(sizing["quantity"]))
        if friction.get("severity") == "fail":
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": friction.get("reason")})
            continue
        if _f(c.get("spread_pct")) > max_spread:
            evaluated.append({**c, "premium": entry, "ask": entry,
                              "reject": f"spread {c.get('spread_pct')}% above {max_spread}% gate"})
            continue
        exp_chk = expiry_gate(session, entry, strike, spot, option_type)
        if not exp_chk.get("ok"):
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": exp_chk.get("reason")})
            continue
        net_rr = _f(sizing["target"].get("net_profit")) / max(_f(sizing.get("sl_loss_net")), 1.0)
        if net_rr < rr_req - 0.02:
            evaluated.append({**c, "premium": entry, "ask": entry,
                              "reject": f"net reward/risk {net_rr:.2f} below {rr_req:.2f}"})
            continue
        quality = 100 - abs(delta - 0.55) * 140 - _f(c.get("spread_pct")) * 12
        if true_itm:
            quality += 4
        evaluated.append({
            **c, "entry": round(entry, 2), "premium": entry, "ask": entry,
            "sizing": sizing, "friction": friction, "expiry_check": exp_chk,
            "fair_rr": round(net_rr, 2), "net_target": _f(sizing["target"].get("net_profit")),
            "net_sl": _f(sizing.get("sl_loss_net")),
            "stop_points": round(sl_points, 2),
            "target_points": round(target_points, 2),
            "structural_stop_points": round(raw_sl_points, 2),
            "score": round(quality, 2), "reject": None,
        })
    valid = [e for e in evaluated if not e.get("reject")]
    if not valid:
        reasons = [e.get("reject") for e in evaluated if e.get("reject")]
        return {"error": "No strike passes LuxAlgo contract/delta/charges/risk gates.",
                "detail": reasons[:5], "evaluated": evaluated[:8]}
    valid.sort(key=lambda e: e["score"], reverse=True)
    best = valid[0]
    entry = best["entry"]
    sizing = best["sizing"]
    target = sizing["target"]
    sl = sizing["sl_premium"]
    charges = round_trip_charges_for(entry, target["exit_premium"], int(sizing["quantity"]))
    deployed = entry * int(sizing["quantity"])
    contract_label = (f"NIFTY {chain.get('expiry') or (snap.get('expiry') or {}).get('date') or ''} "
                      f"{int(best['strike'])} {option_type}").strip()
    return {
        "symbol": "NIFTY",
        "expiry": chain.get("expiry") or (snap.get("expiry") or {}).get("date"),
        "strike": best["strike"], "option_type": option_type,
        "contract_label": contract_label, "moneyness": best.get("moneyness"),
        "premium": entry, "premium_range": [round(max(entry * 0.985, 0.05), 2), round(entry * 1.015, 2)],
        "bid": best.get("bid"), "ask": best.get("ask"),
        "spread_pct": best.get("spread_pct"),
        "iv": best.get("iv"), "delta": best.get("delta"), "gamma": best.get("gamma"),
        "theta": best.get("theta"), "days_to_expiry": best.get("days_to_expiry"),
        "oi": best.get("oi"), "chg_oi": best.get("chg_oi"),
        "sizing": sizing, "lots": sizing["lots"], "quantity": sizing["quantity"],
        "deployed_capital": round(deployed, 2),
        "max_loss": round(_f(sizing.get("sl_loss_net")), 2),
        "stop_loss": {
            "premium": sl, "points": round(entry - sl, 2),
            "pct": round((entry - sl) / entry * 100, 2) if entry else 0.0,
            "source": "luxalgo_structure",
            "note": (f"LuxAlgo structural stop: spot risk {abs(spot - spot_stop):.1f} pts × delta "
                     f"{abs(_f(best.get('delta'))):.2f} ≈ {best['stop_points']} premium points."),
        },
        "fair_rr": best.get("fair_rr"),
        "target": {
            "premium": target["exit_premium"], "points": target["points"],
            "gross_pct": target["gross_pct"], "net_pct": target["net_pct"],
            "gross_profit": target["gross_profit"], "net_profit": target["net_profit"],
            "charges": target["charges"],
            "requested_target_points": best["target_points"],
            "target_rr": rr_req,
            "note": (f"LuxAlgo {rr_req:.1f}R target solved on net P&L after charges and full exit. "
                     "One lot / full exit; no averaging."),
            "runner": None,
        },
        "friction": best["friction"], "expiry_check": best["expiry_check"],
        "small_target": {"enabled": False},
        "luxalgo": {
            "rr_required": rr_req, "net_rr": best["fair_rr"],
            "spot_stop": round(spot_stop, 2),
            "stop_points": best["stop_points"],
            "evaluated_strikes": [
                {k: e.get(k) for k in ("strike", "premium", "delta", "moneyness", "spread_pct", "reject")}
                for e in evaluated[:9]
            ],
        },
    }


def round_trip_charges_for(entry: float, exit_px: float, qty: int) -> dict[str, float]:
    from backend.quant.sizing import round_trip_charges
    return round_trip_charges(entry, exit_px, qty)


# ---------------------------------------------------------------------------
# Top-level signal generation
# ---------------------------------------------------------------------------
def _lux_market_summary(snap: dict[str, Any], analysis: dict[str, Any],
                        signal: dict[str, Any]) -> dict[str, Any]:
    session = snap.get("session") or {}
    meta = snap.get("meta") or {}
    chain = snap.get("option_chain") or {}
    return {
        "engine_mode": ENGINE_MODE,
        "engine_label": ENGINE_LABEL,
        "source": meta.get("source"), "source_label": meta.get("source_label"),
        "spot": (snap.get("spot") or {}).get("price"),
        "session": session.get("label"),
        "feed_health": meta.get("feed_health"),
        "colored_trend": analysis.get("colored_trend"),
        "structure": {"internal": (analysis.get("internal") or {}).get("trend"),
                      "swing": (analysis.get("swing") or {}).get("trend")},
        "premium_discount_zone": (analysis.get("premium_discount") or {}).get("zone"),
        "premium_discount_pct": (analysis.get("premium_discount") or {}).get("position_pct"),
        "active_order_blocks": sum(1 for k in ("internal", "swing") for ob in
                                   ((analysis.get("order_blocks") or {}).get(k) or [])
                                   if ob.get("active")),
        "active_fvgs": sum(1 for g in (analysis.get("fvgs") or []) if g.get("active")),
        "equal_highs": len(analysis.get("equal_highs") or []),
        "equal_lows": len(analysis.get("equal_lows") or []),
        "option_chain_expiry": chain.get("expiry") if chain.get("available") else None,
        "signal_action": signal.get("action"),
        "signal_setup": (signal.get("setup") or {}).get("name"),
        "signal_score": signal.get("confidence"),
    }


def generate_luxalgo_signal(
    snap: dict[str, Any],
    risk: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
    daily_locked: bool = False,
    daily_lock_reason: str | None = None,
) -> dict[str, Any]:
    """Generate a signal using ONLY the LuxAlgo SMC engine."""
    cfg = lux_config(config)
    risk = risk or {}
    session = snap.get("session") or {}
    simulated = bool((snap.get("meta") or {}).get("simulated"))
    analysis = analyze_luxalgo(snap, cfg)
    primary, tf_min = _primary_series(snap, cfg)
    side_ctx = {side: _fx_side_checks(side, analysis, cfg) for side in ("bullish", "bearish")}
    analysis["side_scores"] = {
        side: {k: side_ctx[side][k] for k in ("score", "tier", "passed", "total", "failed", "checks", "room")}
        for side in ("bullish", "bearish")
    }
    analysis["bias"] = ("bullish" if side_ctx["bullish"]["score"] > side_ctx["bearish"]["score"]
                        else "bearish" if side_ctx["bearish"]["score"] > side_ctx["bullish"]["score"]
                        else "neutral")
    analysis["confluence_bias"] = analysis["bias"]
    analysis["generated_at"] = datetime.now(IST).isoformat()
    entry_win = _entry_window(session)
    base = {
        "engine_mode": ENGINE_MODE,
        "engine_label": ENGINE_LABEL,
        "luxalgo": analysis,
        "constraints": {**{k: risk.get(k) for k in (
            "budget", "capital", "max_loss_per_trade", "daily_max_loss", "max_lots",
            "max_spread_pct", "min_premium", "max_open_positions", "scalp_max_lots")},
            "engine_mode": ENGINE_MODE, "luxalgo": cfg},
        "generated_at": datetime.now(IST).isoformat(),
        "event_risk": snap.get("event_risk") or {},
        "entry_window": entry_win,
        "strategy_board": [],
    }
    now_hm = _hm(session.get("ist_time"))
    preopen = (not bool(session.get("market_open", True))) or bool(
        session.get("is_trading_day") and not session.get("market_open") and not simulated
    )
    if preopen:
        phase = str(session.get("phase") or "")
        reason = ("Pre-open: wait for the 09:15 regular session; the LuxAlgo SMC entry window starts at 09:25."
                  if phase.startswith("pre_open") else
                  "Regular market is closed; LuxAlgo SMC fresh entries are suppressed.")
        out = {
            **base, "action": "NO_TRADE", "direction": None, "setup": None, "contract": None,
            "confidence": 0, "confidence_kind": "preopen", "candidates": [],
            "context": {**(side_ctx[analysis["bias"]] if analysis["bias"] in side_ctx else side_ctx["bullish"]),
                        "market_scan": True, "bias": analysis["bias"]},
            "confluence": None, "no_trade_reasons": [reason],
            "warnings": ["LuxAlgo SMC mode is independent of Sanyam: no Sanyam pivot/EMA/scalp filters are applied."],
            "confirmed": False, "call_tier": "no_trade", "confidence_level": "NONE",
            "bar_complete": True, "hypothesis": None,
            "ai": {"enabled": False, "verdict": "SKIPPED", "grounded": True,
                   "note": "LuxAlgo SMC mode uses its own deterministic engine only; AI review is disabled."},
        }
        out["market"] = _lux_market_summary(snap, analysis, out)
        return out
    if daily_locked:
        out = {
            **base, "action": "NO_TRADE", "direction": None, "setup": None, "contract": None,
            "confidence": 0, "confidence_kind": "readiness",
            "candidates": [], "context": {**side_ctx["bullish"], "market_scan": True},
            "confluence": None,
            "no_trade_reasons": [daily_lock_reason or "Daily trading lock is active."],
            "warnings": ["No new LuxAlgo SMC entries while the daily lock is active."],
            "confirmed": False, "call_tier": "no_trade", "confidence_level": "NONE",
            "bar_complete": True, "hypothesis": None,
            "ai": {"enabled": False, "verdict": "SKIPPED", "grounded": True,
                   "note": "LuxAlgo SMC mode uses its own deterministic engine only; AI review is disabled."},
        }
        out["market"] = _lux_market_summary(snap, analysis, out)
        return out
    windows = cfg.get("entry_windows") or [["09:25", "15:20"]]
    if now_hm is not None and not _in_windows(now_hm, windows):
        out = {
            **base, "action": "NO_TRADE", "direction": None, "setup": None, "contract": None,
            "confidence": 0, "confidence_kind": "readiness", "candidates": [],
            "context": {**side_ctx["bullish"], "market_scan": True, "bias": analysis["bias"]},
            "confluence": None,
            "no_trade_reasons": [f"Outside LuxAlgo SMC entry windows ({', '.join(f'{a}–{b}' for a, b in windows)} IST)."],
            "warnings": ["Capital preservation is a position: WAIT is a valid decision."],
            "confirmed": False, "call_tier": "no_trade", "confidence_level": "NONE",
            "bar_complete": True, "hypothesis": None,
            "ai": {"enabled": False, "verdict": "SKIPPED", "grounded": True,
                   "note": "LuxAlgo SMC mode uses its own deterministic engine only; AI review is disabled."},
        }
        out["market"] = _lux_market_summary(snap, analysis, out)
        return out

    candidates_all: list[dict[str, Any]] = []
    for side in ("bullish", "bearish"):
        candidates_all.extend(_candidate_set(snap, analysis, cfg, primary, side_ctx, side))
    candidates_all.sort(key=lambda c: (c.get("score", 0), c["extra"].get("rr", 0)), reverse=True)
    min_conf = _f(cfg.get("min_confidence"), 60)
    min_checks = int(cfg.get("min_confluence_checks") or 2) if bool(cfg.get("confluence_filter", True)) else 0
    qualified = []
    for c in candidates_all:
        side = c["side"]
        ctx = side_ctx[side]
        if bool(cfg.get("confluence_filter", True)) and int(ctx.get("passed") or 0) < min_checks:
            continue
        if int(c.get("score", 0)) >= min_conf:
            qualified.append(c)

    def wait(reason: list[str], top: dict | None = None, conf_kind: str = "readiness",
             conf: int | None = None) -> dict[str, Any]:
        if top:
            ctx = side_ctx[top["side"]]
        else:
            # Show the stronger/active side's actual checklist, not always bullish.
            bias_side = analysis.get("bias")
            if bias_side not in side_ctx:
                bias_side = "bearish" if side_ctx["bearish"]["score"] > side_ctx["bullish"]["score"] else "bullish"
            ctx = side_ctx[bias_side]
        if top:
            conf_ctx = top.get("context") or ctx
        else:
            conf_ctx = {**ctx, "market_scan": True, "bias": analysis["bias"]}
        out = {
            **base, "action": "NO_TRADE", "direction": top.get("side") if top else None,
            "setup": top, "contract": None,
            "confidence": int(conf if conf is not None else (top.get("score") if top else max(
                side_ctx["bullish"]["score"], side_ctx["bearish"]["score"]))),
            "confidence_kind": conf_kind,
            "candidates": candidates_all[:12], "context": conf_ctx,
            "confluence": (top.get("confluence") if top else None),
            "no_trade_reasons": reason,
            "warnings": [
                "LuxAlgo SMC mode is independent of Sanyam: no Sanyam pivot/EMA/scalp filters are applied.",
                "Capital preservation is a position: WAIT is the default unless SMC structure + confluence qualify.",
            ],
            "confirmed": False, "call_tier": "no_trade", "confidence_level": "NONE",
            "bar_complete": True, "hypothesis": None,
            "ai": {"enabled": False, "verdict": "SKIPPED", "grounded": True,
                   "note": "LuxAlgo SMC mode uses its own deterministic engine only; AI review is disabled."},
        }
        out["market"] = _lux_market_summary(snap, analysis, out)
        return out

    if not candidates_all:
        reasons = [
            f"No recent LuxAlgo SMC trigger on completed {cfg.get('timeframe')} bars "
            f"(internal trend {analysis['internal'].get('trend')}, swing trend {analysis['swing'].get('trend')}, "
            f"coloured trend {analysis.get('colored_trend')})."
        ]
        # Surface the most relevant confluence failures for the stronger side.
        bias = analysis["bias"] if analysis["bias"] in side_ctx else "bullish"
        failed = side_ctx[bias].get("failed") or []
        if failed:
            reasons.append(f"{bias.title()} confluence failed: {', '.join(failed[:4])}.")
        return wait(reasons, top=None, conf_kind="readiness")

    # If structure candidates existed but failed quality/confluence, report wait.
    if not qualified:
        top = candidates_all[0]
        ctx = side_ctx[top["side"]]
        reasons = []
        if int(top.get("score", 0)) < min_conf:
            reasons.append(f"Top LuxAlgo setup '{top.get('name')}' scored {top.get('score')}/100, below {min_conf:.0f} required.")
        if bool(cfg.get("confluence_filter", True)) and int(ctx.get("passed") or 0) < min_checks:
            reasons.append(f"Confluence filter needs {min_checks} checks; {top.get('name')} passed {ctx.get('passed')}/{ctx.get('total')} "
                           f"(failed: {', '.join(ctx.get('failed') or [])}).")
        if not reasons:
            reasons.append("No LuxAlgo SMC setup met the configured quality gate.")
        return wait(reasons, top=top, conf_kind="setup_wait", conf=int(top.get("score") or 0))

    chosen = qualified[0]
    contract = choose_lux_contract(snap, chosen, cfg, risk)
    if not contract or contract.get("error"):
        detail = (contract or {}).get("detail") or []
        reason = [
            "No strike passes LuxAlgo delta/ATM-ITM/charges/risk gates.",
            *detail[:3],
            f"Top setup: {chosen.get('name')} scored {chosen.get('score')}/100.",
        ]
        return wait(reason, top=chosen, conf_kind="setup_wait", conf=int(chosen.get("score") or 0))

    side = chosen["side"]
    ctx = side_ctx[side]
    spot = _f(analysis.get("spot"))
    trigger = chosen.get("trigger_level") or {}
    trigger_price = _f(trigger.get("price"))
    extra = chosen.get("extra") or {}
    spot_stop = _f(extra.get("spot_sl"))
    if not spot_stop:
        # _candidate already stores the structural stop in extra.spot_sl.
        spot_stop = _f(extra.get("spot_sl"))
    entry = _f(contract.get("premium"))
    entry_low = round(max(entry * 0.985, 0.05), 2)
    entry_high = round(entry * 1.012, 2)
    score = int(chosen.get("score") or 0)
    tier = _tier_for(score, cfg)
    validity = (
        f"Valid while Nifty spot holds above the LuxAlgo invalidation {spot_stop:.2f} and structure remains bullish."
        if side == "bullish" else
        f"Valid while Nifty spot holds below the LuxAlgo invalidation {spot_stop:.2f} and structure remains bearish."
    )
    rationale = list(chosen.get("logic") or [])
    rationale = [
        f"SETUP: {chosen.get('name')} on {chosen.get('timeframe')} — {chosen.get('logic')}",
        f"STRUCTURE: internal {analysis['internal'].get('trend')} · swing {analysis['swing'].get('trend')} · coloured {analysis.get('colored_trend')}.",
        f"ZONE: {analysis.get('premium_discount', {}).get('zone')} "
        f"({_f(analysis.get('premium_discount', {}).get('position_pct')) * 100:.1f}% of dealing range) · "
        f"confluence {ctx.get('passed')}/{ctx.get('total')} ({ctx.get('tier')}, {ctx.get('score')}/100).",
        f"CONTRACT: {contract.get('moneyness')} {int(contract.get('strike'))} {contract.get('option_type')} · "
        f"delta {_f(contract.get('delta')):.2f} · net RR {contract.get('fair_rr')}:1.",
    ]
    supports = []
    if ctx.get("order_block"):
        ob = ctx["order_block"]
        supports.append(f"OB {ob.get('low')}–{ob.get('high')} ({ob.get('kind')})")
    if ctx.get("fvg"):
        fvg = ctx["fvg"]
        supports.append(f"FVG {fvg.get('low')}–{fvg.get('high')}")
    if ctx.get("equal_level"):
        eq = ctx["equal_level"]
        supports.append(f"equal {'highs' if eq.get('kind') == 'equal_highs' else 'lows'} {eq.get('level')}")
    if supports:
        rationale.append("SMC CONFLUENCE: " + " · ".join(supports) + ".")
    # Store the exact spot stop in setup extra for validity and UI.
    chosen = {**chosen, "extra": {**extra, "spot_sl": round(spot_stop, 2)}}
    auto_floor = _f(cfg.get("auto_min_quality"), 55.0)
    auto_ok = bool(score > auto_floor and tier in {"A", "B"})
    auto_note = (
        f"LuxAlgo SMC confirmed: quality {score} > {auto_floor:g} and tier {tier} (A/B only)."
        if auto_ok else
        f"LuxAlgo SMC auto-entry gate not met: quality {score} / tier {tier}."
    )
    signal = {
        **base,
        "action": f"BUY_{chosen['option_type']}",
        "direction": side,
        "setup": chosen,
        "contract": contract,
        "confidence": score,
        "confidence_kind": "setup",
        "confidence_level": "HIGH" if score >= 80 else "MEDIUM",
        "confirmed": True,
        "call_tier": "confirmed",
        "raw_score": score,
        "quality_score": score,
        "quality_tier": tier,
        "quality_passed": int(ctx.get("passed") or 0),
        "quality_total": int(ctx.get("total") or 0),
        "high_quality_advisory": False,
        "auto_eligible": auto_ok,
        "advisory_auto_eligible": False,
        "auto_eligibility_reason": auto_note,
        "advisory_reasons": [],
        "ai": {"enabled": False, "verdict": "SKIPPED", "grounded": True,
               "note": "LuxAlgo SMC mode uses its own deterministic engine only; AI review is disabled."},
        "small_target_enabled": False,
        "small_target": {"enabled": False},
        "hypothesis": {
            "headline": f"LuxAlgo SMC {side} setup: {chosen.get('name')}",
            "state": "actionable",
            "trigger": {"name": trigger.get("name"), "price": trigger_price},
            "spot": round(spot, 2),
            "invalidation": round(spot_stop, 2),
            "needs": [
                f"Hold {'above' if side == 'bullish' else 'below'} {trigger_price:.2f} ({trigger.get('name')}).",
                "Keep the SMC confluence intact (structure + OB/FVG/liquidity zone).",
            ],
            "success_path": [
                f"Target {contract.get('target', {}).get('premium')} ({contract.get('fair_rr')}R net).",
                f"Hard structural stop {contract.get('stop_loss', {}).get('premium')}.",
            ],
        },
        "confidence_breakdown": chosen.get("parts") or {},
        "context": {**ctx, "market_scan": True, "engine_mode": ENGINE_MODE,
                    "bias": side, "checks": ctx.get("checks")},
        "confluence": chosen.get("confluence") or {"score": ctx.get("score"), "tier": ctx.get("tier"),
                                                    "passed": ctx.get("passed"), "total": ctx.get("total"),
                                                    "failed": ctx.get("failed")},
        "rationale": rationale,
        "invalidation": validity,
        "entry_validity": validity,
        "entry_zone": {"low": entry_low, "high": entry_high, "suggested": entry},
        "candidates": candidates_all[:12],
        "no_trade_reasons": [],
        "warnings": [
            "LuxAlgo SMC mode is independent of Sanyam: its calls use SMC structure, order blocks, FVG, equal highs/lows, MTF levels and premium/discount only.",
            "Paper only. One lot full exit at structural stop or R:R target; no averaging.",
        ],
    }
    signal["market"] = _lux_market_summary(snap, analysis, signal)
    return signal


def scan_summary_lux(snap: dict[str, Any], signal: dict[str, Any]) -> dict[str, Any]:
    """Compact market digest for LuxAlgo logs (no Sanyam indicators)."""
    analysis = signal.get("luxalgo") or analyze_luxalgo(snap, (signal.get("constraints") or {}).get("luxalgo"))
    return _lux_market_summary(snap, analysis, signal)
