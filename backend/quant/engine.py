"""Deterministic Fibonacci-pivot + candlestick + OI state machine.

Golden rule: this module produces every number. The LLM layer can only explain,
veto, or adjust confidence within ±10; it can never invent a price, strike,
quantity, stop or target.

Six encoded setups (spec §2.4):
  1. Bullish pivot breakout          -> BUY CE, target R1/R2
  2. Bearish pivot breakdown         -> BUY PE, target S1/S2
  3. Resistance rejection at R1/R2   -> BUY PE, target P
  4. Resistance breakout continuation-> BUY CE, target next R
  5. Support bounce at S1/S2         -> BUY CE, target P
  6. Support breakdown continuation  -> BUY PE, target next S

Every candidate is scored on seven independent blocks and then passed through
liquidity, microstructure, session, expiry, staleness, event and charge gates.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

from backend.config import (
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_PROXIMITY_POINTS,
    DEFAULT_SL_PCT,
    DEFAULT_TARGET_PCT,
    NIFTY_LOT_SIZE,
)
from backend.market.calendar import IST
from backend.quant import candles as patterns
from backend.quant.context import build_context
from backend.quant.indicators import compute_indicators
from backend.quant.microstructure import (
    charge_gate,
    expiry_gate,
    liquidity_gate,
    micro_momentum,
    order_flow,
    range_position,
    sweep_reclaim,
    time_of_day_gate,
)
from backend.quant.optionchain import leg_for, premium_candidates
from backend.quant.sizing import net_target_price, round_trip_charges, size_position, sl_from_risk_and_atr

SETUP_META = {
    "pivot_breakout": {
        "name": "Bullish Pivot Breakout", "side": "bullish", "option": "CE",
        "tag": "P ↑", "base": 58,
        "logic": "Close above P with VWAP support and Put writing.",
    },
    "pivot_breakdown": {
        "name": "Bearish Pivot Breakdown", "side": "bearish", "option": "PE",
        "tag": "P ↓", "base": 58,
        "logic": "Close below P with VWAP rejection and Call writing.",
    },
    "resistance_rejection": {
        "name": "Resistance Rejection", "side": "bearish", "option": "PE",
        "tag": "R ↶", "base": 55,
        "logic": "Bearish rejection candle at R1/R2 into a Call OI wall.",
    },
    "resistance_breakout": {
        "name": "Resistance Breakout Continuation", "side": "bullish", "option": "CE",
        "tag": "R ↑", "base": 56,
        "logic": "Decisive close above R1/R2 with Call short-covering.",
    },
    "support_bounce": {
        "name": "Support Bounce", "side": "bullish", "option": "CE",
        "tag": "S ↷", "base": 55,
        "logic": "Bullish rejection at S1/S2 into a Put OI wall.",
    },
    "support_breakdown": {
        "name": "Support Breakdown Continuation", "side": "bearish", "option": "PE",
        "tag": "S ↓", "base": 56,
        "logic": "Decisive close below S1/S2 with Put unwinding and Call writing.",
    },
    "bullish_retest": {
        "name": "Breakout Pullback / Retest", "side": "bullish", "option": "CE",
        "tag": "P ↩", "base": 57,
        "logic": "Orderly retest of a broken pivot/resistance with a bullish rejection candle.",
    },
    "bearish_retest": {
        "name": "Breakdown Pullback / Retest", "side": "bearish", "option": "PE",
        "tag": "P ↪", "base": 57,
        "logic": "Orderly retest of a broken pivot/support with a bearish rejection candle.",
    },
}

# Breakout continuation is the most chase-prone family. It stays available,
# but requires a materially higher score than a retest/rejection. A score in
# the 60s is a "watch", not an entry, for these setups.
SETUP_MIN_CONFIDENCE = {
    "pivot_breakout": 80,
    "pivot_breakdown": 80,
    "resistance_breakout": 80,
    "support_breakdown": 80,
    "bullish_retest": 60,
    "bearish_retest": 60,
    "resistance_rejection": 62,
    "support_bounce": 62,
}

DEFAULT_CONSTRAINTS = {
    "budget": 100_000.0,
    "max_loss_per_trade": 3_000.0,
    "daily_max_loss": 8_000.0,
    "target_pct": DEFAULT_TARGET_PCT,
    "sl_pct": DEFAULT_SL_PCT,
    "min_confidence": DEFAULT_MIN_CONFIDENCE,
    "proximity_points": DEFAULT_PROXIMITY_POINTS,
    "max_spread_pct": 1.5,
    "min_premium": 55.0,
    "max_lots": 20,
    "daily_locked": False,
    "allow_opening_range": False,
    "mode": "paper",
    # Multi-timeframe / microstructure confluence. Off by default so existing
    # behaviour is unchanged; research profiles turn it on.
    "context_mode": False,
    "min_confluence": 2,
    "context_adjust": True,
    "sentiment_gate": True,
    "ai_policy": "advisory",
    "decision_minutes": 5,
    "entry_confirmation": "none",
    "decision_mode": "5m",
    "rr_ratio": 0.0,
    "ai_max_calls": 4,
    "ai_budget_seconds": 240,
    # Adaptive protective management (paper broker). Zero/None = disabled.
    "breakeven_trigger_pct": 0.0,
    "breakeven_lock_pct": 0.0,
    "trail_pct": 0.0,
    "max_hold_minutes": 0,
    # Profit ratchet / microstructure exits (validated on real Upstox sessions).
    "profit_lock_trigger_pct": 0.0,
    "profit_lock_giveback_pct": 0.0,
    "momentum_exit": False,
    "momentum_min_profit_pct": 0.0,
    "momentum_score_min": 0.10,
    "momentum_minutes": 1,
    # Behavioural tail guards: stop trading when the day is no longer the model.
    "max_trades_per_day": 15,
    "max_consecutive_losses": 5,
    "max_open_positions": 3,
}


def _r(x: float | None, n: int = 2) -> float | None:
    return round(float(x), n) if x is not None else None


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


from backend.quant.scalping import SCALP_DEFAULTS as _SCALP_DEFAULTS

DEFAULT_CONSTRAINTS.update(_SCALP_DEFAULTS)


def _safe_levels(snap: dict) -> dict[str, float]:
    day = (snap.get("pivots") or {}).get("day") or {}
    fib = day.get("fib") or {}
    return {k: float(fib[k]) for k in ("P", "R1", "R2", "R3", "S1", "S2", "S3") if fib.get(k) is not None}


def _oi_at(chain: dict, strike: float, leg: str) -> dict[str, Any]:
    return leg_for(chain, strike, leg) or {}


def _nearest_strike(levels: dict[str, float], name: str, step: int = 50) -> float:
    return round(levels[name] / step) * step


def _sum_chg(chain: dict, leg: str, predicate) -> int:
    total = 0
    for s in chain.get("strikes") or []:
        if predicate(float(s["strike"])):
            total += int((s.get(leg) or {}).get("chg_oi") or 0)
    return total


def _oi_confirmation(chain: dict, side: str, levels: dict[str, float]) -> dict[str, Any]:
    spot = float(chain.get("spot") or 0)
    p = levels.get("P", spot)
    step = 50
    pe_chg_below = _sum_chg(chain, "pe", lambda k: k <= p + step)
    ce_chg_above = _sum_chg(chain, "ce", lambda k: k >= p - step)
    ce_chg_atm = _sum_chg(chain, "ce", lambda k: abs(k - spot) <= step * 2)
    pe_chg_atm = _sum_chg(chain, "pe", lambda k: abs(k - spot) <= step * 2)
    pcr = (chain.get("pcr") or 0)
    pcr_change = (chain.get("pcr_change") or 0)
    tot = chain.get("totals") or {}
    ce_oi = max(int(tot.get("ce_oi") or 1), 1)
    pe_oi = max(int(tot.get("pe_oi") or 1), 1)

    if side == "bullish":
        points = 0
        notes = []
        if pe_chg_below > 0:
            points += 7
            notes.append(f"Put writers added {pe_chg_below:,} contracts at/below P.")
        if ce_chg_atm < 0:
            points += 6
            notes.append(f"Call writers covered {abs(ce_chg_atm):,} contracts near ATM.")
        if pcr_change > 0:
            points += 4
            notes.append(f"PCR rising {pcr_change:+.2f} to {pcr:.2f}.")
        if pcr >= 1.05:
            points += 3
            notes.append("PCR above 1.05 — put-side dominance.")
        ok = (pe_chg_below > 0 and (ce_chg_atm < 0 or pcr_change > 0)) or points >= 13
        return {"ok": ok, "points": min(points, 20), "notes": notes,
                "pe_chg_below": pe_chg_below, "ce_chg_atm": ce_chg_atm,
                "pcr": pcr, "pcr_change": pcr_change,
                "pe_oi_ratio": round(pe_oi / ce_oi, 3)}
    points = 0
    notes = []
    if ce_chg_above > 0:
        points += 7
        notes.append(f"Call writers added {ce_chg_above:,} contracts at/above P.")
    if pe_chg_atm < 0:
        points += 6
        notes.append(f"Put writers unwound {abs(pe_chg_atm):,} contracts near ATM.")
    if pcr_change < 0:
        points += 4
        notes.append(f"PCR falling {pcr_change:+.2f} to {pcr:.2f}.")
    if pcr <= 0.95:
        points += 3
        notes.append("PCR below 0.95 — call-side dominance.")
    ok = (ce_chg_above > 0 and (pe_chg_atm < 0 or pcr_change < 0)) or points >= 13
    return {"ok": ok, "points": min(points, 20), "notes": notes,
            "ce_chg_above": ce_chg_above, "pe_chg_atm": pe_chg_atm,
            "pcr": pcr, "pcr_change": pcr_change,
            "ce_oi_ratio": round(ce_oi / pe_oi, 3)}


def _wall_at(chain: dict, level_price: float, leg: str) -> dict[str, Any]:
    strike = _nearest_strike({"x": level_price}, "x")
    data = _oi_at(chain, strike, leg)
    walls = chain.get("walls") or {}
    avg = 1
    all_oi = [int((s.get(leg) or {}).get("oi") or 0) for s in chain.get("strikes") or []]
    if all_oi:
        avg = max(sum(all_oi) / len(all_oi), 1)
    return {
        "strike": strike,
        "oi": int(data.get("oi") or 0),
        "chg_oi": int(data.get("chg_oi") or 0),
        "strength": round(int(data.get("oi") or 0) / avg, 2),
        "is_dominant": strike in [w["strike"] for w in (walls.get("ce_oi" if leg == "ce" else "pe_oi") or [])],
    }


def _strong_candle(c: dict, side: str, min_body: float = 0.55) -> bool:
    rng = max(float(c["h"]) - float(c["l"]), 1e-9)
    body = abs(float(c["c"]) - float(c["o"]))
    direction = float(c["c"]) > float(c["o"]) if side == "bullish" else float(c["c"]) < float(c["o"])
    return direction and body / rng >= min_body


def _bars_since_cross(bars: list[dict], level: float, side: str, max_lookback: int = 6) -> int | None:
    for k in range(1, min(max_lookback, len(bars) - 1) + 1):
        prev, cur = bars[-k - 1], bars[-k]
        if side == "bullish" and float(prev["c"]) <= level < float(cur["c"]):
            return k
        if side == "bearish" and float(prev["c"]) >= level > float(cur["c"]):
            return k
    return None


def _score(parts: dict[str, dict[str, Any]]) -> int:
    return max(0, min(100, int(round(sum(p["points"] for p in parts.values())))))


def evaluate_timeframe(
    snap: dict,
    tf: str,
    constraints: dict[str, Any],
    daily_locked: bool = False,
) -> list[dict[str, Any]]:
    data = (snap.get("candles") or {}).get(tf) or []
    if len(data) < 12:
        return []
    bars = data[:-1] if len(data) > 2 else data
    ind = compute_indicators(bars, int(tf.replace("m", "")))
    levels = _safe_levels(snap)
    if not levels or not ind:
        return []
    chain = snap.get("option_chain") or {}
    spot = float((snap.get("spot") or {}).get("price") or 0)
    if spot <= 0:
        return []
    atr = float(ind.get("atr14") or 12.0)
    band = float(constraints.get("proximity_points") or DEFAULT_PROXIMITY_POINTS)
    band = max(band, atr * 0.45)
    last, prev = bars[-1], bars[-2]
    vwap = (ind.get("vwap") or {})
    vwap_val = vwap.get("vwap")
    rsi = ind.get("rsi14")
    macd_v = ind.get("macd") or {}
    ema_align = ind.get("ema_alignment")
    vol_z = float(ind.get("volume_z") or 0)
    flow = order_flow(bars, 20)
    micro = micro_momentum(bars, 3)
    range_pos = range_position(bars, 20)
    htf = ((snap.get("indicators") or {}).get("15m") or {})
    sentiment = snap.get("sentiment") or {}
    pat = patterns.last_pattern(bars, window=2)
    pat_bias = pat["bias"] if pat else None
    pat_strength = pat["strength"] if pat else 0
    div = ind.get("rsi_divergence")
    # ADX on a higher timeframe can be warming up early in the session; fall
    # back to the 5-minute regime context so the filter never silently passes
    # a choppy market just because the 15m window is short.
    adx_data = ind.get("adx") or {}
    adx_val = adx_data.get("adx")
    if adx_val is None and tf != "5m":
        adx_val = (((snap.get("indicators") or {}).get("5m") or {}).get("adx") or {}).get("adx")
    adx_ctx = adx_val
    session = snap.get("session") or {}
    minutes_left = session.get("minutes_to_close")
    five_min_bars = ((snap.get("candles") or {}).get("5m") or bars)

    def cross_count(level: float, seq: list[dict] | None = None, lookback: int | None = None) -> int:
        seq = seq or bars
        if lookback:
            seq = seq[-lookback:]
        count = 0
        for i in range(1, len(seq)):
            a, b = float(seq[i - 1]["c"]), float(seq[i]["c"])
            if (a <= level < b) or (a >= level > b):
                count += 1
        return count

    def efficiency_ratio(seq: list[dict], n: int = 20) -> float:
        if len(seq) <= n:
            return 1.0
        closes = [float(c["c"]) for c in seq]
        net = abs(closes[-1] - closes[-n - 1])
        path = sum(abs(closes[i] - closes[i - 1]) for i in range(len(closes) - n, len(closes)))
        return net / path if path else 0.0

    p_crosses = cross_count(levels["P"])
    p_crosses_recent = cross_count(levels["P"], five_min_bars, 20)
    er20 = efficiency_ratio(five_min_bars, 20)

    def near_level(lv: float) -> bool:
        lo, hi = float(last["l"]), float(last["h"])
        return (min(abs(spot - lv), abs(lo - lv), abs(hi - lv)) <= band) or (lo <= lv <= hi)

    def base_parts(level_pts: int, level_note: str, pattern_pts: int, pattern_note: str,
                   oi: dict[str, Any], side: str, setup_id: str) -> dict[str, dict[str, Any]]:
        parts: dict[str, dict[str, Any]] = {}
        parts["level"] = {"points": level_pts, "max": 20, "note": level_note}
        parts["pattern"] = {"points": min(pattern_pts, 18), "max": 18, "note": pattern_note}
        vwap_pts = 0
        if vwap_val:
            vwap_pts = 8 if (side == "bullish" and float(last["c"]) > vwap_val) or (side == "bearish" and float(last["c"]) < vwap_val) else 0
        ema_pts = 7 if ema_align == ("bullish" if side == "bullish" else "bearish") else 0
        slope = ind.get("ema_slope_pct") or 0
        slope_pts = 4 if (side == "bullish" and slope > 0) or (side == "bearish" and slope < 0) else 0
        htf_align = htf.get("ema_alignment")
        htf_pts = 3 if htf_align == ("bullish" if side == "bullish" else "bearish") else (-2 if htf_align and htf_align not in {"neutral", ("bullish" if side == "bullish" else "bearish")} else 0)
        anchor_mode = (ind.get("vwap") or {}).get("proxy") or "vwap"
        parts["trend"] = {"points": max(0, min(19, vwap_pts + ema_pts + slope_pts + htf_pts)), "max": 19,
                          "note": f"{anchor_mode} {'aligned' if vwap_pts else 'against'}, EMA ribbon {ema_align}, 15m {htf_align or 'n/a'}, slope {slope:+.3f}%."}
        mom_pts = 0
        mom_notes = []
        if rsi is not None:
            if side == "bullish" and 48 <= rsi <= 72:
                mom_pts += 6
                mom_notes.append(f"RSI {rsi:.1f} supports continuation")
            elif side == "bearish" and 28 <= rsi <= 52:
                mom_pts += 6
                mom_notes.append(f"RSI {rsi:.1f} supports downside")
            elif side == "bullish" and rsi > 78:
                mom_pts += 1
                mom_notes.append(f"RSI {rsi:.1f} overbought")
            elif side == "bearish" and rsi < 22:
                mom_pts += 1
                mom_notes.append(f"RSI {rsi:.1f} oversold")
        if macd_v:
            if (side == "bullish" and macd_v.get("bullish")) or (side == "bearish" and not macd_v.get("bullish")):
                mom_pts += 5
            if (side == "bullish" and macd_v.get("rising")) or (side == "bearish" and not macd_v.get("rising")):
                mom_pts += 2
        if (side == "bullish" and div == "bullish") or (side == "bearish" and div == "bearish"):
            mom_pts += 5
            mom_notes.append(f"{div.title()} RSI divergence")
        parts["momentum"] = {"points": min(mom_pts, 13), "max": 13,
                             "note": "; ".join(mom_notes) or "Momentum neutral."}
        parts["oi"] = {"points": oi.get("points", 0), "max": 20,
                       "note": "; ".join(oi.get("notes") or []) or "No decisive OI confirmation."}
        flow_pts = 0
        if vol_z >= 1.0:
            flow_pts += 3
        if vol_z >= 2.0:
            flow_pts += 2
        if (side == "bullish" and flow.get("imbalance", 0) > 0.04) or (side == "bearish" and flow.get("imbalance", 0) < -0.04):
            flow_pts += 3
        micro_aligned = micro.get("direction") == side
        if micro_aligned:
            flow_pts += 2
        if (side == "bullish" and range_pos > 0.65) or (side == "bearish" and range_pos < 0.35):
            flow_pts += 1
        parts["flow"] = {"points": min(flow_pts, 8), "max": 8,
                         "note": f"Volume z {vol_z:+.2f}, flow {flow.get('aggressive_side')} ({flow.get('proxy')}), micro {micro.get('direction')} {micro.get('score'):+.2f}, range pos {range_pos:.2f}."}
        regime = snap.get("regime") or {}
        vix = (snap.get("vix") or {}).get("level")
        vix_pts = 4 if regime.get("regime") in {"normal", "low_vol"} else 1 if regime.get("regime") == "elevated" else 0
        time_gate = time_of_day_gate(snap.get("session") or {})
        sent_score = float((sentiment or {}).get("score") or 0)
        sent_aligned = sent_score if side == "bullish" else -sent_score
        sent_pts = max(0, min(4, round(sent_aligned * 6))) if (sentiment or {}).get("source") else 0
        parts["regime"] = {"points": max(0, min(10, vix_pts + time_gate["score"] + sent_pts)), "max": 10,
                           "note": f"{regime.get('label', 'VIX n/a')}; sentiment {sent_score:+.2f} ({(sentiment or {}).get('label', 'neutral')}); {time_gate['reason']}"}
        return parts

    candidates: list[dict[str, Any]] = []

    def add_candidate(setup_id: str, trigger_name: str, target_names: list[str],
                      level_pts: int, level_note: str, pattern_pts: int, pattern_note: str,
                      side: str, extra: dict[str, Any] | None = None) -> None:
        meta = SETUP_META[setup_id]
        direction = "bullish" if side == "bullish" else "bearish"
        oi = _oi_confirmation(chain, side, levels)
        parts = base_parts(level_pts, level_note, pattern_pts, pattern_note, oi, side, setup_id)
        trigger_level = levels.get(trigger_name)
        if trigger_level is not None and sweep_reclaim(bars, trigger_level, side):
            parts["pattern"]["points"] = min(18, parts["pattern"]["points"] + 3)
            parts["pattern"]["note"] += " Liquidity sweep + reclaim at the level."
        score = _score(parts) + (meta["base"] - 50)
        score = max(0, min(100, score))
        targets = [{"name": n, "price": levels[n]} for n in target_names if n in levels]
        first = targets[0]["price"] if targets else (spot + (1 if side == "bullish" else -1) * atr * 2)
        dist = abs(first - spot)
        blocked: list[str] = []
        warnings: list[str] = []

        # --- Hard gates -------------------------------------------------
        if daily_locked:
            blocked.append("Daily trading lock is active (loss cap, trade cap, loss streak or manual stop).")
        if snap.get("event_risk", {}).get("level") == "RED":
            blocked.append("Event risk RED — no new trades today.")
        stale = (snap.get("meta") or {}).get("feed_health") or {}
        if not stale.get("ok", True) and not (snap.get("meta") or {}).get("simulated"):
            blocked.append(stale.get("reason") or "Stale feed — live buy signals suppressed.")
        carve = time_of_day_gate(snap.get("session") or {})
        if not carve["ok"]:
            if not constraints.get("allow_opening_range") and score < 85:
                blocked.append(carve["reason"])

        # --- Late-entry guard ------------------------------------------
        # Mean-reversion rejection cards start from the level and travel toward
        # P; a 1.8×ATR overshoot is normal confirmation there. Breakouts, by
        # contrast, must not be chased.
        trigger_price = levels.get(trigger_name)
        if trigger_price is not None:
            overshoot = (spot - trigger_price) if side == "bullish" else (trigger_price - spot)
            mean_reversion = setup_id in {"resistance_rejection", "support_bounce"}
            limit = max(atr * 1.8, dist * 0.55) if mean_reversion else atr * 1.8
            soft = max(atr * 1.1, dist * 0.35) if mean_reversion else atr * 1.1
            if overshoot > limit:
                blocked.append(
                    f"Late entry: spot is already {overshoot:.0f} pts beyond {trigger_name} "
                    f"(> {limit:.0f} pts allowed). Wait for a pullback to the level."
                )
                warnings.append("Move extended well beyond the trigger — chasing risk.")
            elif overshoot > soft:
                score -= 8
                warnings.append("Extended entry relative to the trigger: reduce size / wait for pullback.")

        # --- Closing-hour protection (no fresh entries in the last 10 min) ---
        if minutes_left is not None and minutes_left <= 10:
            blocked.append(
                f"Only {minutes_left} min to close: no fresh intraday entry inside the last 10 minutes."
            )
        elif minutes_left is not None and minutes_left <= 20:
            score -= 4
            warnings.append(f"{minutes_left} min to close — reduce target/holding time.")

        # --- Trend-confirmation quality gate ---------------------------
        # A 1-5 point poke through P is noise, not a breakout. Require either a
        # trending ADX with EMA agreement, or a genuinely strong body with a
        # volume expansion while ADX is still warming up.
        aligned_dir = ema_align == ("bullish" if side == "bullish" else "bearish")
        if setup_id in {"pivot_breakout", "pivot_breakdown"}:
            if adx_ctx is None:
                blocked.append(
                    "ADX is not established yet (first ~2 hours). No fresh breakout entries during "
                    "trend warm-up — wait for the retest/pullback window."
                )
            elif adx_ctx < 20 and not (aligned_dir and float(vol_z) >= 1.5):
                blocked.append(
                    f"Trend confirmation missing: ADX {adx_ctx:.1f} < 20 without EMA alignment + "
                    f"volume expansion (VolZ {vol_z:+.2f})."
                )
            elif adx_ctx < 25 and not aligned_dir and float(vol_z) < 1.5:
                blocked.append(
                    f"Weak trend quality: ADX {adx_ctx:.1f} < 25, EMA ribbon not aligned, no volume surge."
                )

        if setup_id in {"bullish_retest", "bearish_retest"}:
            if adx_ctx is not None and adx_ctx < 22:
                blocked.append(
                    f"Retest needs a trend: ADX {adx_ctx:.1f} < 22. Pullback entries in a range are traps."
                )

        if setup_id in {"resistance_breakout", "support_breakdown"}:
            if adx_ctx is not None and adx_ctx < 22:
                blocked.append(f"Level breakout needs ADX ≥ 22; current ADX {adx_ctx:.1f}.")
            if float(vol_z) < 0.5:
                blocked.append(
                    f"Level breakout lacks volume expansion (VolZ {vol_z:+.2f}); probable false break."
                )

        # --- Range / whipsaw protection --------------------------------
        breakout_ids = {"pivot_breakout", "pivot_breakdown", "resistance_breakout", "support_breakdown", "bullish_retest", "bearish_retest"}
        if setup_id in breakout_ids:
            if trigger_name == "P" and p_crosses_recent >= 3 and adx_ctx is not None and adx_ctx < 20 and er20 < 0.15:
                blocked.append(
                    f"P whipsaw / low-efficiency range: {p_crosses_recent} crossings in the last 20 bars, "
                    f"ADX {adx_ctx:.1f}, efficiency {er20:.2f}. Breakout edge is unreliable here."
                )
            if adx_ctx is not None and adx_ctx < 15 and float(vol_z) < 1.2:
                blocked.append(
                    f"Low-ADX compression ({adx_ctx:.1f}) without a volume expansion — breakout likely to fail."
                )
            if adx_ctx is not None and 15 <= adx_ctx < 28 and ema_align == "neutral" and er20 < 0.12:
                score -= 18
                warnings.append(
                    f"Chop penalty: ADX {adx_ctx:.1f}, neutral EMA ribbon, efficiency {er20:.2f}. "
                    f"Breakout needs a cleaner trend or a volume expansion."
                )
            if (setup_id in {"pivot_breakout", "pivot_breakdown"} and adx_ctx is not None
                    and adx_ctx < 20 and p_crosses_recent >= 3 and er20 < 0.30 and float(vol_z) < 0):
                blocked.append(
                    f"Range whipsaw: P crossed {p_crosses_recent}× in 20 bars, ADX {adx_ctx:.1f}, "
                    f"efficiency {er20:.2f}, no volume expansion. Stand aside until the range resolves."
                )
            if ema_align != "neutral" and ema_align != ("bullish" if side == "bullish" else "bearish") and (adx_ctx or 0) >= 22:
                score -= 8
                warnings.append("Counter-trend breakout against a trending EMA ribbon.")

        # --- Precision / HTF context filters (opt-in) ------------------
        if constraints.get("precision_mode"):
            anchor = (ind.get("vwap") or {})
            anchor_px = anchor.get("vwap")
            micro_dir = micro.get("direction")
            if anchor_px:
                if side == "bullish" and float(last["c"]) < float(anchor_px):
                    blocked.append("Precision: price is below the session anchor; bullish entry needs reclaim.")
                if side == "bearish" and float(last["c"]) > float(anchor_px):
                    blocked.append("Precision: price is above the session anchor; bearish entry needs rejection.")
            if micro_dir and micro_dir not in {"neutral", side} and abs(float(micro.get("score") or 0)) > 0.02:
                blocked.append(f"Precision: 3-bar micro momentum is {micro_dir}, against the setup.")
            if constraints.get("require_sweep") and trigger_level is not None:
                if not sweep_reclaim(bars, trigger_level, side) and pat_strength < 3:
                    blocked.append("Precision: no sweep/reclaim and no strength-3 reversal pattern at the level.")
        # --- Target viability ------------------------------------------
        if dist < max(atr * 0.6, 8):
            alternate = targets[1]["price"] if len(targets) > 1 else None
            if alternate and abs(alternate - spot) >= atr * 0.8:
                targets = targets[1:]
                first = targets[0]["price"]
                dist = abs(first - spot)
            else:
                blocked.append(
                    f"Nearest target {targets[0]['name'] if targets else '—'} is only {dist:.0f} pts away "
                    f"(< 0.6×ATR {atr * 0.6:.0f}); reward does not justify friction."
                )
        if dist > atr * 9:
            warnings.append("Target is more than 9×ATR away; intraday path may not complete it.")

        # --- Midday chop -------------------------------------------------
        session_phase_name = (snap.get("session") or {}).get("phase")
        if session_phase_name == "midday_chop" and vol_z < 1.5:
            score -= 8
            warnings.append("Midday chop: no multi-sigma volume expansion; edge is thinner.")

        # --- Multi-timeframe / microstructure confluence ----------------
        ctx = build_context(
            snap, bars, ind,
            side=side, setup_id=setup_id, trigger_level=trigger_level,
            atr=atr, vol_z=vol_z, oi_ok=bool(oi.get("ok")),
            target_distance=dist,
        )
        score = max(0, min(100, score + (int(ctx["score_adjustment"]) if constraints.get("context_adjust", True) else 0)))
        sentiment_ctx = ctx.get("sentiment") or {}
        sent_aligned = _f(sentiment_ctx.get("aligned"))
        sent_conf = _f(sentiment_ctx.get("confidence"))
        htf_ema = (ctx.get("htf") or {}).get("ema")
        htf_ok = htf_ema == direction or (htf_ema == "neutral" and ctx["micro"].get("direction") == direction)
        strong_sentiment_conflict = sent_aligned <= -0.60 and sent_conf >= 0.40
        if constraints.get("sentiment_gate", True) and strong_sentiment_conflict:
            blocked.append(
                f"Sentiment conflict: score {sentiment_ctx.get('score'):+.2f} "
                f"({sentiment_ctx.get('label')}) is strongly opposed to {direction}."
            )
        if constraints.get("context_mode"):
            floor = int(constraints.get("min_confluence") or 2)
            if ctx["tier"] == "D":
                blocked.append(
                    f"Confluence tier D ({ctx['score']:.0f}/100): independent timeframes/model "
                    f"disagree; only {ctx['passed']}/{ctx['total']} checks passed."
                )
            elif ctx["passed"] < floor:
                blocked.append(
                    f"Confluence {ctx['passed']}/{ctx['total']} checks passed (need {floor}): "
                    f"failed {', '.join(ctx['failed'][:4])}."
                )
            if setup_id in {
                "pivot_breakout", "pivot_breakdown", "resistance_breakout",
                "support_breakdown", "bullish_retest", "bearish_retest",
            } and not htf_ok:
                blocked.append(
                    f"HTF filter: 15m EMA is {htf_ema or 'n/a'} and micro momentum is "
                    f"{ctx['micro'].get('direction')}; continuation needs HTF agreement."
                )
            if not strong_sentiment_conflict and sent_aligned <= -0.20 and sent_conf >= 0.40:
                score = max(0, score - 4)
                warnings.append(
                    f"Sentiment is opposed ({sentiment_ctx.get('score'):+.2f}); "
                    f"confidence reduced by 4."
                )
        if ctx["tier"] in {"A", "B"}:
            warnings.append(
                f"Confluence {ctx['tier']} ({ctx['score']:.0f}/100, "
                f"{ctx['passed']}/{ctx['total']} checks)."
            )
        elif ctx["tier"] == "D":
            warnings.append(
                f"Weak confluence D ({ctx['score']:.0f}/100): {', '.join(ctx['failed'][:3])}."
            )

        if pat and pat["bias"] == side:
            score += 3
        setup = {
            "setup_id": setup_id,
            "name": meta["name"],
            "tag": meta["tag"],
            "side": side,
            "option_type": meta["option"],
            "logic": meta["logic"],
            "timeframe": tf,
            "trigger_level": {"name": trigger_name, "price": levels.get(trigger_name)},
            "targets": targets,
            "pattern": pat,
            "bar_time": last.get("time"),
            "spot_at_signal": spot,
            "atr": round(atr, 2),
            "score": score,
            "required_confidence": max(
                float(constraints.get("min_confidence") or DEFAULT_MIN_CONFIDENCE),
                float(SETUP_MIN_CONFIDENCE.get(setup_id, 0)),
                float((constraints.get("setup_min") or {}).get(setup_id, 0)),
            ),
            "parts": parts,
            "oi_confirmation": oi,
            "context": ctx,
            "confluence": {
                "score": ctx["score"],
                "tier": ctx["tier"],
                "passed": ctx["passed"],
                "total": ctx["total"],
                "failed": ctx["failed"],
            },
            "blocked_reasons": blocked,
            "warnings": warnings,
            "extra": extra or {},
        }
        candidates.append(setup)

    # ------------------------------------------------------------------
    # 1. Pivot breakout / breakdown
    # ------------------------------------------------------------------
    cross_up = _bars_since_cross(bars, levels["P"], "bullish")
    cross_dn = _bars_since_cross(bars, levels["P"], "bearish")
    if cross_up is not None and cross_up <= 2:
        c = bars[-cross_up] if len(bars) >= cross_up else last
        level_pts = 20
        if _strong_candle(c, "bullish"):
            level_pts += 2
        if near_level(levels["P"]):
            level_pts += 1
        ppts = 14 if pat_bias == "bullish" else (8 if _strong_candle(c, "bullish") else 0)
        add_candidate(
            "pivot_breakout", "P", ["R1", "R2"], min(level_pts, 20),
            f"Closed {float(c['c']):.0f} above P {levels['P']:.0f} with a bullish body.",
            ppts, pat["name"] if pat_bias == "bullish" else "Strong bullish close (no formal pattern)",
            "bullish",
            {"bars_since_cross": cross_up},
        )
    if cross_dn is not None and cross_dn <= 2:
        c = bars[-cross_dn] if len(bars) >= cross_dn else last
        level_pts = 20
        if _strong_candle(c, "bearish"):
            level_pts += 2
        ppts = 14 if pat_bias == "bearish" else (8 if _strong_candle(c, "bearish") else 0)
        add_candidate(
            "pivot_breakdown", "P", ["S1", "S2"], min(level_pts, 20),
            f"Closed {float(c['c']):.0f} below P {levels['P']:.0f} with a bearish body.",
            ppts, pat["name"] if pat_bias == "bearish" else "Strong bearish close (no formal pattern)",
            "bearish",
            {"bars_since_cross": cross_dn},
        )

    # ------------------------------------------------------------------
    # 2. R1 / R2 rejection and breakout continuation
    # ------------------------------------------------------------------
    for r_name in ("R1", "R2"):
        r = levels[r_name]
        dist_to_r = abs(spot - r)
        near = near_level(r)
        if near:
            wall = _wall_at(chain, r, "ce")
            rejection = pat_bias == "bearish" and pat_strength >= 2 and float(last["c"]) < r
            stall = float(last["c"]) < r and float(last["h"]) >= r - 2
            if rejection or (stall and wall["chg_oi"] > 0):
                ppts = 16 if rejection and pat_strength >= 3 else 12 if rejection else 6
                wall_bonus = 4 if wall["is_dominant"] and wall["chg_oi"] > 0 else (2 if wall["chg_oi"] > 0 else 0)
                target = "P" if r_name == "R2" else "P"
                add_candidate(
                    "resistance_rejection", r_name, [target, "S1"], 15 + wall_bonus,
                    f"Price rejected at {r_name} {r:.0f}; Call wall {wall['strike']:.0f} holds {wall['oi']:,} OI "
                    f"({wall['strength']}× average, ΔOI {wall['chg_oi']:+,}).",
                    ppts, pat["name"] if pat_bias == "bearish" else "Stall at resistance",
                    "bearish", {"wall": wall},
                )
            # Breakout continuation: decisive close above and call unwinding.
            breakout = float(last["c"]) > r and _strong_candle(last, "bullish") and not (pat_bias == "bearish")
            if breakout:
                wall = _wall_at(chain, r, "ce")
                short_cover = wall["chg_oi"] < 0
                next_target = "R2" if r_name == "R1" else "R3"
                target_names = [next_target, "R3"] if r_name == "R1" else ["R3"]
                add_candidate(
                    "resistance_breakout", r_name, target_names,
                    17 if short_cover else 13,
                    f"Decisive close above {r_name} {r:.0f}; {'Call short-covering ' + f'{wall['chg_oi']:+,}' if short_cover else 'breakout without call unwinding'}.",
                    15 if pat_strength >= 2 else 9,
                    pat["name"] if pat_bias == "bullish" else "Marubozu / strong-body breakout",
                    "bullish", {"wall": wall, "short_covering": short_cover},
                )

    # ------------------------------------------------------------------
    # 3. S1 / S2 bounce and breakdown
    # ------------------------------------------------------------------
    for s_name in ("S1", "S2"):
        s = levels[s_name]
        dist_to_s = abs(spot - s)
        near = near_level(s)
        if near:
            wall = _wall_at(chain, s, "pe")
            bounce = pat_bias == "bullish" and pat_strength >= 2 and float(last["c"]) > s
            hold = float(last["c"]) > s and float(last["l"]) <= s + 2
            if bounce or (hold and wall["chg_oi"] > 0):
                ppts = 16 if bounce and pat_strength >= 3 else 12 if bounce else 6
                wall_bonus = 4 if wall["is_dominant"] and wall["chg_oi"] > 0 else (2 if wall["chg_oi"] > 0 else 0)
                add_candidate(
                    "support_bounce", s_name, ["P", "S1"], 15 + wall_bonus,
                    f"Price defended {s_name} {s:.0f}; Put wall {wall['strike']:.0f} holds {wall['oi']:,} OI "
                    f"({wall['strength']}× average, ΔOI {wall['chg_oi']:+,}).",
                    ppts, pat["name"] if pat_bias == "bullish" else "Hold at support",
                    "bullish", {"wall": wall},
                )
            breakdown = float(last["c"]) < s and _strong_candle(last, "bearish") and not (pat_bias == "bullish")
            if breakdown:
                wall = _wall_at(chain, s, "pe")
                unwinding = wall["chg_oi"] < 0
                next_target = "S2" if s_name == "S1" else "S3"
                add_candidate(
                    "support_breakdown", s_name, [next_target, "S3"],
                    17 if unwinding else 13,
                    f"Decisive close below {s_name} {s:.0f}; {'Put unwinding ' + f'{wall['chg_oi']:+,}' if unwinding else 'breakdown without put unwinding'}.",
                    15 if pat_strength >= 2 else 9,
                    pat["name"] if pat_bias == "bearish" else "Marubozu / strong-body breakdown",
                    "bearish", {"wall": wall, "put_unwinding": unwinding},
                )

    # ------------------------------------------------------------------
    # 4. Post-rejection follow-through (recent R/S rejection, not touching now)
    # ------------------------------------------------------------------
    def recent_rejection(level: float, side: str, lookback: int = 7) -> dict | None:
        for idx in range(len(bars) - 1, max(len(bars) - lookback, 0) - 1, -1):
            b = bars[idx]
            for p in patterns.detect_at(bars, idx):
                if p["bias"] != side or p["strength"] < 2:
                    continue
                touched = float(b["h"]) >= level - 3 if side == "bearish" else float(b["l"]) <= level + 3
                if touched:
                    return {**p, "bars_ago": len(bars) - 1 - idx}
        return None

    for r_name in ("R1", "R2"):
        r = levels[r_name]
        if float(last["c"]) < r - atr * 0.25 and float(last["c"]) > levels["P"] - atr * 0.5:
            rej = recent_rejection(r, "bearish")
            if rej and rej["bars_ago"] >= 1:
                add_candidate(
                    "resistance_rejection", r_name, ["P", "S1"], 13,
                    f"Rejection at {r_name} {r:.0f} confirmed {rej['bars_ago']} bars ago; price now {spot:.0f} "
                    f"below the level (follow-through entry).",
                    11, rej["name"], "bearish", {"follow_through": True, "rejection": rej},
                )

    for s_name in ("S1", "S2"):
        lv = levels[s_name]
        if float(last["c"]) > lv + atr * 0.25 and float(last["c"]) < levels["P"] + atr * 0.5:
            rej = recent_rejection(lv, "bullish")
            if rej and rej["bars_ago"] >= 1:
                add_candidate(
                    "support_bounce", s_name, ["P", "S1"], 13,
                    f"Support hold at {s_name} {lv:.0f} confirmed {rej['bars_ago']} bars ago; price now {spot:.0f} "
                    f"above the level (follow-through entry).",
                    11, rej["name"], "bullish", {"follow_through": True, "rejection": rej},
                )

    # ------------------------------------------------------------------
    # 5. Breakout pullback / retest entries (the audit's main refinement)
    #    After P/R1 is broken, entering on the first orderly retest is better
    #    than chasing the breakout candle.
    # ------------------------------------------------------------------
    for name, side, target_names in (
        ("P", "bullish", ["R1", "R2"]),
        ("R1", "bullish", ["R2", "R3"]),
        ("P", "bearish", ["S1", "S2"]),
        ("S1", "bearish", ["S2", "S3"]),
    ):
        lv = levels[name]
        aligned = ema_align == ("bullish" if side == "bullish" else "bearish")
        near = near_level(lv)
        beyond = (spot > lv) if side == "bullish" else (spot < lv)
        matching_pat = pat_bias == side and pat_strength >= 2
        crosses = cross_count(lv)
        if near and beyond and aligned and matching_pat and crosses <= 2:
            # Don't duplicate a level already covered by a stronger breakout card.
            key = f"pullback:{side}:{name}"
            if not any(f"pullback:{side}:{name}" == c.get("extra", {}).get("key") for c in candidates):
                add_candidate(
                    "bullish_retest" if side == "bullish" else "bearish_retest",
                    name, target_names, 16,
                    f"Orderly retest of {name} {lv:.0f} after the break; price holding on the correct side.",
                    13, pat["name"], side,
                    {"key": key, "entry_style": "pullback_retest", "crosses": crosses},
                )

    # Deduplicate by setup, keep the strongest.
    best: dict[str, dict[str, Any]] = {}
    for cand in candidates:
        key = f"{cand['setup_id']}:{cand['trigger_level']['name']}"
        if key not in best or cand["score"] > best[key]["score"]:
            best[key] = cand
    return sorted(best.values(), key=lambda c: c["score"], reverse=True)


def _entry_window(session: dict[str, Any]) -> dict[str, str]:
    # Use the session clock, not the wall clock: in simulator/replay mode the
    # displayed session can be rewound to a specific IST time.
    now = datetime.now(IST)
    try:
        hh, mm = [int(x) for x in str(session.get("ist_time") or "").split(":")[:2]]
        start = now.replace(hour=hh, minute=(mm // 5) * 5, second=0, microsecond=0)
    except Exception:
        start = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
    end = start + timedelta(minutes=15)
    return {
        "start": start.strftime("%H:%M"),
        "end": end.strftime("%H:%M"),
        "label": f"{start.strftime('%H:%M')} – {end.strftime('%H:%M')} IST",
    }


def _choose_contract(
    snap: dict,
    setup: dict[str, Any],
    constraints: dict[str, Any],
    daily_locked: bool,
) -> dict[str, Any] | None:
    chain = snap.get("option_chain") or {}
    if not chain.get("available"):
        return None
    spot = float((snap.get("spot") or {}).get("price") or 0)
    levels = _safe_levels(snap)
    atm = float(chain.get("atm") or round(spot / 50) * 50)
    option_type = setup["option_type"]
    cands = premium_candidates(chain, spot, option_type, atm, 3,
                                   as_of=(snap.get("meta") or {}).get("trading_date"))
    atr = float(setup.get("atr") or 15)
    session = snap.get("session") or {}
    sent = snap.get("sentiment") or {}
    sent_score = float(sent.get("score") or 0)
    sent_aligned = sent_score if setup.get("side") == "bullish" else -sent_score
    sent_mult = 0.5 if sent_aligned <= -0.45 else 1.0
    regime_mult = (
        float((snap.get("event_risk") or {}).get("size_multiplier", 1.0))
        * float((snap.get("regime") or {}).get("size_multiplier", 1.0))
        * sent_mult
    )
    budget = float(constraints.get("budget") or DEFAULT_CONSTRAINTS["budget"]) * max(regime_mult, 0.25)
    max_loss = float(constraints.get("max_loss_per_trade") or DEFAULT_CONSTRAINTS["max_loss_per_trade"]) * max(regime_mult, 0.25)

    evaluated = []
    for c in cands:
        entry = float(c.get("ask") or c.get("premium") or 0)
        if entry <= 0:
            continue
        if c.get("premium", 0) < float(constraints.get("min_premium") or 55):
            evaluated.append({**c, "reject": "premium below minimum filter"})
            continue
        if entry * NIFTY_LOT_SIZE > budget:
            evaluated.append({**c, "reject": "1 lot exceeds per-trade budget"})
            continue
        sl_info = sl_from_risk_and_atr(entry, float(constraints.get("sl_pct") or DEFAULT_SL_PCT), atr, abs(float(c.get("delta") or 0.5)))
        sizing = size_position(
            budget, max_loss, entry, sl_info["sl_premium"],
            float(constraints.get("target_pct") or DEFAULT_TARGET_PCT),
            NIFTY_LOT_SIZE,
            target_rr=float(constraints.get("rr_ratio") or 0) or None,
        )
        if not sizing.get("ok"):
            evaluated.append({**c, "reject": sizing.get("reason")})
            continue
        if sizing["lots"] > int(constraints.get("max_lots") or 20):
            sizing = size_position(
                budget, max_loss, entry, sl_info["sl_premium"],
                float(constraints.get("target_pct") or DEFAULT_TARGET_PCT), NIFTY_LOT_SIZE,
                target_rr=float(constraints.get("rr_ratio") or 0) or None,
            )
        friction = charge_gate(entry, sizing["quantity"])
        # Goal: ATM-ish delta with affordable risk. Prefer 0.45-0.60 delta.
        delta_gap = abs(abs(float(c.get("delta") or 0.5)) - 0.5)
        score = 100 - delta_gap * 140
        if friction.get("severity") == "fail":
            evaluated.append({**c, "reject": friction["reason"]})
            continue
        if not friction.get("ok"):
            score -= 20
        if float(c.get("spread_pct") or 0) > float(constraints.get("max_spread_pct") or 1.5):
            evaluated.append({**c, "reject": f"spread {c.get('spread_pct')}% above gate"})
            continue
        # Feasible target: second-order option move to the first pivot target.
        # delta × spot distance + 0.5 × gamma × distance² − theta for the
        # expected holding window. This is more honest than a blanket haircut.
        t1 = setup["targets"][0]["price"] if setup.get("targets") else spot
        spot_dist = abs(t1 - spot)
        delta = abs(float(c.get("delta") or 0.5))
        gamma = abs(float(c.get("gamma") or 0.0))
        theta = abs(float(c.get("theta") or 0.0))
        holding_min = 45.0
        theta_cost = theta * holding_min / 375.0
        fair_move = delta * spot_dist + 0.5 * gamma * (spot_dist ** 2) - theta_cost
        fair_move = max(fair_move, delta * spot_dist * 0.75)
        desired_exit = sizing["target"]["exit_premium"]
        realistic_exit = min(desired_exit, entry + fair_move)
        gross_net = realistic_exit - entry
        charges = round_trip_charges(entry, realistic_exit, sizing["quantity"])["total"]
        net = gross_net * sizing["quantity"] - charges
        net_pct = net / (entry * sizing["quantity"]) * 100 if entry else 0
        if realistic_exit <= entry + 1.0:
            evaluated.append({**c, "reject": "pivot target too close to cover premium move"})
            continue
        rr = net / max(sizing["sl_loss_net"], 1)
        if net_pct < 7.5:
            evaluated.append({**c, "reject": f"realistic net only {net_pct:.1f}% after charges"})
            continue
        if rr < 1.0:
            evaluated.append({**c, "reject": f"net reward/risk {rr:.2f} is below breakeven geometry"})
            continue
        expiry_check = expiry_gate(session, entry, float(c["strike"]), spot, option_type)
        if not expiry_check["ok"]:
            evaluated.append({**c, "reject": expiry_check["reason"]})
            continue
        score += min(net_pct, 25) * 0.6
        evaluated.append({
            **c, "entry": round(entry, 2), "sl_info": sl_info, "sizing": sizing,
            "friction": friction, "fair_exit": round(realistic_exit, 2),
            "fair_net_pct": round(net_pct, 2), "fair_net": round(net, 2),
            "fair_rr": round(rr, 2),
            "expiry_check": expiry_check, "score": round(score, 2),
            "reject": None,
        })

    valid = [e for e in evaluated if not e.get("reject")]
    if not valid:
        reasons = [e.get("reject") for e in evaluated if e.get("reject")]
        return {"error": "No strike passes budget/risk/liquidity/charge gates.",
                "detail": reasons[:4], "evaluated": evaluated[:5]}
    valid.sort(key=lambda e: e["score"], reverse=True)
    best = valid[0]
    entry = best["entry"]
    sizing = best["sizing"]
    target_exit = best["fair_exit"]
    charges = round_trip_charges(entry, target_exit, sizing["quantity"])
    gross = (target_exit - entry) * sizing["quantity"]
    net = gross - charges["total"]
    deployed = entry * sizing["quantity"]
    return {
        "symbol": "NIFTY",
        "expiry": chain.get("expiry") or (snap.get("expiry") or {}).get("date"),
        "strike": best["strike"],
        "option_type": option_type,
        "contract_label": f"NIFTY {chain.get('expiry') or ''} {int(best['strike'])} {option_type}".strip(),
        "moneyness": best.get("moneyness"),
        "premium": entry,
        "premium_range": [round(max(entry * 0.985, 0.05), 2), round(entry * 1.015, 2)],
        "bid": best.get("bid"), "ask": best.get("ask"),
        "spread_pct": best.get("spread_pct"),
        "iv": best.get("iv"), "delta": best.get("delta"), "gamma": best.get("gamma"), "theta": best.get("theta"),
        "days_to_expiry": best.get("days_to_expiry"),
        "oi": best.get("oi"), "chg_oi": best.get("chg_oi"),
        "sizing": sizing,
        "lots": sizing["lots"], "quantity": sizing["quantity"],
        "deployed_capital": round(deployed, 2),
        "max_loss": round(sizing["sl_loss_net"], 2),
        "stop_loss": {
            "premium": sizing["sl_premium"],
            "points": round(entry - sizing["sl_premium"], 2),
            "pct": sizing["sl_loss_pct"],
            "source": best["sl_info"]["source"],
            "note": (
                "ATR-adjusted stop (wider than the percentage stop) to survive Nifty noise."
                if best["sl_info"]["source"] == "atr_wider" else
                f"Percentage stop ({constraints.get('sl_pct')}% of premium)."
            ),
        },
        "fair_rr": best.get("fair_rr"),
        "target": {
            "premium": round(target_exit, 2),
            "points": round(target_exit - entry, 2),
            "gross_pct": round((target_exit - entry) / entry * 100, 2),
            "net_pct": round(net / deployed * 100, 2) if deployed else 0,
            "gross_profit": round(gross, 2),
            "net_profit": round(net, 2),
            "charges": charges,
            "requested_net_pct": constraints.get("target_pct"),
            "target_rr": float(constraints.get("rr_ratio") or 0) or None,
            "note": (
                "Capped at the pivot-target-implied premium move; net is after all charges."
                if target_exit < sizing["target"]["exit_premium"] else
                "Target set to the requested net reward/risk after charges."
                if float(constraints.get("rr_ratio") or 0) > 0 else
                "Net-of-charges target at the requested return."
            ),
            "runner": (
                {"level": setup["targets"][1]["name"], "spot": setup["targets"][1]["price"],
                 "note": "Trail only after booking 60% at target."}
                if len(setup.get("targets") or []) > 1 else None
            ),
        },
        "friction": best["friction"],
        "expiry_check": best["expiry_check"],
        "evaluated_strikes": [
            {k: e.get(k) for k in ("strike", "premium", "delta", "moneyness", "spread_pct", "reject")}
            for e in evaluated
        ],
    }


def market_readiness(snap: dict) -> dict[str, Any]:
    """Twelve-check readiness for the current market bias.

    WAIT decisions previously returned confidence 0 when no setup existed. This
    computes the independent confluence checks even when there is no candidate,
    so the UI and the day log show what the engine is actually seeing.
    """
    bars = list((snap.get("candles") or {}).get("5m") or [])
    if len(bars) > 2:
        bars = bars[:-1]
    levels = _safe_levels(snap)
    spot = float((snap.get("spot") or {}).get("price") or 0)
    chain = snap.get("option_chain") or {}
    htf = ((snap.get("indicators") or {}).get("15m") or {})
    htf_ema = htf.get("ema_alignment")
    sent = snap.get("sentiment") or {}
    sent_score = float(sent.get("score") or 0)
    micro = micro_momentum(bars, 3) if len(bars) >= 4 else {"direction": "neutral", "score": 0.0}
    if htf_ema in {"bullish", "bearish"}:
        bias, bias_source = htf_ema, "15m EMA"
    elif micro.get("direction") in {"bullish", "bearish"}:
        bias, bias_source = micro["direction"], "3-bar micro momentum"
    elif sent_score > 0.10:
        bias, bias_source = "bullish", "sentiment"
    elif sent_score < -0.10:
        bias, bias_source = "bearish", "sentiment"
    else:
        bias, bias_source = "bullish", "neutral fallback"
    if not bars:
        return {
            "score": 0, "tier": "D", "passed": 0, "total": 3,
            "failed": [], "checks": [], "bias": bias, "bias_label": bias_source,
            "market_scan": True,
            "note": "Waiting for the first completed 5-minute candle.",
        }
    ind = compute_indicators(bars, 5) or {}
    atr = float(ind.get("atr14") or 12.0)
    vol_z = float(ind.get("volume_z") or 0.0)

    def one(side: str) -> dict[str, Any]:
        try:
            oi = _oi_confirmation(chain, side, levels)
            oi_ok = bool(oi.get("ok"))
        except Exception:
            oi_ok = False
        distances = [
            (float(px) - spot) if side == "bullish" else (spot - float(px))
            for px in levels.values()
            if (side == "bullish" and float(px) > spot) or (side == "bearish" and float(px) < spot)
        ]
        dist = min(distances) if distances else atr * 2.0
        ctx = build_context(
            snap, bars, ind, side=side, setup_id="market_scan", trigger_level=None,
            atr=max(atr, 1.0), vol_z=vol_z, oi_ok=oi_ok,
            target_distance=max(dist, atr * 0.6),
        )
        ctx["bias"] = side
        ctx["bias_label"] = bias_source
        ctx["target_distance"] = round(dist, 2)
        ctx["market_scan"] = True
        return ctx

    bull = one("bullish")
    bear = one("bearish")
    chosen = bull if float(bull.get("score") or 0) >= float(bear.get("score") or 0) else bear
    chosen_side = "bullish" if chosen is bull else "bearish"
    chosen["bias"] = chosen_side
    chosen["bias_label"] = bias_source if chosen_side == bias else "higher readiness side"
    chosen["base_bias"] = bias
    chosen["bull_score"] = bull.get("score")
    chosen["bear_score"] = bear.get("score")
    return chosen


def _nearest_above(levels: dict[str, float], spot: float) -> tuple[str, float] | None:
    vals = [(n, float(p)) for n, p in levels.items() if float(p) > spot]
    return min(vals, key=lambda x: x[1]) if vals else None


def _nearest_below(levels: dict[str, float], spot: float) -> tuple[str, float] | None:
    vals = [(n, float(p)) for n, p in levels.items() if float(p) < spot]
    return max(vals, key=lambda x: x[1]) if vals else None


def _next_target(levels: dict[str, float], trigger: float, side: str) -> tuple[str, float] | None:
    if side == "bullish":
        vals = [(n, float(p)) for n, p in levels.items() if float(p) > trigger]
        return min(vals, key=lambda x: x[1]) if vals else None
    vals = [(n, float(p)) for n, p in levels.items() if float(p) < trigger]
    return max(vals, key=lambda x: x[1]) if vals else None


def _hypothesis_preopen(snap: dict) -> dict[str, Any]:
    return {
        "state": "preopen",
        "direction": None,
        "headline": "Pre-open: wait for 09:15 and the first completed 5-minute candle.",
        "needs": [
            "Regular session opens at 09:15.",
            "Wait for the first 5-minute candle to complete around 09:20.",
            "Then require a pivot break/retest or a rejection/bounce pattern.",
        ],
        "success_path": [
            "Pre-open prices are indicative; they are not an entry trigger.",
            "The normal setup engine starts after the open.",
        ],
        "invalidation": "No live entries during pre-open; stale or indicative prices suppress calls.",
    }


def _wait_hypothesis(
    snap: dict,
    constraints: dict[str, Any],
    ctx: dict[str, Any] | None,
    best_candidate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    levels = _safe_levels(snap)
    spot = float((snap.get("spot") or {}).get("price") or 0)
    bias = str((ctx or {}).get("bias") or (best_candidate or {}).get("side") or "bearish")
    side = str((best_candidate or {}).get("side") or bias)
    if best_candidate:
        trig = best_candidate.get("trigger_level") or {}
        name = str(trig.get("name") or "")
        trigger = float(trig.get("price") or 0)
        state = "blocked"
    else:
        level = _nearest_below(levels, spot) if side == "bearish" else _nearest_above(levels, spot)
        if level is None:
            side = "bullish" if side == "bearish" else "bearish"
            level = _nearest_above(levels, spot) if side == "bullish" else _nearest_below(levels, spot)
        name, trigger = level if level else ("—", 0.0)
        state = "waiting"
    direction_word = "below" if side == "bearish" else "above"
    option = "PE" if side == "bearish" else "CE"
    target = _next_target(levels, trigger, side) if trigger else None
    distance = abs(spot - trigger) if trigger else 0.0
    distance_pct = round(distance / spot * 100, 2) if spot else 0.0
    floor = int(constraints.get("min_confluence") or 2)
    min_premium = float(constraints.get("min_premium") or 55)
    max_spread = float(constraints.get("max_spread_pct") or 1.5)
    htf = (ctx or {}).get("htf") or {}
    htf_basis = htf.get("ema_basis") or "ema"
    needs = [
        f"Price: a completed 5m close {direction_word} {name} {trigger:,.2f} "
        f"({distance:,.0f} pts / {distance_pct:.2f}% from spot).",
        "Volume: expansion on the trigger candle (volume z ≥ 1.5; midday chop needs a multi-sigma move).",
        f"OI: {'Call' if side == 'bearish' else 'Put'} writers active and PCR "
        f"{'falling' if side == 'bearish' else 'rising'} at the level.",
        f"Confluence: at least {floor}/3 checks"
        + (f"; currently {(ctx or {}).get('passed')}/{(ctx or {}).get('total')}."
           if (ctx or {}).get("total") else "."),
        f"HTF: 15m trend should be {side}; now {htf.get('ema') or 'n/a'} ({htf_basis}).",
        f"Contract: premium ≥ ₹{min_premium:.0f}, spread ≤ {max_spread:.1f}%, charges and entry zone pass.",
        "Risk: no daily lock, position capacity available, and not in the last 10 minutes.",
        "Entry: wait for the close/retest; do not chase the first tick.",
    ]
    if best_candidate and best_candidate.get("blocked_reasons"):
        needs = [f"Remove the blocker: {r}" for r in (best_candidate.get("blocked_reasons") or [])[:4]] + needs
    success = [
        f"Trigger: 5m close {direction_word} {name} {trigger:,.2f}.",
        f"Confirmation: retest holds {name}, volume expands and OI confirms {side}.",
        f"Entry: ATM/near {option}; stop beyond {name}; "
        + (f"first target {target[0]} {target[1]:,.2f}." if target else "first pivot target."),
    ]
    alternate = None
    if not best_candidate:
        other = "bullish" if side == "bearish" else "bearish"
        other_level = _nearest_above(levels, spot) if other == "bullish" else _nearest_below(levels, spot)
        if other_level:
            other_name, other_price = other_level
            other_target = _next_target(levels, other_price, other)
            alternate = {
                "direction": other,
                "trigger": {
                    "name": other_name, "price": round(other_price, 2),
                    "condition": f"5m close {'above' if other == 'bullish' else 'below'} {other_name}",
                    "distance_points": round(abs(spot - other_price), 2),
                    "distance_pct": round(abs(spot - other_price) / spot * 100, 2) if spot else 0.0,
                },
                "target": {"name": other_target[0], "price": round(other_target[1], 2)} if other_target else None,
            }
    if best_candidate:
        headline = (
            f"The best setup ({best_candidate.get('name')}) is blocked. "
            f"It needs a clean close {direction_word} {name} {trigger:,.2f} and removal of the failed checks."
        )
    else:
        headline = (
            f"No setup armed. Price is mid-range; the nearest {side} trigger is "
            f"{name} {trigger:,.2f}, {distance:,.0f} pts ({distance_pct:.2f}%) away. "
            f"Readiness is context, not a trigger."
        )
    return {
        "state": state,
        "direction": side,
        "headline": headline,
        "trigger": {"name": name, "price": round(trigger, 2), "distance_points": round(distance, 2),
                    "distance_pct": distance_pct, "condition": f"5m close {direction_word} {name}"},
        "target": {"name": target[0], "price": round(target[1], 2)} if target else None,
        "spot": round(spot, 2),
        "needs": needs,
        "success_path": success,
        "alternate": alternate,
        "invalidation": (
            f"Failed trigger: 5m close back {'above' if side == 'bearish' else 'below'} {name}, "
            f"OI/PCR flips, or no volume expansion. No trade if the level is not reclaimed."
        ),
    }


def _buy_hypothesis(snap: dict, best: dict[str, Any], contract: dict[str, Any], confidence: int) -> dict[str, Any]:
    levels = _safe_levels(snap)
    spot = float((snap.get("spot") or {}).get("price") or 0)
    side = str(best.get("side") or "bullish")
    trig = best.get("trigger_level") or {}
    name = str(trig.get("name") or "trigger")
    trigger = float(trig.get("price") or spot)
    direction_word = "above" if side == "bullish" else "below"
    target = _next_target(levels, trigger, side)
    option = "CE" if side == "bullish" else "PE"
    htf = (best.get("context") or {}).get("htf") or {}
    needs = [
        f"Hold {direction_word} {name} {trigger:,.2f}; a 5m close back inside invalidates the setup.",
        f"Volume/OI should stay aligned with the {side} side.",
        f"Entry must remain inside the card zone (₹{((best.get('entry_zone') or {}).get('low') or 0):,.2f} – ₹{((best.get('entry_zone') or {}).get('high') or 0):,.2f}).",
        f"HTF: 15m trend {htf.get('ema') or 'n/a'} ({htf.get('ema_basis') or 'ema'}).",
    ]
    success = [
        f"Entry: ₹{float(contract.get('premium') or 0):,.2f} ({option}); stop ₹{float((contract.get('stop_loss') or {}).get('premium') or 0):,.2f}.",
        f"Target: ₹{float((contract.get('target') or {}).get('premium') or 0):,.2f} net after charges.",
        "The trade succeeds if price continues away from the trigger and the hard stop is respected.",
    ]
    return {
        "state": "actionable",
        "direction": side,
        "headline": (
            f"Actionable {side} setup: {best.get('name')} at {name} {trigger:,.2f}; "
            f"{best.get('score')}/100, confluence {(best.get('confluence') or {}).get('tier') or '—'} "
            f"{(best.get('confluence') or {}).get('passed')}/{(best.get('confluence') or {}).get('total')}."
        ),
        "trigger": {"name": name, "price": round(trigger, 2),
                    "distance_points": round(abs(spot - trigger), 2),
                    "distance_pct": round(abs(spot - trigger) / spot * 100, 2) if spot else 0.0,
                    "condition": f"5m close {direction_word} {name}"},
        "target": {"name": target[0], "price": round(target[1], 2)} if target else None,
        "spot": round(spot, 2),
        "needs": needs,
        "success_path": success,
        "invalidation": _invalidation(snap, best),
    }


def generate_signal(
    snap: dict,
    constraints: dict[str, Any] | None = None,
    daily_locked: bool = False,
    daily_lock_reason: str | None = None,
) -> dict[str, Any]:
    constraints = {**DEFAULT_CONSTRAINTS, **(constraints or {})}
    if str(constraints.get("strategy_mode") or "scalp") == "scalp":
        from backend.quant.scalping import generate_scalp_signal
        return generate_scalp_signal(snap, constraints, daily_locked, daily_lock_reason)
    session_now = snap.get("session") or {}
    simulated = bool((snap.get("meta") or {}).get("simulated"))
    if session_now.get("is_trading_day") and not session_now.get("market_open") and not simulated:
        phase = str(session_now.get("phase") or "")
        if phase.startswith("pre_open"):
            reason = "Pre-open: wait for the 09:15 regular session; the opening range is not a live entry window."
        else:
            reason = "Regular market is closed; no new live entries."
        return {
            "action": "NO_TRADE",
            "direction": None,
            "setup": None,
            "contract": None,
            "confidence": 0,
            "confidence_kind": "preopen",
            "candidates": [],
            "confluence": None,
            "no_trade_reasons": [reason],
            "warnings": [
                "The pre-open indicative price is shown for context only.",
                "Re-scan after 09:15; the opening range needs a completed 5-minute candle.",
            ],
            "constraints": constraints,
            "generated_at": datetime.now(IST).isoformat(),
            "event_risk": snap.get("event_risk") or {},
            "entry_window": _entry_window(session_now),
            "hypothesis": _hypothesis_preopen(snap),
        }

    candidates: list[dict[str, Any]] = []
    for tf in ("5m", "15m"):
        candidates.extend(evaluate_timeframe(snap, tf, constraints, daily_locked))
    candidates.sort(key=lambda c: c["score"], reverse=True)

    def passes_floor(c: dict[str, Any]) -> bool:
        return not c["blocked_reasons"] and c["score"] >= float(c.get("required_confidence") or constraints.get("min_confidence") or 62)

    allowed = [c for c in candidates if passes_floor(c)]
    best = allowed[0] if allowed else None

    # Opening-range override needs an exceptional score.
    if best and (snap.get("session") or {}).get("phase") == "opening_range" and best["score"] < 85:
        best["blocked_reasons"].append("Opening-range gate: score below 85/100.")
        allowed = [c for c in candidates if passes_floor(c)]
        best = allowed[0] if allowed else None

    event_risk = snap.get("event_risk") or {}
    no_trade_reasons: list[str] = []
    warnings: list[str] = []
    if not best:
        if not candidates:
            no_trade_reasons.append(
                "No setup armed: price is not breaking P/R1/R2/S1/S2 and no rejection/bounce pattern is complete."
            )
        for c in candidates[:4]:
            if c["blocked_reasons"]:
                no_trade_reasons.append(f"{c['name']} ({c['timeframe']}): {c['blocked_reasons'][0]}")
            elif c["score"] < float(c.get("required_confidence") or 62):
                no_trade_reasons.append(
                    f"{c['name']} scored {c['score']}/100, below its "
                    f"{float(c.get('required_confidence') or 62):.0f} entry threshold."
                )
        if daily_locked:
            no_trade_reasons.append(daily_lock_reason or "Daily trading lock is active.")
        if not no_trade_reasons:
            no_trade_reasons.append("No high-probability setup right now. Wait for price to reach a pivot with OI confirmation.")
        warnings.extend([
            "Capital preservation is a position: WAIT is a valid decision.",
            "Re-scan after a 5-minute close or when price reaches the next pivot.",
        ])
        best_candidate = candidates[0] if candidates else None
        if best_candidate:
            ctx = best_candidate.get("context") or market_readiness(snap)
            ctx["bias"] = ctx.get("bias") or best_candidate.get("side")
            confluence = best_candidate.get("confluence") or {
                "score": ctx.get("score"), "tier": ctx.get("tier"),
                "passed": ctx.get("passed"), "total": ctx.get("total"),
                "failed": ctx.get("failed"),
            }
            confidence = int(max([c["score"] for c in candidates], default=0))
            confidence_kind = "setup_wait"
        else:
            ctx = market_readiness(snap)
            confluence = {
                "score": ctx.get("score"), "tier": ctx.get("tier"),
                "passed": ctx.get("passed"), "total": ctx.get("total"),
                "failed": ctx.get("failed"),
            }
            confidence = int(round(float(ctx.get("score") or 0)))
            confidence_kind = "readiness"
            if ctx.get("checks"):
                warnings.append(
                    f"Market readiness {confidence}/100 for the {ctx.get('bias')} side "
                    f"({ctx.get('bias_label')}); no actionable setup yet."
                )
            elif ctx.get("note"):
                warnings.append(str(ctx.get("note")))
        return {
            "action": "NO_TRADE",
            "direction": None,
            "setup": None,
            "contract": None,
            "confidence": confidence,
            "confidence_kind": confidence_kind,
            "candidates": candidates,
            "context": ctx,
            "confluence": confluence,
            "hypothesis": _wait_hypothesis(snap, constraints, ctx, best_candidate),
            "no_trade_reasons": no_trade_reasons,
            "warnings": warnings,
            "constraints": constraints,
            "generated_at": datetime.now(IST).isoformat(),
            "event_risk": event_risk,
            "entry_window": _entry_window(snap.get("session") or {}),
        }

    contract = _choose_contract(snap, best, constraints, daily_locked)
    if not contract or contract.get("error"):
        detail = (contract or {}).get("detail") or []
        no_trade_reasons = [
            (contract or {}).get("error") or "Contract selection failed.",
            *detail[:3],
            f"Top setup: {best['name']} at {best['trigger_level']['name']} scored {best['score']}/100.",
        ]
        ctx = best.get("context") or market_readiness(snap)
        return {
            "action": "NO_TRADE",
            "direction": best["side"],
            "setup": best,
            "contract": None,
            "confidence": best["score"],
            "confidence_kind": "setup_wait",
            "candidates": candidates,
            "context": ctx,
            "confluence": best.get("confluence"),
            "hypothesis": _wait_hypothesis(snap, constraints, ctx, best),
            "no_trade_reasons": no_trade_reasons,
            "warnings": best["warnings"] + [
                "The setup is valid but the contract is not executable within your budget/risk and charge gates."
            ],
            "constraints": constraints,
            "generated_at": datetime.now(IST).isoformat(),
            "event_risk": event_risk,
            "entry_window": _entry_window(snap.get("session") or {}),
        }

    combined_warnings = list(best["warnings"])
    if event_risk.get("level") == "AMBER":
        combined_warnings.append("Event risk AMBER: position size halved automatically.")
    if (snap.get("meta") or {}).get("simulated"):
        combined_warnings.append("Simulated feed: this card is for workflow testing, not live execution.")
    if contract["friction"].get("severity") != "ok":
        combined_warnings.append("Charges are above the 1.5% friction target; consider a higher-premium strike.")
    if contract["target"]["net_pct"] < float(constraints.get("target_pct") or 20) * 0.8:
        combined_warnings.append(
            f"Target capped at the next pivot: net {contract['target']['net_pct']}% vs requested "
            f"{constraints.get('target_pct')}%. Reward/risk {contract.get('fair_rr', '—')} — size down or wait for R2/R3."
        )
    if contract.get("fair_rr") is not None and contract["fair_rr"] < 1.15:
        combined_warnings.append(
            f"Marginal reward/risk ({contract['fair_rr']}): the next pivot is close relative to the stop. "
            f"Consider a tighter structural stop or skip."
        )

    # Entry zone: a small pullback band rather than chasing the ask.
    entry_premium = contract["premium"]
    entry_low = round(max(entry_premium * 0.985, 0.05), 2)
    entry_high = round(entry_premium * 1.012, 2)
    trigger = best["trigger_level"]
    if best["side"] == "bullish":
        validity = f"Valid while Spot > {levels_validity(snap, best)}"
    else:
        validity = f"Valid while Spot < {levels_validity(snap, best)}"

    rationale = [
        f"LEVEL: {best['parts']['level']['note']}",
        f"OI: {best['parts']['oi']['note']}",
        f"TREND/FLOW: {best['parts']['trend']['note']} Volume z {snap['indicators']['5m'].get('volume_z', 0):+.2f}.",
    ]
    if best.get("pattern"):
        rationale[1] = f"PATTERN: {best['pattern']['name']} ({best['pattern']['bias']}, strength {best['pattern']['strength']}/3). " + rationale[1]

    confidence = int(min(96, best["score"]))
    if contract["target"]["net_pct"] < 12:
        confidence = max(0, confidence - 3)
    if contract["spread_pct"] and contract["spread_pct"] > 1.2:
        confidence = max(0, confidence - 2)

    return {
        "action": f"BUY_{best['option_type']}",
        "direction": best["side"],
        "setup": best,
        "contract": contract,
        "confidence": confidence,
        "confidence_kind": "setup",
        "hypothesis": _buy_hypothesis(snap, best, contract, confidence),
        "confidence_breakdown": best["parts"],
        "context": best.get("context"),
        "confluence": best.get("confluence"),
        "rationale": rationale,
        "invalidation": _invalidation(snap, best),
        "entry_window": _entry_window(snap.get("session") or {}),
        "entry_validity": validity,
        "entry_zone": {"low": entry_low, "high": entry_high, "suggested": entry_premium},
        "candidates": candidates,
        "no_trade_reasons": [],
        "warnings": combined_warnings,
        "constraints": constraints,
        "decision_mode": constraints.get("decision_mode") or "5m",
        "generated_at": datetime.now(IST).isoformat(),
        "event_risk": event_risk,
    }


def levels_validity(snap: dict, setup: dict) -> float:
    levels = _safe_levels(snap)
    trigger = setup["trigger_level"]["name"]
    base = levels.get(trigger, 0.0)
    atr = float(setup.get("atr") or 12)
    # Allow a small buffer beyond the level so a valid retest still triggers.
    buf = atr * 0.35 if setup["side"] == "bullish" else -atr * 0.35
    return round(base + buf, 2)


def _invalidation(snap: dict, setup: dict) -> str:
    levels = _safe_levels(snap)
    trigger = setup["trigger_level"]["name"]
    atr = float(setup.get("atr") or 12)
    spot = float((snap.get("spot") or {}).get("price") or 0)
    if setup["side"] == "bullish":
        lvl = levels.get(trigger, spot) - atr * 0.5
        return f"Invalidate on a 5m close back below {trigger} ({lvl:.0f}) or if PCR flips down while price stalls."
    lvl = levels.get(trigger, spot) + atr * 0.5
    return f"Invalidate on a 5m close back above {trigger} ({lvl:.0f}) or if PCR flips up while price stalls."


def scan_summary(snap: dict, signal: dict[str, Any]) -> dict[str, Any]:
    """Compact digest used by the AI layer and the top bar."""
    chain = snap.get("option_chain") or {}
    ind5 = (snap.get("indicators") or {}).get("5m") or {}
    ind15 = (snap.get("indicators") or {}).get("15m") or {}
    return {
        "source": (snap.get("meta") or {}).get("source"),
        "spot": (snap.get("spot") or {}).get("price"),
        "futures": (snap.get("futures") or {}).get("price"),
        "vix": (snap.get("vix") or {}).get("level"),
        "vix_regime": ((snap.get("vix") or {}).get("regime") or {}).get("label"),
        "session": (snap.get("session") or {}).get("label"),
        "expiry": (snap.get("expiry") or {}).get("label"),
        "pcr": chain.get("pcr"),
        "pcr_change": chain.get("pcr_change"),
        "max_pain": chain.get("max_pain"),
        "atm": chain.get("atm"),
        "support_wall": (chain.get("walls") or {}).get("support_strike"),
        "resistance_wall": (chain.get("walls") or {}).get("resistance_strike"),
        "pivots": (snap.get("pivots") or {}).get("day", {}).get("fib") if snap.get("pivots") else None,
        "nearest_level": ((snap.get("pivots") or {}).get("context") or {}).get("nearest"),
        "rsi_5m": ind5.get("rsi14"),
        "rsi_15m": ind15.get("rsi14"),
        "vwap_5m": (ind5.get("vwap") or {}).get("vwap"),
        "atr_5m": ind5.get("atr14"),
        "ema_alignment_5m": ind5.get("ema_alignment"),
        "volume_z_5m": ind5.get("volume_z"),
        "event_risk": (snap.get("event_risk") or {}).get("level"),
        "event_reasons": (snap.get("event_risk") or {}).get("reasons"),
        "sentiment": snap.get("sentiment"),
        "decision_mode": (signal.get("constraints") or {}).get("decision_mode"),
        "htf_ema_15m": ind15.get("ema_alignment"),
        "htf_rsi_15m": ind15.get("rsi14"),
        "anchor_5m": (ind5.get("vwap") or {}).get("vwap"),
        "anchor_proxy": (ind5.get("vwap") or {}).get("proxy"),
        "quadrant": (chain.get("quadrants") or {}).get("dominant"),
        "quadrant_counts": (chain.get("quadrants") or {}).get("counts"),
        "skew": chain.get("skew"),
        "signal_action": signal.get("action"),
        "signal_setup": (signal.get("setup") or {}).get("name") if signal.get("setup") else None,
        "signal_score": signal.get("confidence"),
        "confluence": signal.get("confluence"),
        "feed_health": (snap.get("meta") or {}).get("feed_health"),
        "news": (snap.get("news") or {}).get("items", [])[:8],
    }
