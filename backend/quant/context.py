"""Multi-timeframe + microstructure confluence context.

This module only reads closed candles and the point-in-time snapshot. It never
fetches data, never looks ahead, and never creates a trade on its own. Its job
is to answer one question for an already-generated setup:

    "Do independent timeframes and microstructure agree with this direction?"

The output is deterministic and bounded. It is used in two ways:

* a small score nudge (±6) so context matters without dominating the setup, and
* optional hard gates (`context_mode`) for research/quality profiles.
"""

from __future__ import annotations

from typing import Any

from backend.quant.microstructure import micro_momentum, range_position, sweep_reclaim


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def volume_profile(candles: list[dict], bins: int = 24, lookback: int = 80) -> dict[str, Any]:
    """Approximate volume profile from OHLCV bars.

    Index candles often have zero volume. In that case each bar is weighted
    equally by its time at price, which is a price-profile proxy rather than a
    fabricated volume number. The result is labelled accordingly.
    """
    if len(candles) < 5:
        return {"available": False}
    subset = candles[-min(lookback, len(candles)):]
    prices = [(_f(c["h"]) + _f(c["l"]) + _f(c["c"])) / 3 for c in subset]
    vols = [_f(c.get("v")) for c in subset]
    zero_volume = all(v <= 0 for v in vols)
    weights = [1.0 for _ in subset] if zero_volume else [max(v, 0.0) for v in vols]
    lo, hi = min(prices), max(prices)
    if hi - lo < 1e-9:
        return {"available": False}
    width = (hi - lo) / bins
    bucket_w = [0.0] * bins
    bucket_p = [lo + (i + 0.5) * width for i in range(bins)]
    for p, w in zip(prices, weights):
        idx = min(max(int((p - lo) / width), 0), bins - 1)
        bucket_w[idx] += w
    total = sum(bucket_w) or 1.0
    poc_idx = max(range(bins), key=lambda i: bucket_w[i])
    # Expand the value area around the POC until 70% of weight is covered.
    included = {poc_idx}
    covered = bucket_w[poc_idx]
    left = right = poc_idx
    target = total * 0.70
    while covered < target and (left > 0 or right < bins - 1):
        left_w = bucket_w[left - 1] if left > 0 else -1.0
        right_w = bucket_w[right + 1] if right < bins - 1 else -1.0
        if right_w >= left_w:
            right += 1
            included.add(right)
            covered += max(right_w, 0.0)
        else:
            left -= 1
            included.add(left)
            covered += max(left_w, 0.0)
    val = bucket_p[min(included)]
    vah = bucket_p[max(included)]
    price = prices[-1]
    if price > vah:
        position = "above_value"
    elif price < val:
        position = "below_value"
    else:
        position = "inside_value"
    return {
        "available": True,
        "poc": round(bucket_p[poc_idx], 2),
        "vah": round(vah, 2),
        "val": round(val, 2),
        "price": round(price, 2),
        "position": position,
        "value_area_pct": round(covered / total * 100, 1),
        "proxy": "equal_weight_price_profile" if zero_volume else "volume_profile",
        "high": round(hi, 2),
        "low": round(lo, 2),
    }


def opening_range(candles_1m: list[dict], minutes: int = 15) -> dict[str, Any]:
    """First N minutes of the session: high/low/mid and current position."""
    if len(candles_1m) < minutes:
        return {"available": False, "reason": f"needs {minutes} one-minute bars"}
    window = candles_1m[:minutes]
    high = max(_f(c["h"]) for c in window)
    low = min(_f(c["l"]) for c in window)
    close = _f(candles_1m[-1]["c"])
    width = max(high - low, 1e-9)
    if close > high:
        state = "above"
    elif close < low:
        state = "below"
    else:
        state = "inside"
    return {
        "available": True,
        "high": round(high, 2),
        "low": round(low, 2),
        "mid": round((high + low) / 2, 2),
        "width": round(width, 2),
        "state": state,
        "bars_after": len(candles_1m) - minutes,
        "position": round((close - low) / width, 3),
    }


