"""HFT-inspired microstructure gates, regime classification and staleness checks.

These are deliberately conservative: they can only DOWNGRADE or BLOCK a signal
that the pivot/pattern/OI engine produced. They never create a trade.
"""

from __future__ import annotations

from typing import Any

from backend.config import (
    MAX_CHARGE_PCT_OF_NOTIONAL,
    MIDDAY_CHOP_END,
    MIDDAY_CHOP_START,
    OPENING_OR_CHAOS_END,
    STALE_OPTION_SECONDS,
    STALE_SPOT_SECONDS,
)
from backend.quant.indicators import volume_zscore


def liquidity_gate(leg: dict[str, Any], max_spread_pct: float = 1.5) -> dict[str, Any]:
    bid = float(leg.get("bid") or 0)
    ask = float(leg.get("ask") or 0)
    mid = float(leg.get("mid") or ((bid + ask) / 2 if bid and ask else 0))
    spread_pct = float(leg.get("spread_pct") or 0)
    if mid <= 0:
        return {"ok": False, "severity": "fail", "spread_pct": None,
                "reason": "No two-sided quote available for this strike.", "imbalance": None}
    if not spread_pct:
        spread_pct = (ask - bid) / mid * 100 if mid else 999
    bid_qty = float(leg.get("bid_qty") or 0)
    ask_qty = float(leg.get("ask_qty") or 0)
    imbalance = None
    if bid_qty + ask_qty > 0:
        imbalance = round((bid_qty - ask_qty) / (bid_qty + ask_qty), 3)
    ok = spread_pct <= max_spread_pct and ask > bid
    severity = "ok" if ok else ("warn" if spread_pct <= max_spread_pct * 1.6 else "fail")
    return {
        "ok": ok,
        "severity": severity,
        "spread_pct": round(spread_pct, 3),
        "spread_rupees": round(ask - bid, 2),
        "mid": round(mid, 2),
        "imbalance": imbalance,
        "reason": (
            f"Spread {spread_pct:.2f}% is within the {max_spread_pct:.1f}% gate."
            if ok else
            f"Spread {spread_pct:.2f}% exceeds the {max_spread_pct:.1f}% gate — slippage risk."
        ),
    }


def order_flow(candles: list[dict], lookback: int = 20) -> dict[str, Any]:
    """Signed-volume order-flow proxy (VPIN-style, no tick data required)."""
    if not candles:
        return {"buy_pressure": 0, "sell_pressure": 0, "vpin": 0, "volume_z": 0,
                "imbalance": 0, "aggressive_side": None}
    subset = candles[-lookback:]
    buy = sell = 0.0
    zero_volume = all(float(c.get("v") or 0) <= 0 for c in subset)
    for c in subset:
        rng = max(float(c["h"]) - float(c["l"]), 1e-9)
        close_loc = (float(c["c"]) - float(c["l"])) / rng
        vol = 1.0 if zero_volume else float(c.get("v") or 0)
        buy += vol * close_loc
        sell += vol * (1 - close_loc)
    total = buy + sell
    vpin = abs(buy - sell) / total if total else 0.0
    imbalance = (buy - sell) / total if total else 0.0
    last = subset[-1]
    last_rng = max(float(last["h"]) - float(last["l"]), 1e-9)
    last_bias = (float(last["c"]) - float(last["o"])) / last_rng
    return {
        "buy_pressure": round(buy, 1),
        "sell_pressure": round(sell, 1),
        "vpin": round(vpin, 3),
        "imbalance": round(imbalance, 3),
        "last_candle_bias": round(last_bias, 3),
        "aggressive_side": "buyers" if imbalance > 0.08 else ("sellers" if imbalance < -0.08 else "balanced"),
        "volume_z": volume_zscore(candles, lookback),
        "proxy": "equal_weight_flow" if zero_volume else "volume_weighted",
    }


def micro_momentum(candles: list[dict], n: int = 3) -> dict[str, Any]:
    """Short-horizon directional persistence from closed 1m/5m candles."""
    if len(candles) < n + 1:
        return {"score": 0.0, "direction": "neutral", "streak": 0, "body_bias": 0.0}
    subset = candles[-n:]
    body_sum = 0.0
    range_sum = 0.0
    up = down = 0
    for c in subset:
        o, h, l, cl = float(c["o"]), float(c["h"]), float(c["l"]), float(c["c"])
        body = cl - o
        rng = max(h - l, 1e-9)
        body_sum += body / rng
        range_sum += (cl - l) / rng
        if body > 0:
            up += 1
        elif body < 0:
            down += 1
    streak = 0
    for c in reversed(candles):
        b = float(c["c"]) - float(c["o"])
        if b == 0:
            break
        s = 1 if b > 0 else -1
        if streak == 0:
            streak = s
        elif (streak > 0 and s > 0) or (streak < 0 and s < 0):
            streak += s
        else:
            break
    score = body_sum / max(n, 1)
    direction = "bullish" if score > 0.06 else ("bearish" if score < -0.06 else "neutral")
    return {
        "score": round(float(score), 3),
        "direction": direction,
        "streak": streak,
        "body_bias": round(float(body_sum / max(n, 1)), 3),
        "close_location": round(float(range_sum / max(n, 1)), 3),
        "up_bars": up,
        "down_bars": down,
    }


def sweep_reclaim(candles: list[dict], level: float, side: str) -> bool:
    """Detect a stop-run / liquidity sweep and reclaim of a level.

    Bullish: the last 2 candles traded below the level but closed back above it.
    Bearish: traded above the level but closed back below it.
    """
    if len(candles) < 2 or not level:
        return False
    last = candles[-1]
    if side == "bullish":
        return float(last["l"]) < level and float(last["c"]) > level
    return float(last["h"]) > level and float(last["c"]) < level


def range_position(candles: list[dict], n: int = 20) -> float:
    if len(candles) < 2:
        return 0.5
    subset = candles[-min(n, len(candles)):]
    hi = max(float(c["h"]) for c in subset)
    lo = min(float(c["l"]) for c in subset)
    return round((float(subset[-1]["c"]) - lo) / max(hi - lo, 1e-9), 3)


def vix_regime(vix: float | None, change_pct: float | None = None) -> dict[str, Any]:
    if vix is None:
        return {"regime": "unknown", "label": "VIX unavailable", "score": 0, "size_multiplier": 1.0}
    if vix < 12:
        regime, label, score, mult = "low_vol", "Low Volatility Compression", 1, 0.85
    elif vix < 17:
        regime, label, score, mult = "normal", "Normal Trend Regime", 2, 1.0
    elif vix < 22:
        regime, label, score, mult = "elevated", "Elevated Volatility", 1, 0.8
    else:
        regime, label, score, mult = "panic", "High Volatility Expansion / Panic", 0, 0.5
    if change_pct is not None and change_pct > 6:
        mult = min(mult, 0.6)
        label += " — VIX spiking intraday"
    return {"regime": regime, "label": label, "score": score,
            "size_multiplier": mult, "level": vix, "change_pct": change_pct}


def time_of_day_gate(session: dict[str, Any]) -> dict[str, Any]:
    """Block opening-range chaos and penalise midday chop."""
    phase = session.get("phase")
    hour = int((session.get("ist_time") or "00:00:00").split(":")[0])
    minute = int((session.get("ist_time") or "00:00:00").split(":")[1])
    hm = (hour, minute)
    if phase in {"pre_open", "pre_open_wait"}:
        return {
            "ok": False, "severity": "warn", "score": -20,
            "reason": "Pre-open: wait for the 09:15 regular session.",
            "label": "Pre-Open",
        }
    if phase == "opening_range":
        return {
            "ok": False, "severity": "warn", "score": -12,
            "reason": "09:15–09:30 opening-range chaos: raw entries blocked unless ORB + OI alignment score ≥ 85.",
            "label": "High Volatility Opening Window",
            "orb_required": True,
        }
    if MIDDAY_CHOP_START <= hm < MIDDAY_CHOP_END:
        return {
            "ok": True, "severity": "warn", "score": -8,
            "reason": "11:30–13:30 midday chop: requires a multi-sigma volume/flow breakout.",
            "label": "Midday Chop Window",
            "orb_required": False,
        }
    if phase in {"afternoon", "trend_window"}:
        return {"ok": True, "severity": "ok", "score": 4, "reason": "Prime trend window.", "label": "Prime Window"}
    if phase == "closing":
        return {"ok": True, "severity": "warn", "score": -5,
                "reason": "Closing hour: reduce holding time; avoid fresh far-OTM entries.",
                "label": "Closing Hour"}
    return {"ok": True, "severity": "ok", "score": 0, "reason": "Standard session.", "label": "Standard"}