def volatility_state(candles: list[dict], atr: float, lookback: int = 60) -> dict[str, Any]:
    """ATR expansion/compression versus its own recent baseline."""
    if len(candles) < 20:
        return {"available": False, "state": "unknown", "ratio": 1.0}
    subset = candles[-min(lookback, len(candles)):]
    trs: list[float] = []
    for i in range(1, len(subset)):
        h, l = _f(subset[i]["h"]), _f(subset[i]["l"])
        pc = _f(subset[i - 1]["c"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < 14:
        return {"available": False, "state": "unknown", "ratio": 1.0}
    recent = sum(trs[-14:]) / 14
    ordered = sorted(trs)
    median = ordered[len(ordered) // 2] or recent
    ratio = recent / max(median, 1e-9)
    if ratio < 0.82:
        state = "compressed"
    elif ratio > 1.30:
        state = "expanded"
    else:
        state = "normal"
    return {
        "available": True,
        "state": state,
        "ratio": round(ratio, 3),
        "atr_recent": round(recent, 2),
        "atr_median": round(median, 2),
        "atr_input": round(atr, 2),
    }


def momentum_ignition(candles: list[dict], vol_z: float, n: int = 3) -> dict[str, Any]:
    """Three-bar thrust with expanding bodies and at least one volume surge."""
    if len(candles) < n + 1:
        return {"available": False, "direction": "neutral"}
    subset = candles[-n:]
    bodies = []
    for c in subset:
        rng = max(_f(c["h"]) - _f(c["l"]), 1e-9)
        bodies.append((_f(c["c"]) - _f(c["o"])) / rng)
    avg = sum(bodies) / n
    same_dir = all(b > 0 for b in bodies) or all(b < 0 for b in bodies)
    expanding = abs(bodies[-1]) >= abs(bodies[0]) * 0.8
    direction = "bullish" if avg > 0 else "bearish" if avg < 0 else "neutral"
    return {
        "available": True,
        "direction": direction if same_dir else "neutral",
        "avg_body": round(avg, 3),
        "igniting": bool(same_dir and expanding and abs(avg) >= 0.45 and vol_z >= 0.8),
        "volume_z": round(vol_z, 2),
    }


def _check(name: str, ok: bool, weight: float, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": bool(ok), "weight": weight, "detail": detail}


def build_context(
    snap: dict[str, Any],
    bars: list[dict],
    ind: dict[str, Any],
    *,
    side: str,
    setup_id: str,
    trigger_level: float | None,
    atr: float,
    vol_z: float,
    oi_ok: bool,
    target_distance: float,
) -> dict[str, Any]:
    """Score independent confluence for one candidate setup."""
    direction = "bullish" if side == "bullish" else "bearish"
    opposite = "bearish" if side == "bullish" else "bullish"
    mean_reversion = setup_id in {"support_bounce", "resistance_rejection"}
    continuation = setup_id in {
        "pivot_breakout", "pivot_breakdown", "resistance_breakout",
        "support_breakdown", "bullish_retest", "bearish_retest",
    } or setup_id == "market_scan"

    htf = ((snap.get("indicators") or {}).get("15m") or {})
    htf_align = htf.get("ema_alignment")
    htf_basis = htf.get("ema_alignment_basis") or "ema"
    htf_rsi_raw = htf.get("rsi14")
    htf_rsi_source = "15m"
    if htf_rsi_raw is None:
        five = ((snap.get("indicators") or {}).get("5m") or {})
        htf_rsi_raw = five.get("rsi14")
        htf_rsi_source = "5m fallback" if htf_rsi_raw is not None else "unavailable"
    htf_rsi = _f(htf_rsi_raw, 50.0)
    htf_macd = htf.get("macd") or {}
    htf_score = 0
    if htf_align == direction:
        htf_score += 2
    elif htf_align == opposite:
        htf_score -= 2
    # Do not award an RSI point when RSI is unavailable. With the EMA9/21
    # warming fallback, a clean trend alignment alone reaches the pass score.
    if htf_rsi_raw is not None:
        if direction == "bullish" and 45 <= htf_rsi <= 75:
            htf_score += 1
        if direction == "bearish" and 25 <= htf_rsi <= 55:
            htf_score += 1
    if htf_macd:
        if direction == "bullish" and htf_macd.get("bullish"):
            htf_score += 1
        if direction == "bearish" and htf_macd.get("bullish") is False:
            htf_score += 1
    htf_detail = (
        f"15m EMA {htf_align or 'n/a'} ({htf_basis}); "
        f"RSI {htf_rsi:.1f} ({htf_rsi_source}); "
        f"MACD {'bull' if htf_macd.get('bullish') else 'bear' if htf_macd else 'n/a'}."
    )
    checks = [
        _check("htf_trend", htf_score >= 2, 2.0, htf_detail)
    ]

    anchor = (ind.get("vwap") or {})
    anchor_px = _f(anchor.get("vwap"))
    last_close = _f(bars[-1]["c"]) if bars else 0.0
    if anchor_px:
        if mean_reversion:
            distance_atr = abs(last_close - anchor_px) / max(atr, 1e-9)
            anchor_ok = distance_atr <= 2.5
            anchor_detail = f"{anchor.get('proxy') or 'anchor'} {anchor_px:.2f}; {distance_atr:.1f}×ATR away."
        else:
            anchor_ok = (side == "bullish" and last_close > anchor_px) or (side == "bearish" and last_close < anchor_px)
            anchor_detail = f"{anchor.get('proxy') or 'anchor'} {anchor_px:.2f}; price {last_close:.2f}."
        checks.append(_check("anchor", anchor_ok, 2.0, anchor_detail))

    micro = micro_momentum(bars, 3)
    micro_ok = micro.get("direction") in {direction, "neutral"}
    checks.append(_check(
        "micro_momentum", micro_ok, 1.0,
        f"3-bar {micro.get('direction')} score {_f(micro.get('score')):+.2f}, streak {micro.get('streak')}.",
    ))

    if trigger_level is None:
        checks.append(_check(
            "sweep_reclaim", True, 1.5,
            "No setup trigger in a market scan; neutral.",
        ))
    else:
        swept = bool(sweep_reclaim(bars, trigger_level, side))
        checks.append(_check(
            "sweep_reclaim", swept, 1.5,
            "Liquidity sweep and reclaim at the trigger." if swept else "No sweep/reclaim at the trigger.",
        ))

    vp = volume_profile(bars)
    if vp.get("available"):
        if side == "bullish":
            vp_ok = vp["position"] in {"above_value", "inside_value"} and last_close >= vp["val"]
        else:
            vp_ok = vp["position"] in {"below_value", "inside_value"} and last_close <= vp["vah"]
        checks.append(_check(
            "volume_profile", vp_ok, 1.5,
            f"{vp['position']} · POC {vp['poc']} · VA {vp['val']}–{vp['vah']}.",
        ))
    else:
        vp = {"available": False}
        checks.append(_check("volume_profile", True, 0.5, "Profile unavailable; neutral."))

    orb = opening_range((snap.get("candles") or {}).get("1m") or [])
    if orb.get("available"):
        if continuation:
            orb_ok = (side == "bullish" and orb["state"] == "above") or (side == "bearish" and orb["state"] == "below")
        else:
            orb_ok = orb["position"] <= 0.30 if side == "bullish" else orb["position"] >= 0.70
        checks.append(_check(
            "opening_range", orb_ok, 1.0,
            f"OR {orb['low']}–{orb['high']} · price {orb['state']} ({orb['position']:.2f}).",
        ))
    else:
        checks.append(_check("opening_range", True, 0.25, "Opening range still forming; neutral."))

    vol = volatility_state(bars, atr)
    if vol.get("available"):
        if continuation:
            vol_ok = vol["state"] in {"compressed", "expanded", "normal"}
            vol_note = f"{vol['state']} ({vol['ratio']}× median TR)."
        else:
            vol_ok = vol["state"] != "compressed" or vol_z >= 1.0
            vol_note = f"{vol['state']} ({vol['ratio']}× median TR); vol z {vol_z:+.2f}."
        checks.append(_check("volatility", vol_ok, 1.0, vol_note))
    else:
        vol = {"available": False}
        checks.append(_check("volatility", True, 0.5, "Volatility baseline still forming; neutral."))

    sentiment = snap.get("sentiment") or {}
    sent_score = _f(sentiment.get("score"))
    sent_conf = _f(sentiment.get("confidence"))
    aligned = sent_score if side == "bullish" else -sent_score
    if sent_conf < 0.30 or abs(sent_score) < 0.10:
        sent_ok, sent_detail = True, f"Sentiment neutral ({sent_score:+.2f}, conf {sent_conf:.2f})."
    else:
        sent_ok = aligned > -0.10
        sent_detail = (
            f"Sentiment {sentiment.get('label', 'neutral')} {sent_score:+.2f}; "
            f"{'aligned' if aligned > 0 else 'opposed'} with {direction}."
        )
    checks.append(_check("sentiment", sent_ok, 1.5, sent_detail))

    checks.append(_check(
        "oi_confirmation", oi_ok, 1.5,
        "Open-interest confirmation aligned." if oi_ok else "OI not confirming this side.",
    ))

    ignition = momentum_ignition(bars, vol_z)
    ign_ok = ignition.get("direction") == direction and ignition.get("igniting")
    checks.append(_check(
        "momentum_ignition", ign_ok, 1.0,
        f"3-bar ignition {ignition.get('direction')} (avg body {_f(ignition.get('avg_body')):+.2f}).",
    ))

    range_pos = range_position(bars, 20)
    if side == "bullish":
        range_ok = range_pos >= 0.55
    else:
        range_ok = range_pos <= 0.45
    checks.append(_check(
        "range_location", range_ok, 1.0,
        f"20-bar range position {range_pos:.2f}.",
    ))

    target_ok = max(atr * 0.6, 8) <= target_distance <= atr * 9
    checks.append(_check(
        "target_geometry", target_ok, 1.0,
        f"Nearest target {target_distance:.0f} pts = {target_distance / max(atr, 1e-9):.1f}×ATR.",
    ))

    # --- Confluence cull (lab, 2026-12-14) -------------------------------
    # Evaluated on 730 candidate setups across 22 real sessions with a
    # 1.5 ATR / 1.0 ATR first-touch outcome. Only these three showed a
    # consistent positive expectancy lift when they passed:
    #   htf_trend       +0.21 / +0.16 / +0.24
    #   oi_confirmation +0.10 / +0.16 / +0.11
    #   sweep_reclaim   +0.12 / +0.15 / +0.01
    # The other nine were dead, redundant, near-always-pass, or inverted.
    # They are still computed for display, but they no longer score.
    SCORED_CHECKS = {"htf_trend", "oi_confirmation", "sweep_reclaim"}
    all_checks = checks
    checks = [c for c in all_checks if c["name"] in SCORED_CHECKS]

    total_weight = sum(c["weight"] for c in checks) or 1.0
    earned = sum(c["weight"] for c in checks if c["ok"])
    score = earned / total_weight * 100
    ok_count = sum(1 for c in checks if c["ok"])
    failed = [c["name"] for c in checks if not c["ok"]]
    if score >= 75:
        tier = "A"
    elif score >= 60:
        tier = "B"
    elif score >= 45:
        tier = "C"
    else:
        tier = "D"

    if score >= 80:
        adjustment = 4
    elif score >= 65:
        adjustment = 1
    elif score < 40:
        adjustment = -6
    elif score < 50:
        adjustment = -3
    else:
        adjustment = 0

    return {
        "version": 1,
        "score": round(score, 1),
        "tier": tier,
        "passed": ok_count,
        "total": len(checks),
        "failed": failed,
        "score_adjustment": adjustment,
        "checks": checks,
        "all_checks": all_checks,
        "htf": {
            "ema": htf_align,
            "ema_basis": htf_basis,
            "rsi": round(htf_rsi, 1) if htf_rsi_raw is not None else None,
            "rsi_source": htf_rsi_source,
            "macd_bullish": htf_macd.get("bullish"),
            "score": htf_score,
        },
        "volume_profile": vp,
        "opening_range": orb,
        "volatility": vol,
        "micro": micro,
        "ignition": ignition,
        "range_position": range_pos,
        "sentiment": {
            "score": sent_score,
            "label": sentiment.get("label"),
            "aligned": aligned,
            "confidence": sent_conf,
        },
    }