def expiry_gate(session: dict[str, Any], premium: float, strike: float, spot: float, option_type: str) -> dict[str, Any]:
    if not session.get("is_expiry_day"):
        return {"ok": True, "severity": "ok", "reason": "Not expiry day."}
    if not session.get("theta_warning"):
        return {"ok": True, "severity": "warn",
                "reason": "Expiry day: gamma expands through the session — keep stops mechanical."}
    otm_distance = abs(strike - spot)
    far_otm = otm_distance >= 200
    return {
        "ok": not far_otm,
        "severity": "warn",
        "reason": (
            "Expiry-day theta/gamma guard: after 13:30 IST far-OTM options (≥200 pts) "
            "decay too fast to hold. Prefer ATM/ITM or stand aside."
            if far_otm else
            "Expiry-day theta/gamma guard active: manage aggressively after 13:30 IST."
        ),
    }


def staleness_gate(spot_age_s: float | None, chain_age_s: float | None,
                   option_stale_seconds: int = STALE_OPTION_SECONDS,
                   spot_stale_seconds: int = STALE_SPOT_SECONDS) -> dict[str, Any]:
    feed_ok = chain_age_s is not None and chain_age_s <= option_stale_seconds
    spot_ok = spot_age_s is not None and spot_age_s <= spot_stale_seconds
    if chain_age_s is None or spot_age_s is None:
        label = "UNKNOWN"
    elif feed_ok and spot_ok:
        label = f"LIVE <{max(int(chain_age_s), int(spot_age_s)) + 1}s"
    elif feed_ok:
        label = "DELAYED (spot)"
    else:
        label = "DELAYED"
    return {
        "ok": feed_ok and spot_ok,
        "severity": "ok" if feed_ok and spot_ok else "fail",
        "feed_label": label,
        "spot_age_s": round(spot_age_s, 2) if spot_age_s is not None else None,
        "chain_age_s": round(chain_age_s, 2) if chain_age_s is not None else None,
        "reason": (
            "Feeds are fresh."
            if feed_ok and spot_ok
            else f"Spot price is older than {spot_stale_seconds}s — live buy signals suppressed."
            if feed_ok
            else f"Option chain data is older than {option_stale_seconds}s — live buy signals suppressed."
            if spot_ok
            else "Spot and option-chain data are stale — live buy signals suppressed."
        ),
    }


def charge_gate(entry_premium: float, qty: int) -> dict[str, Any]:
    from backend.quant.sizing import round_trip_charges, net_target_price
    if entry_premium <= 0 or qty <= 0:
        return {"ok": False, "severity": "fail", "reason": "Invalid premium/quantity."}
    notional = entry_premium * qty
    ch = round_trip_charges(entry_premium, entry_premium * 1.2, qty)["total"]
    pct = ch / notional * 100
    return {
        "ok": pct <= MAX_CHARGE_PCT_OF_NOTIONAL,
        "severity": "ok" if pct <= MAX_CHARGE_PCT_OF_NOTIONAL else "fail",
        "pct": round(pct, 3),
        "charges": round(ch, 2),
        "reason": (
            f"Round-trip friction {pct:.2f}% of deployed capital."
            if pct <= MAX_CHARGE_PCT_OF_NOTIONAL else
            f"Round-trip friction {pct:.2f}% exceeds {MAX_CHARGE_PCT_OF_NOTIONAL:.1f}% — "
            f"premium too low at this lot size; choose a higher-premium strike."
        ),
    }
