"""Nifty options scalping signal engine (9/21 EMA + VWAP + ADX + RSI + ATR).

Implements the methodology in "Scalping indicators for algo.docx":

* 3m or 5m Nifty spot chart for EMA 9/21, RSI(14) 60/40 and ADX(14) > 20.
* Current-month Nifty futures for real VWAP and volume confirmation.
* Two entry types:
    - Breakout (momentum expansion out of a 3-6 candle consolidation).
    - EMA pullback (pullback to the 9 EMA / 9-21 zone, rejection candle,
      next candle breaks the rejection high/low).
* Trading windows: 09:25-11:15 and 13:30-15:20 IST.
* Target +15-20 premium points, stop 8-10 premium points (clamped).
* ATM or 1-strike ITM options with delta 0.50-0.65 (ITM after 13:00 on expiry).
* No entries in flat/intertwined EMAs, tight <40-50 pt ranges, ADX < 20,
  ATR < 12, or outside the windows.

Pivot levels are not used for setup generation anywhere in this module.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np

from backend.config import NIFTY_LOT_SIZE
from backend.market.calendar import IST
from backend.quant import candles as patterns
from backend.quant.indicators import adx as adx_fn
from backend.quant.indicators import atr as atr_fn
from backend.quant.indicators import cci as cci_fn
from backend.quant.indicators import ema_series
from backend.quant.indicators import rsi as rsi_fn
from backend.quant.microstructure import charge_gate, expiry_gate
from backend.quant.optionchain import premium_candidates
from backend.quant.quality_policy import advisory_auto_eligibility, quality_auto_eligibility, DEFAULT_ADVISORY_AUTO_MIN_QUALITY
from backend.quant.sizing import round_trip_charges, size_scalp_position, size_small_target_position

# ---------------------------------------------------------------------------
# Defaults (merged into engine.DEFAULT_CONSTRAINTS)
# ---------------------------------------------------------------------------
SCALP_DEFAULTS: dict[str, Any] = {
    "strategy_mode": "scalp",
    "scalp_timeframe": "5m",
    "scalp_target_points": 10.0,   # default Quick plan: +10 premium points
    "scalp_sl_points": 8.0,        # default Quick plan: -8 premium points
    "scalp_max_lots": 1,           # document: 1 lot, full exit (no partial)
    "min_confidence": 50.0,
    "advisory_min_confidence": 25.0,
    "daily_max_loss": 4000.0,
    "max_trades_per_day": 50,
    "max_consecutive_losses": 5,
    "max_open_positions": 2,
    "scalp_min_adx": 14.0,
    "scalp_min_atr": 10.0,
    "scalp_rsi_bull": 55.0,
    "scalp_rsi_bear": 45.0,
    "scalp_cci_period": 20,
    "scalp_cci_bull_min": 100.0,
    "scalp_cci_bear_max": -100.0,
    "scalp_ema_sep_min": 1.0,      # points; smaller gap = flat/intertwined
    "scalp_tight_range": 40.0,     # document: skip ranges under 40-50 pts
    "scalp_cons_min": 20.0,        # consolidation floor (points)
    "scalp_max_breakout_candle": 40.0,
    "scalp_min_delta": 0.50,
    "scalp_max_delta": 0.65,
    "scalp_itm_min_confidence": 60.0,
    "scalp_itm_max_delta": 0.85,
    "advisory_high_quality_min": 80.0,
    "advisory_auto_min_quality": 55.0,
    # Small-target mode: charge-aware fixed net rupee target and max net loss.
    "small_target_enabled": False,
    "small_target_net_profit": 350.0,
    "small_target_max_loss": 100.0,
    "small_target_max_spread_ratio": 0.6,
    "small_target_min_stop_points": 0.10,
    "small_target_cooldown_minutes": 3,
    "scalp_windows": [["09:25", "15:20"]],
    "scalp_breakout_windows": [["09:25", "10:30"]],
    "scalp_pullback_windows": [["10:00", "11:30"], ["13:45", "15:20"]],
    "scalp_expiry_itm_after": "13:00",
    "scalp_delta_target": 0.55,
    "scalp_orb_enabled": True,
    "scalp_vwap_enabled": True,
    "scalp_midday_box_enabled": True,
    "scalp_allow_long": True,
    "scalp_allow_short": True,
    "scalp_breakout_enabled": True,
    "scalp_pullback_enabled": True,
    "scalp_htf_filter": False,
    "scalp_htf_neutral_min_score": 0.0,
    "scalp_orb30_enabled": True,
    "scalp_orb30_min_range": 40.0,
    "scalp_orb30_sl_points": 8.0,
    "scalp_orb30_target_points": 10.0,
    "scalp_orb30_direction_filter": False,
    "scalp_orb30_use_filters": False,
    "scalp_orb30_gap_max_pct": 0.8,
    "scalp_h2_enabled": True,
    "scalp_h2_min_adx": 18.0,
    "scalp_h2_rsi_bull": 50.0,
    "scalp_h2_rsi_bear": 50.0,
    "scalp_h2_sl_points": 8.0,
    "scalp_h2_target_points": 10.0,
    "scalp_h2_lookback": 10,
    "scalp_h2_use_htf": True,
    # SANYAM reversion/drive research (off by default). These are separate
    # from the 9/21 trend checklist and use a time-based exit.
    "scalp_dip_enabled": True,
    "scalp_dip_lookback": 6,
    "scalp_dip_min_drop_pct": 0.3,
    "scalp_dip_min_vwap_atr": 0.0,
    "scalp_dip_entry_start": "09:45",
    "scalp_dip_entry_end": "12:00",
    "scalp_dip_target_points": 10.0,
    "scalp_dip_sl_points": 8.0,
    "scalp_drive_enabled": True,
    "scalp_drive_lookback": 6,
    "scalp_drive_min_rise_pct": 0.4,
    "scalp_drive_entry_start": "13:00",
    "scalp_drive_entry_end": "14:30",
    "scalp_drive_target_points": 10.0,
    "scalp_drive_sl_points": 8.0,
    "show_advisory_calls": True,
    "advisory_min_confidence": 25.0,
    # Second-half setup finder (afternoon VWAP reclaim + momentum expansion)
    "scalp_pm_enabled": True,
    "scalp_pm_entry_start": "12:30",
    "scalp_pm_entry_end": "14:30",
    "scalp_pm_min_move_pct": 0.4,
    "scalp_pm_vwap_margin_atr": 0.15,
    "scalp_pm_target_points": 10.0,
    "scalp_pm_sl_points": 8.0,
    # Early momentum ignition — ALWAYS advisory-only (never confirmed/auto).
    "scalp_ignition_enabled": True,
    "scalp_ignition_min_move_pct": 0.35,
    "scalp_ignition_min_body_pct": 0.60,
    "scalp_ignition_min_range_atr": 1.0,
    "scalp_ignition_target_points": 10.0,
    "scalp_ignition_sl_points": 8.0,
}

_SIDE_OPTION = {"bullish": "CE", "bearish": "PE"}


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _hm(t: Any) -> int | None:
    """'HH:MM[:SS]' -> minutes from midnight."""
    if not t:
        return None
    try:
        parts = str(t).split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def _in_windows(now_hm: int | None, windows: list) -> bool:
    if now_hm is None:
        return False
    for w in windows or []:
        try:
            a, b = _hm(w[0]), _hm(w[1])
        except Exception:
            continue
        if a is not None and b is not None and a <= now_hm <= b:
            return True
    return False


def _window_info(snap: dict[str, Any], constraints: dict[str, Any]) -> dict[str, Any]:
    session = snap.get("session") or {}
    now_hm = _hm(session.get("ist_time"))
    if now_hm is None:
        try:
            now_hm = _hm((snap.get("meta") or {}).get("replay", {}).get("bar_time", "")[11:16])
        except Exception:
            now_hm = None
    windows = constraints.get("scalp_windows") or SCALP_DEFAULTS["scalp_windows"]
    ok = _in_windows(now_hm, windows)
    label = "Window unknown" if now_hm is None else "Outside scalp windows"
    if now_hm is not None and ok:
        for w in windows or []:
            try:
                a, b = _hm(w[0]), _hm(w[1])
            except Exception:
                continue
            if a is not None and b is not None and a <= now_hm <= b:
                if a >= 13 * 60:
                    label = "Afternoon scalp window"
                elif b <= 11 * 60 + 30:
                    label = "Morning scalp window"
                else:
                    label = "All-day scalp window"
                break
    return {
        "ok": ok,
        "label": label,
        "now": session.get("ist_time"),
        "windows": windows,
    }


def _oi_bias(chain: dict[str, Any], side: str) -> tuple[bool, str]:
    if not chain or not chain.get("available"):
        return True, "Option chain unavailable; OI neutral."
    pcr = chain.get("pcr")
    pcr_chg = chain.get("pcr_change")
    totals = chain.get("totals") or {}
    ce_chg = _f(totals.get("ce_chg_oi"))
    pe_chg = _f(totals.get("pe_chg_oi"))
    if pcr is None:
        return True, "PCR unavailable; OI neutral."
    pcr = _f(pcr)
    pcr_chg = _f(pcr_chg)
    if side == "bullish":
        ok = (pcr_chg > 0) or (pe_chg > ce_chg) or pcr >= 1.05
        detail = f"PCR {pcr:.2f} ({pcr_chg:+.2f}), PE ΔOI {pe_chg:+.0f} vs CE ΔOI {ce_chg:+.0f}."
    else:
        ok = (pcr_chg < 0) or (ce_chg > pe_chg) or pcr <= 0.95
        detail = f"PCR {pcr:.2f} ({pcr_chg:+.2f}), CE ΔOI {ce_chg:+.0f} vs PE ΔOI {pe_chg:+.0f}."
    return bool(ok), detail


def _view(snap: dict[str, Any], constraints: dict[str, Any]) -> dict[str, Any]:
    """Compute the scalping indicator view for the configured timeframe."""
    tf = str(constraints.get("scalp_timeframe") or "5m")
    bars = (snap.get("candles") or {}).get(tf) or (snap.get("candles") or {}).get("5m") or []
    if tf not in {"1m", "3m", "5m"}:
        tf = "5m"
    # Indicators are computed on the prior-session warm-up + today; triggers are
    # evaluated on the last bars of that series (which are today's candles).
    warm = (snap.get("scalp_candles") or {}).get(tf) or []
    work = warm if len(warm) >= len(bars) else bars
    ind = (snap.get("indicators") or {}).get(tf) or {}
    fut_bars = ((snap.get("futures_candles") or {}).get(tf)) or []
    fut_ind = ((snap.get("futures_indicators") or {}).get(tf)) or {}
    spot = _f((snap.get("spot") or {}).get("price"))

    closes = [float(b["c"]) for b in work]
    e9 = e21 = None
    e9_prev = e21_prev = None
    e9_series = e21_series = None
    if len(closes) >= 25:
        e9_series = ema_series(np.asarray(closes), 9)
        e21_series = ema_series(np.asarray(closes), 21)
        e9 = float(e9_series[-1]); e21 = float(e21_series[-1])
        e9_prev = float(e9_series[-2]); e21_prev = float(e21_series[-2])
    ema_gap = (e9 - e21) if (e9 is not None and e21 is not None) else 0.0
    ema_gap_prev = (e9_prev - e21_prev) if (e9_prev is not None and e21_prev is not None) else 0.0
    e9_slope = (float(e9_series[-1]) - float(e9_series[-4])) if e9_series is not None and len(e9_series) >= 4 else 0.0
    e21_slope = (float(e21_series[-1]) - float(e21_series[-4])) if e21_series is not None and len(e21_series) >= 4 else 0.0

    rsi_now = rsi_fn(work, 14) if len(work) >= 16 else None
    rsi_prev = rsi_fn(work[:-1], 14) if len(work) >= 17 else None
    adx_data = adx_fn(work, 14) if len(work) >= 30 else None
    adx_now = _f(adx_data.get("adx")) if adx_data else None
    adx_prev_data = adx_fn(work[:-1], 14) if len(work) >= 31 else None
    adx_prev = _f(adx_prev_data.get("adx")) if adx_prev_data else None
    atr_now = atr_fn(work, 14) if len(work) >= 16 else None
    if atr_now is None:
        atr_now = _f(ind.get("atr14"))
    cci_period = max(2, int(_f(constraints.get("scalp_cci_period"), 20.0)))
    cci_now = cci_fn(work, cci_period) if len(work) >= cci_period else None

    # VWAP: futures (real volume) when available, otherwise the spot proxy.
    fut_vwap = _f((fut_ind.get("vwap") or {}).get("vwap")) if fut_ind else 0.0
    spot_vwap = _f((ind.get("vwap") or {}).get("vwap"))
    vwap_val = fut_vwap or spot_vwap
    vwap_source = "futures" if fut_vwap else ("spot_proxy" if spot_vwap else "none")
    vwap_price = _f(fut_bars[-1]["c"]) if fut_vwap and fut_bars else spot

    # Futures VWAP series (for VWAP reclaim detection) from real volume.
    fut_vwap_series: list[float] = []
    if fut_bars:
        cum_pv = 0.0
        cum_v = 0.0
        for fb in fut_bars:
            v = float(fb.get("v") or 0)
            tp = (float(fb["h"]) + float(fb["l"]) + float(fb["c"])) / 3.0
            if v > 0:
                cum_pv += tp * v
                cum_v += v
            else:
                cum_pv += tp
                cum_v += 1.0
            fut_vwap_series.append(cum_pv / cum_v if cum_v else tp)

    # Futures volume confirmation.
    volume_ratio = None
    last_volume = None
    avg_volume = None
    if fut_bars and len(fut_bars) >= 5:
        vols = [float(b.get("v") or 0) for b in fut_bars[-21:]]
        last_volume = vols[-1]
        if last_volume > 0:
            prior = vols[:-1] or vols
            avg_volume = sum(prior) / max(len(prior), 1)
            if avg_volume > 0:
                volume_ratio = last_volume / avg_volume

    range20 = 0.0
    session_bars = bars
    if len(session_bars) >= 20:
        seg = session_bars[-20:]
        range20 = max(float(b["h"]) for b in seg) - min(float(b["l"]) for b in seg)

    htf_ind = (snap.get("indicators") or {}).get("15m") or {}
    tf_min = {"1m": 1, "3m": 3, "5m": 5}.get(tf, 5)
    bar_complete = True
    meta = snap.get("meta") or {}
    if work:
        try:
            now_iso = meta.get("now_ist") or meta.get("real_ist")
            now_ts = datetime.fromisoformat(str(now_iso)).timestamp() if now_iso else None
            last_t = float(work[-1]["t"])
            if now_ts is not None:
                bar_complete = now_ts >= last_t + tf_min * 60
        except Exception:
            bar_complete = True
    return {
        "tf": tf,
        "bar_complete": bar_complete,
        "bar_start": (work[-1] or {}).get("time") if work else None,
        "bars": bars,
        "work": work,
        "htf_align": htf_ind.get("ema_alignment"),
        "ind": ind,
        "fut_bars": fut_bars,
        "fut_ind": fut_ind,
        "spot": spot,
        "last": bars[-1] if bars else None,
        "e9": e9, "e21": e21, "e9_prev": e9_prev, "e21_prev": e21_prev,
        "e9_series": e9_series, "e21_series": e21_series,
        "ema_gap": ema_gap, "ema_gap_prev": ema_gap_prev,
        "e9_slope": e9_slope, "e21_slope": e21_slope,
        "rsi": rsi_now, "rsi_prev": rsi_prev,
        "adx": adx_now, "adx_prev": adx_prev,
        "adx_rising": (adx_now is not None and adx_prev is not None and adx_now > adx_prev)
        or (adx_now is not None and adx_prev is None and adx_now >= 22),
        "adx_data": adx_data or {},
        "cci": cci_now, "cci_period": cci_period,
        "atr": atr_now,
        "vwap": vwap_val, "vwap_source": vwap_source, "vwap_price": vwap_price,
        "volume_ratio": volume_ratio, "last_volume": last_volume, "avg_volume": avg_volume,
        "fut_vwap_series": fut_vwap_series,
        "range20": round(range20, 2),
        "window": _window_info(snap, constraints),
        "prev_close": _f((snap.get("spot") or {}).get("prev_close")),
        "day_open": _f(bars[0]["o"]) if bars else 0.0,
        "simulated": bool((snap.get("meta") or {}).get("simulated")),
        "replay": bool((snap.get("meta") or {}).get("replay")),
    }


def _checks_for(side: str, view: dict[str, Any], constraints: dict[str, Any], chain: dict[str, Any]) -> list[dict[str, Any]]:
    """The document's confirmation checklist, scored 0-100 by weight."""
    min_adx = _f(constraints.get("scalp_min_adx"), 20.0)
    min_atr = _f(constraints.get("scalp_min_atr"), 12.0)
    sep_min = _f(constraints.get("scalp_ema_sep_min"), 1.5)
    rsi_bull = _f(constraints.get("scalp_rsi_bull"), 60.0)
    rsi_bear = _f(constraints.get("scalp_rsi_bear"), 40.0)
    e9, e21 = view["e9"], view["e21"]
    gap = view["ema_gap"]
    adx_now = view["adx"]
    rsi_now = view["rsi"]
    atr_now = view["atr"]
    vwap = view["vwap"]
    vp = view["vwap_price"]
    vol_ratio = view["volume_ratio"]
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, weight: float, detail: str, neutral: bool = False) -> None:
        checks.append({"name": name, "ok": bool(ok), "weight": weight, "detail": detail, "neutral": bool(neutral)})

    # 1) EMA 9/21 structure
    if e9 is None or e21 is None:
        add("ema_9_21", False, 2.0, "EMA warm-up (needs 25 candles).")
    else:
        if side == "bullish":
            aligned = e9 > e21 and view["e9_slope"] > 0 and view["e21_slope"] > 0
            sep = gap >= sep_min and gap >= view["ema_gap_prev"]
            detail = f"EMA9 {e9:.1f} vs EMA21 {e21:.1f} (gap {gap:+.1f}, slopes {view['e9_slope']:+.1f}/{view['e21_slope']:+.1f})."
        else:
            aligned = e9 < e21 and view["e9_slope"] < 0 and view["e21_slope"] < 0
            sep = gap <= -sep_min and gap <= view["ema_gap_prev"]
            detail = f"EMA9 {e9:.1f} vs EMA21 {e21:.1f} (gap {gap:+.1f}, slopes {view['e9_slope']:+.1f}/{view['e21_slope']:+.1f})."
        add("ema_9_21", aligned and sep, 2.0, detail)

    # 2) VWAP bias (futures chart)
    if vwap:
        ok = vp > vwap if side == "bullish" else vp < vwap
        add("vwap_bias", ok, 2.0,
            f"Price {vp:.1f} {'above' if vp > vwap else 'below'} VWAP {vwap:.1f} ({view['vwap_source']}).")
    else:
        add("vwap_bias", False, 2.0, "VWAP unavailable.")

    # 3) ADX trend strength
    if adx_now is None:
        add("adx_trend", False, 2.5, "ADX warm-up (needs ~30 candles).")
    else:
        ok = adx_now >= min_adx and (view["adx_rising"] or adx_now >= 22)
        add("adx_trend", ok, 2.5,
            f"ADX {adx_now:.1f} ({'rising' if view['adx_rising'] else 'flat/falling'}); needs ≥ {min_adx:.0f}.")

    # 4) RSI momentum 60/40
    if rsi_now is None:
        add("rsi_momentum", False, 1.5, "RSI warm-up.")
    else:
        if side == "bullish":
            ok = rsi_now >= rsi_bull
            detail = f"RSI {rsi_now:.1f}; needs ≥ {rsi_bull:.0f}."
        else:
            ok = rsi_now <= rsi_bear
            detail = f"RSI {rsi_now:.1f}; needs ≤ {rsi_bear:.0f}."
        add("rsi_momentum", ok, 1.5, detail)

    # 5) ATR range
    if atr_now is None:
        add("atr_range", False, 1.0, "ATR warm-up.")
    else:
        add("atr_range", atr_now >= min_atr, 1.0,
            f"ATR {atr_now:.1f} pts; needs ≥ {min_atr:.0f} for a ₹15–20 premium move.")

    # 6) Volume confirmation (futures)
    if vol_ratio is None:
        add("volume_confirm", True, 0.5, "Futures volume unavailable; neutral (proxy mode).", neutral=True)
    else:
        add("volume_confirm", vol_ratio >= 1.0, 1.0,
            f"Futures volume {vol_ratio:.2f}× 20-bar average.")

    # 7) Session window
    w = view["window"]
    add("session_window", bool(w["ok"]), 1.0, f"{w['label']} ({w['now']}).")

    # 8) OI bias (options context; the document does not require it, but it helps)
    oi_ok, oi_detail = _oi_bias(chain, side)
    add("oi_bias", oi_ok, 1.0, oi_detail)

    return checks


def _checklist(checks: list[dict[str, Any]]) -> dict[str, Any]:
    total_w = sum(c["weight"] for c in checks) or 1.0
    earned = sum(c["weight"] for c in checks if c["ok"])
    score = round(earned / total_w * 100, 1)
    passed = sum(1 for c in checks if c["ok"])
    failed = [c["name"] for c in checks if not c["ok"]]
    tier = "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D"
    return {"score": score, "tier": tier, "passed": passed, "total": len(checks), "failed": failed}


def _context_for(side: str, view: dict[str, Any], constraints: dict[str, Any], chain: dict[str, Any]) -> dict[str, Any]:
    checks = _checks_for(side, view, constraints, chain)
    cl = _checklist(checks)
    return {
        "version": 2,
        "kind": "scalp",
        "bias": side,
        "timeframe": view["tf"],
        "score": cl["score"],
        "tier": cl["tier"],
        "passed": cl["passed"],
        "total": cl["total"],
        "failed": cl["failed"],
        "checks": checks,
        "scalp": {
            "timeframe": view["tf"],
            "ema9": round(view["e9"], 2) if view["e9"] is not None else None,
            "ema21": round(view["e21"], 2) if view["e21"] is not None else None,
            "ema_gap": round(view["ema_gap"], 2),
            "vwap": round(view["vwap"], 2) if view["vwap"] else None,
            "vwap_source": view["vwap_source"],
            "adx": round(view["adx"], 1) if view["adx"] is not None else None,
            "adx_rising": view["adx_rising"],
            "rsi": round(view["rsi"], 1) if view["rsi"] is not None else None,
            "cci": round(view["cci"], 2) if view.get("cci") is not None else None,
            "cci_period": view.get("cci_period", 20),
            "atr": round(view["atr"], 1) if view["atr"] is not None else None,
            "volume_ratio": round(view["volume_ratio"], 2) if view["volume_ratio"] is not None else None,
            "range20": view["range20"],
            "window": view["window"],
            "bar_complete": view.get("bar_complete", True),
            "bar_start": view.get("bar_start"),
        },
    }


def _base_blocked(snap: dict[str, Any], view: dict[str, Any], constraints: dict[str, Any],
                  daily_locked: bool, daily_lock_reason: str | None) -> list[str]:
    blocked: list[str] = []
    session = snap.get("session") or {}
    if daily_locked:
        blocked.append(daily_lock_reason or "Daily trading lock is active.")
    if (snap.get("event_risk") or {}).get("level") == "RED":
        blocked.append("Event risk RED — no new trades today.")
    meta = snap.get("meta") or {}
    health = meta.get("feed_health") or {}
    if not health.get("ok", True) and not meta.get("simulated"):
        blocked.append(health.get("reason") or "Stale feed — live buy signals suppressed.")
    minutes_left = session.get("minutes_to_close")
    if minutes_left is not None and minutes_left <= 10:
        blocked.append(f"Only {minutes_left} min to close: no fresh entries in the last 10 minutes.")
    if not view["window"]["ok"]:
        win_txt = ", ".join(
            f"{w[0]}–{w[1]}" for w in (view["window"].get("windows") or []) if isinstance(w, (list, tuple)) and len(w) >= 2
        ) or "configured windows"
        blocked.append(
            f"Outside scalp windows ({win_txt} IST); now {view['window']['now']}."
        )
    return blocked


def _common_gates(view: dict[str, Any], side: str, constraints: dict[str, Any]) -> list[str]:
    blocked: list[str] = []
    min_adx = _f(constraints.get("scalp_min_adx"), 20.0)
    min_atr = _f(constraints.get("scalp_min_atr"), 12.0)
    sep_min = _f(constraints.get("scalp_ema_sep_min"), 1.5)
    tight = _f(constraints.get("scalp_tight_range"), 40.0)
    rsi_bull = _f(constraints.get("scalp_rsi_bull"), 60.0)
    rsi_bear = _f(constraints.get("scalp_rsi_bear"), 40.0)
    e9, e21 = view["e9"], view["e21"]
    if e9 is None or e21 is None:
        blocked.append("EMA 9/21 still warming up.")
    else:
        aligned = (e9 > e21) if side == "bullish" else (e9 < e21)
        if not aligned:
            blocked.append(f"EMA 9/21 not aligned with {side}.")
        elif abs(view["ema_gap"]) < sep_min:
            blocked.append(f"EMA 9/21 flat/intertwined (gap {view['ema_gap']:+.1f} < {sep_min:.1f} pts).")
    if view["adx"] is None:
        blocked.append("ADX still warming up.")
    elif view["adx"] < min_adx:
        blocked.append(f"ADX {view['adx']:.1f} < {min_adx:.0f} — sideways filter, skip.")
    elif not view["adx_rising"] and view["adx"] < 22:
        blocked.append(f"ADX {view['adx']:.1f} is not rising (needs > 22–25).")
    if view["atr"] is None:
        blocked.append("ATR still warming up.")
    elif view["atr"] < min_atr:
        blocked.append(f"ATR {view['atr']:.1f} < {min_atr:.0f} — not enough range for a ₹15–20 move.")
    if view["range20"] and view["range20"] < tight:
        blocked.append(f"Tight sideways range ({view['range20']:.0f} pts < {tight:.0f}) — no trade.")
    if view["vwap"]:
        wrong = (view["vwap_price"] < view["vwap"]) if side == "bullish" else (view["vwap_price"] > view["vwap"])
        if wrong:
            blocked.append(f"Price is on the wrong side of VWAP ({view['vwap_price']:.1f} vs {view['vwap']:.1f}).")
    if constraints.get("scalp_htf_filter"):
        htf = view.get("htf_align")
        if htf in {"bullish", "bearish"} and htf != side:
            blocked.append(f"15m EMA alignment is {htf} — trend filter blocks {side}.")
    if view["rsi"] is not None:
        if side == "bullish" and view["rsi"] < rsi_bull:
            blocked.append(f"RSI {view['rsi']:.1f} < {rsi_bull:.0f}.")
        if side == "bearish" and view["rsi"] > rsi_bear:
            blocked.append(f"RSI {view['rsi']:.1f} > {rsi_bear:.0f}.")
    return blocked


def _pattern_at(bars: list[dict], idx: int, side: str) -> dict[str, Any] | None:
    best = None
    for p in patterns.detect_at(bars, idx):
        if p.get("bias") != side:
            continue
        if best is None or p.get("strength", 0) > best.get("strength", 0):
            best = p
    return best


def _rejection_candle(bars: list[dict], idx: int, side: str, ema9: float | None, ema21: float | None) -> tuple[bool, dict[str, Any] | None]:
    """A rejection candle closing back on the correct side of the 9 EMA."""
    b = bars[idx]
    rng = max(float(b["h"]) - float(b["l"]), 1e-9)
    body = abs(float(b["c"]) - float(b["o"]))
    pat = _pattern_at(bars, idx, side)
    if side == "bullish":
        strong = float(b["c"]) > float(b["o"]) and body / rng >= 0.35
        close_ok = ema9 is None or float(b["c"]) >= ema9
    else:
        strong = float(b["c"]) < float(b["o"]) and body / rng >= 0.35
        close_ok = ema9 is None or float(b["c"]) <= ema9
    if pat and pat.get("strength", 0) >= 2 and close_ok:
        return True, pat
    if strong and close_ok:
        return True, pat
    return False, pat


def _make_candidate(
    view: dict[str, Any], side: str, setup_id: str, name: str, tag: str, logic: str,
    trigger_name: str, trigger_price: float, spot_sl: float, constraints: dict[str, Any],
    ctx: dict[str, Any], blocked: list[str], pattern: dict[str, Any] | None, extra: dict[str, Any],
) -> dict[str, Any]:
    checks = ctx["checks"]
    cl = {"score": ctx["score"], "tier": ctx["tier"], "passed": ctx["passed"], "total": ctx["total"], "failed": ctx["failed"]}
    # Score: 25 baseline + weighted checklist + structure quality.
    raw_score = 25.0 + ctx["score"] * 0.55
    if pattern and pattern.get("strength", 0) >= 3:
        raw_score += 6
    elif pattern and pattern.get("strength", 0) >= 2:
        raw_score += 3
    if view["adx"] is not None and view["adx"] >= 25:
        raw_score += 6
    if view["volume_ratio"] is not None and view["volume_ratio"] >= 1.2:
        raw_score += 4
    if view["atr"] is not None and view["atr"] >= 15:
        raw_score += 3
    raw_score_int = int(max(0, min(100, round(raw_score))))
    score = min(raw_score, 45.0) if blocked else raw_score
    score = int(max(0, min(100, round(score))))

    target_points = _f(constraints.get("scalp_target_points"), 17.0)
    delta_est = _f(constraints.get("scalp_delta_target"), 0.55)
    sign = 1 if side == "bullish" else -1
    target_spot = trigger_price + sign * (target_points / max(delta_est, 0.1))
    spot = view["spot"]
    a = view["adx"]
    r = view["rsi"]
    e9, e21 = view["e9"], view["e21"]
    parts = {
        "level": {"points": 6, "max": 10, "note": f"{trigger_name} {trigger_price:.2f}; VWAP {view['vwap']:.2f} ({view['vwap_source']})." if view["vwap"] else f"{trigger_name} {trigger_price:.2f}."},
        "pattern": {"points": (6 if (pattern and pattern.get("strength", 0) >= 3) else 4 if pattern else 2), "max": 10, "note": (pattern or {}).get("name", "Trigger candle")},
        "trend": {"points": 8 if ctx["score"] >= 70 else 5, "max": 10, "note": f"EMA9 {e9:.1f} vs EMA21 {e21:.1f} ({view['tf']}); gap {view['ema_gap']:+.1f}." if e9 and e21 else "EMA warm-up."},
        "momentum": {"points": 6 if (r is not None and ((side == "bullish" and r >= 60) or (side == "bearish" and r <= 40))) else 3, "max": 10, "note": f"RSI {r:.1f}; ADX {a:.1f} ({'rising' if view['adx_rising'] else 'flat'})." if a is not None and r is not None else "Momentum warm-up."},
        "oi": {"points": 4 if (ctx and any(c["name"] == "oi_bias" and c["ok"] for c in checks)) else 2, "max": 5, "note": next((c["detail"] for c in checks if c["name"] == "oi_bias"), "OI neutral.")},
        "flow": {"points": 4 if (view["volume_ratio"] is not None and view["volume_ratio"] >= 1.0) else 2, "max": 5, "note": f"Futures volume {view['volume_ratio']:.2f}× avg." if view["volume_ratio"] is not None else "Volume proxy neutral."},
        "regime": {"points": 4 if view["window"]["ok"] else 1, "max": 5, "note": f"{view['window']['label']}; ATR {view['atr']:.1f}." if view["atr"] else view["window"]["label"]},
    }
    warnings = []
    if blocked:
        warnings.append("Setup structure present but filters block entry: " + blocked[0])
    return {
        "setup_id": setup_id,
        "name": name,
        "tag": tag,
        "side": side,
        "option_type": _SIDE_OPTION[side],
        "logic": logic,
        "timeframe": view["tf"],
        "trigger_level": {"name": trigger_name, "price": round(float(trigger_price), 2)},
        "targets": [{"name": "T1", "price": round(float(target_spot), 2)}],
        "pattern": pattern,
        "bar_time": (view["last"] or {}).get("time"),
        "spot_at_signal": round(spot, 2),
        "atr": round(float(view["atr"] or 0), 2),
        "score": score,
        "raw_score": raw_score_int,
        "quality_score": raw_score_int,
        "quality_tier": cl.get("tier"),
        "quality_passed": int(ctx.get("passed") or 0),
        "quality_total": int(ctx.get("total") or 0),
        "high_quality": bool(raw_score_int >= 80 or (cl.get("tier") == "A" and int(ctx.get("passed") or 0) >= 7)),
        "required_confidence": _f(constraints.get("min_confidence"), 62.0),
        "oi_confirmation": {"ok": any(c["name"] == "oi_bias" and c["ok"] for c in checks),
                            "note": next((c["detail"] for c in checks if c["name"] == "oi_bias"), "")},
        "blocked_reasons": blocked,
        "warnings": warnings,
        "parts": parts,
        "context": ctx,
        "confluence": cl,
        "extra": {"spot_sl": round(float(spot_sl), 2), "trigger_price": round(float(trigger_price), 2),
                  "target_points": target_points, **extra},
    }


def _sync_quality(cand: dict[str, Any], raw_score: float | None = None) -> None:
    q = int(max(0, min(100, round(_f(raw_score if raw_score is not None else cand.get("score"), 0.0)))))
    cand["raw_score"] = q
    cand["quality_score"] = q
    cl = cand.get("confluence") or {}
    cand["quality_tier"] = cl.get("tier")
    cand["quality_passed"] = int(cl.get("passed") or 0)
    cand["quality_total"] = int(cl.get("total") or 0)
    cand["high_quality"] = bool(q >= 80 or (cl.get("tier") == "A" and int(cl.get("passed") or 0) >= 7))


def _breakout_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                        base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    bars = view["work"]
    if len(bars) < 30 or len(view["bars"]) < 7:
        return None
    last = bars[-1]
    atr = view["atr"] or 0
    rng = float(last["h"]) - float(last["l"])
    body = abs(float(last["c"]) - float(last["o"]))
    if rng <= 0:
        return None
    strong = (float(last["c"]) > float(last["o"]) if side == "bullish" else float(last["c"]) < float(last["o"])) and body / rng >= 0.55
    if not strong:
        return None
    max_breakout = _f(constraints.get("scalp_max_breakout_candle"), 40.0)
    cons_floor = _f(constraints.get("scalp_cons_min"), 20.0)
    tight = _f(constraints.get("scalp_tight_range"), 40.0)
    tol = max(atr * 0.2, 4.0)
    cons = None
    for n in range(3, 7):
        if len(bars) < n + 25 or len(view["bars"]) < n + 1:
            continue
        seg = bars[-1 - n:-1]
        hi = max(float(x["h"]) for x in seg)
        lo = min(float(x["l"]) for x in seg)
        width = hi - lo
        if width > max(cons_floor, min(tight, atr * 0.9)):
            continue
        if side == "bullish":
            side_ok = min(float(x["l"]) for x in seg) >= view["vwap"] - tol and min(float(x["c"]) for x in seg) >= (view["e21"] or 0) - tol
            broke = float(last["c"]) > hi
        else:
            side_ok = max(float(x["h"]) for x in seg) <= view["vwap"] + tol and max(float(x["c"]) for x in seg) <= (view["e21"] or 0) + tol
            broke = float(last["c"]) < lo
        if side_ok and broke:
            cand = (n, hi, lo, width)
            if cons is None or width < cons[3]:
                cons = cand
    if cons is None:
        return None
    n, hi, lo, width = cons
    blocked = list(base_blocked) + _common_gates(view, side, constraints)
    if rng > max_breakout:
        blocked.append(f"Breakout candle {rng:.0f} pts > {max_breakout:.0f} — late/chase risk.")
    vol = view["volume_ratio"]
    if vol is not None and vol < 1.0:
        blocked.append(f"Breakout volume {vol:.2f}× is below average.")
    if side == "bullish":
        trigger = hi
        spot_sl = min(float(last["l"]), view["e21"] or float(last["l"])) - 2.0
        pat = _pattern_at(bars, len(bars) - 1, "bullish")
    else:
        trigger = lo
        spot_sl = max(float(last["h"]), view["e21"] or float(last["h"])) + 2.0
        pat = _pattern_at(bars, len(bars) - 1, "bearish")
    return _make_candidate(
        view, side, "scalp_breakout",
        "9/21 Breakout (Momentum Expansion)" if side == "bullish" else "9/21 Breakdown (Momentum Expansion)",
        "BREAKOUT", "Tight 3–6 candle consolidation on the trend side of VWAP/EMAs; strong candle closes beyond the box.",
        "CONSOLIDATION HIGH" if side == "bullish" else "CONSOLIDATION LOW",
        trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "breakout", "cons_bars": n, "cons_width": round(width, 2), "candle_range": round(rng, 2)},
    )


def _pullback_formation(view: dict[str, Any], constraints: dict[str, Any],
                        base_blocked: list[str], prefer_side: str | None = None) -> dict[str, Any] | None:
    """Human-readable Pullback formation progress, even before a candidate fires.

    Mirrors the Pullback gates (trend stack, 9 EMA pullback, 21 EMA hold,
    rejection candle, RSI hook, trigger break, entry filters) so the UI can show
    how much of the setup is formed and the exact missing piece while IDLE.
    """
    bars = view["work"]
    e9s, e21s = view.get("e9_series"), view.get("e21_series")
    if len(bars) < 30 or len(view.get("bars") or []) < 3 or e9s is None or e21s is None:
        return None
    idx = len(bars) - 1
    atr = view["atr"] or 0.0
    tol = max(atr * 0.18, 3.0)
    hold_tol = max(atr * 0.35, 5.0)
    sep_min = _f(constraints.get("scalp_ema_sep_min"), 1.5)
    rsi_bull_th = _f(constraints.get("scalp_rsi_bull"), 60.0)
    rsi_bear_th = _f(constraints.get("scalp_rsi_bear"), 40.0)
    spot = view["spot"]
    vwap = view["vwap"]
    vp = view["vwap_price"]
    e9_now = float(e9s[idx])
    e21_now = float(e21s[idx])
    gap_now = e9_now - e21_now

    def build(side: str) -> dict[str, Any]:
        stages: list[dict[str, Any]] = []
        opt = _SIDE_OPTION[side]
        word = "bullish" if side == "bullish" else "bearish"

        def add(key: str, label: str, ok: bool, detail: str) -> None:
            stages.append({"key": key, "label": label, "ok": bool(ok), "detail": detail})

        def finish(trigger: float | None) -> dict[str, Any]:
            formed = sum(1 for st in stages if st["ok"])
            total = len(stages)
            missing_stage = next((st for st in stages if not st["ok"]), None)
            if missing_stage:
                missing_label = missing_stage["label"]
                missing_detail = missing_stage["detail"]
            else:
                missing_label = "Confirmation"
                missing_detail = "All Pullback stages are formed; waiting for confirmation/qualification."
            return {
                "setup_id": "scalp_pullback",
                "setup_name": "9/21 EMA Pullback",
                "label": "Pullback forming",
                "side": side,
                "option_type": opt,
                "formed": formed,
                "total": total,
                "progress": int(round(formed / max(total, 1) * 100)),
                "stages": stages,
                "missing_stage": missing_label,
                "missing": missing_detail,
                "trigger": (
                    {"name": "REJECTION HIGH" if side == "bullish" else "REJECTION LOW", "price": round(trigger, 2)}
                    if trigger is not None else None
                ),
                "bar_time": (view["last"] or {}).get("time"),
            }

        # 1) Trend stack: EMA 9/21 alignment + separation + VWAP side.
        ema_ok = (gap_now >= sep_min) if side == "bullish" else (gap_now <= -sep_min)
        vwap_ok = True
        if vwap:
            vwap_ok = (vp > vwap) if side == "bullish" else (vp < vwap)
        if ema_ok and vwap_ok:
            trend_detail = (
                f"EMA9 {e9_now:.1f} {'above' if side == 'bullish' else 'below'} EMA21 {e21_now:.1f} "
                f"(gap {gap_now:+.1f}); price {vp:.1f} {'above' if vp > (vwap or vp) else 'below'} VWAP {vwap:.1f}."
            )
        elif not ema_ok:
            trend_detail = (
                f"EMA 9/21 not {word} yet (EMA9 {e9_now:.1f} vs EMA21 {e21_now:.1f}, gap {gap_now:+.1f}; "
                f"needs {'≥' if side == 'bullish' else '≤'} {sep_min if side == 'bullish' else -sep_min:+.1f})."
            )
        else:
            trend_detail = f"Price {vp:.1f} is still on the wrong side of VWAP {vwap:.1f}."
        add("trend", "Trend stack", ema_ok and vwap_ok, trend_detail)

        # 2) CCI(20) directional momentum confirmation.
        cci_now_fm = view.get("cci")
        cci_period_fm = int(_f(constraints.get("scalp_cci_period"), 20.0))
        cci_bull_min_fm = _f(constraints.get("scalp_cci_bull_min"), 100.0)
        cci_bear_max_fm = _f(constraints.get("scalp_cci_bear_max"), -100.0)
        cci_thresh = cci_bull_min_fm if side == "bullish" else cci_bear_max_fm
        if cci_now_fm is None:
            cci_ok = False
            cci_detail = f"CCI({cci_period_fm}) warm-up."
        else:
            cci_val_fm = _f(cci_now_fm)
            cci_ok = cci_val_fm >= cci_thresh if side == "bullish" else cci_val_fm <= cci_thresh
            cci_detail = (
                f"CCI({cci_period_fm}) {cci_val_fm:.1f}; needs "
                f"{'≥' if side == 'bullish' else '≤'} {cci_thresh:.0f} for a {opt} pullback."
                if not cci_ok else
                f"CCI({cci_period_fm}) {cci_val_fm:.1f} confirms {word} momentum "
                f"({'≥' if side == 'bullish' else '≤'} {cci_thresh:.0f})."
            )
        add("cci", "CCI(20) confirmation", cci_ok, cci_detail)

        # The candidate requires at least 7 five-minute bars from today's
        # session. Without this gate, an early-session lookback can borrow
        # yesterday's bars and falsely show a fully formed Pullback.
        today_bars = len(view.get("bars") or [])
        session_ok = today_bars >= 7
        add(
            "session_bars", "Session history", session_ok,
            f"{today_bars}/7 five-minute bars today"
            + ("" if session_ok else " — Pullback structure waits for at least 7 bars today (around 09:45 IST)."),
        )
        if not session_ok:
            for key, label in (
                ("pullback", "Pullback to 9 EMA"), ("hold21", "Held 21 EMA"),
                ("rejection", "Rejection candle"), ("rsi_hook", "Momentum hook"),
                ("trigger", "Trigger break"), ("filters", "Entry filters"),
            ):
                add(key, label, False,
                    f"Waiting for session history: {today_bars}/7 five-minute bars today.")
            return finish(None)

        # Find the most recent rejection candle (current or previous closed bar),
        # matching the candidate's two-bar rejection check.
        rej_idx = None
        pat = None
        for ci in (idx, idx - 1):
            if ci < 0:
                continue
            ok_r, p_r = _rejection_candle(bars, ci, side, float(e9s[ci]), float(e21s[ci]))
            if ok_r:
                rej_idx, pat = ci, p_r
                break

        if rej_idx is not None:
            window = list(range(max(0, rej_idx - 5), rej_idx))
            seq_end = rej_idx
        else:
            window = list(range(max(0, idx - 5), idx + 1))
            seq_end = idx

        # 2) Pullback touch of the 9 EMA.
        if side == "bullish":
            touches = [j for j in window if float(bars[j]["l"]) <= float(e9s[j]) + tol]
        else:
            touches = [j for j in window if float(bars[j]["h"]) >= float(e9s[j]) - tol]
        touch_i = touches[-1] if touches else None
        if touch_i is not None:
            tb = bars[touch_i]
            pull_detail = (
                f"Price pulled back to 9 EMA {float(e9s[touch_i]):.1f} at {tb.get('time')} "
                f"(bar {'low' if side == 'bullish' else 'high'} {float(tb['l'] if side == 'bullish' else tb['h']):.1f})."
            )
        else:
            pull_detail = (
                f"No pullback to 9 EMA {e9_now:.1f} yet in the last {max(len(window), 1)} bars "
                f"(spot {spot:.1f})."
            )
        add("pullback", "Pullback to 9 EMA", touch_i is not None, pull_detail)

        # 3) Pullback held on the trend side of the 21 EMA.
        if touch_i is not None:
            seq = list(range(touch_i, seq_end)) or [touch_i]
            if rej_idx is not None and rej_idx not in seq:
                seq.append(rej_idx)
            if side == "bullish":
                held = all(float(bars[j]["c"]) >= float(e21s[j]) - hold_tol for j in seq)
            else:
                held = all(float(bars[j]["c"]) <= float(e21s[j]) + hold_tol for j in seq)
            hold_detail = (
                f"Pullback {'held above' if side == 'bullish' else 'held below'} 21 EMA "
                f"{e21_now:.1f}." if held else
                f"Pullback closed through 21 EMA {e21_now:.1f} (needs to hold the trend side)."
            )
        else:
            held = False
            hold_detail = "Waiting for the pullback to start before checking the 21 EMA hold."
        add("hold21", "Held 21 EMA", held, hold_detail)

        # 4) Rejection candle at the 9 EMA.
        if rej_idx is not None:
            b = bars[rej_idx]
            rng = max(float(b["h"]) - float(b["l"]), 1e-9)
            body = abs(float(b["c"]) - float(b["o"]))
            if side == "bullish":
                wick_ok = (float(b["h"]) - max(float(b["o"]), float(b["c"]))) <= 0.35 * rng
                strong_body = float(b["c"]) > float(b["o"]) and wick_ok and body / rng >= 0.35
            else:
                wick_ok = (min(float(b["o"]), float(b["c"])) - float(b["l"])) <= 0.35 * rng
                strong_body = float(b["c"]) < float(b["o"]) and wick_ok and body / rng >= 0.35
            rej_ok = bool(pat and pat.get("strength", 0) >= 2) or strong_body
            rej_detail = (
                f"{pat.get('name') if pat and pat.get('strength', 0) >= 2 else 'Strong rejection candle'} "
                f"at {b.get('time')} closed {'above' if side == 'bullish' else 'below'} 9 EMA {float(e9s[rej_idx]):.1f}."
                if rej_ok else
                f"Candle at {b.get('time')} is not a strong {word} rejection candle at the 9 EMA."
            )
        else:
            rej_ok = False
            rej_detail = (
                f"No {word} rejection candle at the 9 EMA yet "
                f"(last close {float(bars[idx]['c']):.1f} vs EMA9 {e9_now:.1f})."
            )
        add("rejection", "Rejection candle", rej_ok, rej_detail)

        # 5) RSI hook (dip-and-recover for bullish, pop-and-fade for bearish).
        rsi_now = view["rsi"]
        rsi_vals: list[float] = []
        if rej_idx is not None:
            for j in range(max(0, rej_idx - 5), rej_idx + 1):
                v = rsi_fn(bars[: j + 1], 14)
                if v is not None:
                    rsi_vals.append(v)
        if rej_idx is None:
            hook_ok = False
            hook_detail = "Waiting for the rejection candle before checking the RSI hook."
        elif rsi_now is None or not rsi_vals:
            hook_ok = True
            hook_detail = "RSI warm-up; hook not evaluated."
        elif side == "bullish":
            hook_ok = min(rsi_vals) <= rsi_bull_th and rsi_now >= rsi_bull_th
            hook_detail = (
                f"RSI dipped to {min(rsi_vals):.1f} and recovered to {rsi_now:.1f} (threshold {rsi_bull_th:.0f})."
                if hook_ok else
                f"RSI hook missing (dip {min(rsi_vals):.1f}, now {rsi_now:.1f}; needs dip ≤ {rsi_bull_th:.0f} then back ≥ {rsi_bull_th:.0f})."
            )
        else:
            hook_ok = max(rsi_vals) >= rsi_bear_th and rsi_now <= rsi_bear_th
            hook_detail = (
                f"RSI bounced to {max(rsi_vals):.1f} and faded to {rsi_now:.1f} (threshold {rsi_bear_th:.0f})."
                if hook_ok else
                f"RSI hook missing (bounce {max(rsi_vals):.1f}, now {rsi_now:.1f}; needs bounce ≥ {rsi_bear_th:.0f} then back ≤ {rsi_bear_th:.0f})."
            )
        add("rsi_hook", "Momentum hook", hook_ok, hook_detail)

        # 6) Trigger break of the rejection candle high/low.
        trigger = None
        if rej_idx is not None:
            trigger = float(bars[rej_idx]["h"] if side == "bullish" else bars[rej_idx]["l"])
            if rej_idx == idx:
                broken = (spot > trigger) if side == "bullish" else (spot < trigger)
            else:
                broken = (
                    float(bars[idx]["h"]) > trigger if side == "bullish"
                    else float(bars[idx]["l"]) < trigger
                )
            if broken:
                trig_detail = (
                    f"Trigger break confirmed {'above' if side == 'bullish' else 'below'} "
                    f"{trigger:.2f} (spot {spot:.2f})."
                )
            else:
                dist = max((trigger - spot) if side == "bullish" else (spot - trigger), 0.0)
                trig_detail = (
                    f"Needs break {'above' if side == 'bullish' else 'below'} rejection "
                    f"{'high' if side == 'bullish' else 'low'} {trigger:.2f} "
                    f"(spot {spot:.2f}; {dist:.2f} pts away)."
                )
        else:
            broken = False
            trig_detail = "Waiting for the rejection candle before arming the trigger."
        add("trigger", "Trigger break", broken, trig_detail)

        # 7) Entry filters / global blockers.
        gate_blocked = list(base_blocked) + _common_gates(view, side, constraints)
        filters_ok = not gate_blocked
        filter_detail = gate_blocked[0] if gate_blocked else "ADX, ATR, RSI and session filters aligned."
        add("filters", "Entry filters", filters_ok, filter_detail)
        return finish(trigger)

    options = [build(side) for side in ("bullish", "bearish")]
    if prefer_side in {"bullish", "bearish"}:
        chosen = next(o for o in options if o["side"] == prefer_side)
    else:
        def rank(f: dict[str, Any]) -> tuple[int, int, int, float]:
            side = f["side"]
            trend_ok = 1 if f["stages"][0]["ok"] else 0
            sign_ok = 1 if ((side == "bullish" and gap_now >= 0) or (side == "bearish" and gap_now <= 0)) else 0
            return (int(f["formed"]), trend_ok, sign_ok, abs(gap_now))
        chosen = max(options, key=rank)
    return chosen


def _pullback_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                        base_blocked: list[str], ctx: dict[str, Any], snap: dict[str, Any]) -> dict[str, Any] | None:
    bars = view["work"]
    if len(bars) < 30 or len(view["bars"]) < 3 or view["e9_series"] is None:
        return None
    # CCI(20) trend-strength confirmation: CE needs >= +100, PE needs <= -100.
    cci_now = view.get("cci")
    cci_period = int(_f(constraints.get("scalp_cci_period"), 20.0))
    cci_bull_min = _f(constraints.get("scalp_cci_bull_min"), 100.0)
    cci_bear_max = _f(constraints.get("scalp_cci_bear_max"), -100.0)
    if cci_now is None:
        return None
    if side == "bullish" and _f(cci_now) < cci_bull_min:
        return None
    if side == "bearish" and _f(cci_now) > cci_bear_max:
        return None
    e9s, e21s = view["e9_series"], view["e21_series"]
    atr = view["atr"] or 0
    tol = max(atr * 0.18, 3.0)
    # Case A: last closed candle is the rejection candle and live spot has broken its extreme.
    # Case B: previous candle was the rejection candle and the last candle broke its extreme.
    idx = len(bars) - 1
    trigger_price = None
    rej_idx = None
    pat = None
    ema9_now = float(e9s[idx]) if e9s is not None else None
    ema21_now = float(e21s[idx]) if e21s is not None else None
    if side == "bullish":
        ok_a, pat_a = _rejection_candle(bars, idx, "bullish", ema9_now, ema21_now)
        if ok_a and view["spot"] > float(bars[idx]["h"]):
            rej_idx, pat, trigger_price = idx, pat_a, float(bars[idx]["h"])
        elif idx >= 1:
            ok_b, pat_b = _rejection_candle(bars, idx - 1, "bullish", float(e9s[idx - 1]), float(e21s[idx - 1]))
            if ok_b and float(bars[idx]["h"]) > float(bars[idx - 1]["h"]):
                rej_idx, pat, trigger_price = idx - 1, pat_b, float(bars[idx - 1]["h"])
    else:
        ok_a, pat_a = _rejection_candle(bars, idx, "bearish", ema9_now, ema21_now)
        if ok_a and view["spot"] < float(bars[idx]["l"]):
            rej_idx, pat, trigger_price = idx, pat_a, float(bars[idx]["l"])
        elif idx >= 1:
            ok_b, pat_b = _rejection_candle(bars, idx - 1, "bearish", float(e9s[idx - 1]), float(e21s[idx - 1]))
            if ok_b and float(bars[idx]["l"]) < float(bars[idx - 1]["l"]):
                rej_idx, pat, trigger_price = idx - 1, pat_b, float(bars[idx - 1]["l"])
    if rej_idx is None or trigger_price is None:
        return None
    win_start = max(0, rej_idx - 5)
    window = list(range(win_start, rej_idx))
    if not window or len(view["bars"]) < 7:
        return None
    # Anchor the pullback at the most recent touch of the 9 EMA. Only closes from
    # that touch through the rejection candle must hold the 21 EMA — bars before
    # the pullback started are not part of it.
    hold_tol = max(atr * 0.35, 5.0)
    if side == "bullish":
        touches = [j for j in window if float(bars[j]["l"]) <= float(e9s[j]) + tol]
    else:
        touches = [j for j in window if float(bars[j]["h"]) >= float(e9s[j]) - tol]
    if not touches:
        return None
    touch_i = touches[-1]
    pull_idx = list(range(touch_i, rej_idx)) or [touch_i]
    gap = float(e9s[rej_idx]) - float(e21s[rej_idx])
    if side == "bullish":
        if gap <= 0:
            return None
        held = all(float(bars[j]["c"]) >= float(e21s[j]) - hold_tol for j in pull_idx + [rej_idx])
        swing = min(float(bars[j]["l"]) for j in pull_idx + [rej_idx])
        spot_sl = min(swing, float(e21s[rej_idx])) - 2.0
    else:
        if gap >= 0:
            return None
        held = all(float(bars[j]["c"]) <= float(e21s[j]) + hold_tol for j in pull_idx + [rej_idx])
        swing = max(float(bars[j]["h"]) for j in pull_idx + [rej_idx])
        spot_sl = max(swing, float(e21s[rej_idx])) + 2.0
    if not held:
        return None
    blocked = list(base_blocked) + _common_gates(view, side, constraints)
    # RSI dip/hook: dipped toward 50-55 then back above 60 (mirror for bear).
    rsi_now = view["rsi"]
    rsi_bull_th = _f(constraints.get("scalp_rsi_bull"), 60.0)
    rsi_bear_th = _f(constraints.get("scalp_rsi_bear"), 40.0)
    rsi_vals = []
    for j in range(max(0, rej_idx - 5), rej_idx + 1):
        v = rsi_fn(bars[: j + 1], 14)
        if v is not None:
            rsi_vals.append(v)
    if side == "bullish":
        if rsi_now is not None and rsi_vals and not (min(rsi_vals) <= rsi_bull_th and rsi_now >= rsi_bull_th):
            blocked.append(f"RSI hook missing (dip min {min(rsi_vals):.1f}, now {rsi_now:.1f}; needs dip then ≥ {rsi_bull_th:.0f}).")
        if pat is None or pat.get("strength", 0) < 2:
            # A strong rejection body is accepted when no named pattern fired.
            b = bars[rej_idx]
            rng = max(float(b["h"]) - float(b["l"]), 1e-9)
            wick_ok = (float(b["h"]) - max(float(b["o"]), float(b["c"]))) <= 0.35 * rng
            body = abs(float(b["c"]) - float(b["o"]))
            if not (float(b["c"]) > float(b["o"]) and wick_ok and body / rng >= 0.35):
                blocked.append("No bullish rejection candle (hammer / engulfing) at the 9 EMA.")
    else:
        if rsi_now is not None and rsi_vals and not (max(rsi_vals) >= rsi_bear_th and rsi_now <= rsi_bear_th):
            blocked.append(f"RSI hook missing (bounce max {max(rsi_vals):.1f}, now {rsi_now:.1f}; needs hook below {rsi_bear_th:.0f}).")
        if pat is None or pat.get("strength", 0) < 2:
            b = bars[rej_idx]
            rng = max(float(b["h"]) - float(b["l"]), 1e-9)
            wick_ok = (min(float(b["o"]), float(b["c"])) - float(b["l"])) <= 0.35 * rng
            body = abs(float(b["c"]) - float(b["o"]))
            if not (float(b["c"]) < float(b["o"]) and wick_ok and body / rng >= 0.35):
                blocked.append("No bearish rejection candle (shooting star / engulfing) at the 9 EMA.")
    return _make_candidate(
        view, side, "scalp_pullback",
        "9/21 EMA Pullback" if side == "bullish" else "9/21 EMA Pullback (Short)",
        "PULLBACK", "Trend above/below VWAP and 9/21 EMA; pullback to the 9 EMA with a rejection candle; enter on the break of its high/low.",
        "REJECTION HIGH" if side == "bullish" else "REJECTION LOW",
        trigger_price, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "pullback", "rej_index": rej_idx, "rsi_dip": round(min(rsi_vals), 1) if rsi_vals else None},
    )


def _today_bars(view: dict[str, Any]) -> list[dict[str, Any]]:
    return view["bars"]


def _orb_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                   base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Opening Range Breakout: first 15-minute high/low, first close beyond it."""
    today = _today_bars(view)
    tf_min = {"1m": 1, "3m": 3, "5m": 5}.get(view["tf"], 5)
    need = max(3, 15 // tf_min)
    if len(today) <= need:
        return None
    orb = today[:need]
    or_high = max(float(b["h"]) for b in orb)
    or_low = min(float(b["l"]) for b in orb)
    last = today[-1]
    # First break only.
    broke_before = False
    for b in today[need:-1]:
        if side == "bullish" and float(b["c"]) > or_high:
            broke_before = True; break
        if side == "bearish" and float(b["c"]) < or_low:
            broke_before = True; break
    if broke_before:
        return None
    close = float(last["c"])
    if side == "bullish" and not close > or_high:
        return None
    if side == "bearish" and not close < or_low:
        return None
    rng = max(float(last["h"]) - float(last["l"]), 1e-9)
    body = abs(close - float(last["o"]))
    if body / rng < 0.45:
        return None
    blocked = list(base_blocked) + _common_gates(view, side, constraints)
    max_candle = _f(constraints.get("scalp_max_breakout_candle"), 40.0)
    if rng > max_candle * 1.5:
        blocked.append(f"ORB breakout candle {rng:.0f} pts is extended — avoid chasing.")
    if side == "bullish":
        trigger = or_high
        spot_sl = min(or_low, view["e21"] or or_low) - 2.0
        pat = _pattern_at(view["work"], len(view["work"]) - 1, "bullish")
    else:
        trigger = or_low
        spot_sl = max(or_high, view["e21"] or or_high) + 2.0
        pat = _pattern_at(view["work"], len(view["work"]) - 1, "bearish")
    return _make_candidate(
        view, side, "scalp_orb",
        "Opening Range Breakout (15m)" if side == "bullish" else "Opening Range Breakdown (15m)",
        "ORB", "First 15-minute range broken by a strong close on the trend side of VWAP/EMAs.",
        "OR HIGH" if side == "bullish" else "OR LOW",
        trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "orb", "or_high": round(or_high, 2), "or_low": round(or_low, 2)},
    )


def _vwap_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                    base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """VWAP reclaim/rejection aligned with the 9/21 EMA trend (futures VWAP)."""
    fut = view["fut_bars"]
    series = view["fut_vwap_series"]
    if len(fut) >= 3 and len(series) == len(fut):
        c_now, c_prev = float(fut[-1]["c"]), float(fut[-2]["c"])
        v_now, v_prev = series[-1], series[-2]
        if side == "bullish":
            cross = c_prev <= v_prev and c_now > v_now
        else:
            cross = c_prev >= v_prev and c_now < v_now
    else:
        # proxy: spot current close vs session VWAP (no previous series)
        return None
    if not cross:
        return None
    today = _today_bars(view)
    last = today[-1]
    rng = max(float(last["h"]) - float(last["l"]), 1e-9)
    body = abs(float(last["c"]) - float(last["o"]))
    if side == "bullish" and float(last["c"]) <= float(last["o"]):
        return None
    if side == "bearish" and float(last["c"]) >= float(last["o"]):
        return None
    if body / rng < 0.35:
        return None
    blocked = list(base_blocked) + _common_gates(view, side, constraints)
    if side == "bullish":
        trigger = float(last["c"])
        spot_sl = min(float(last["l"]), view["e21"] or float(last["l"])) - 2.0
    else:
        trigger = float(last["c"])
        spot_sl = max(float(last["h"]), view["e21"] or float(last["h"])) + 2.0
    pat = _pattern_at(view["work"], len(view["work"]) - 1, side)
    return _make_candidate(
        view, side, "scalp_vwap",
        "VWAP Reclaim" if side == "bullish" else "VWAP Rejection",
        "VWAP", "Futures VWAP crossed with the 9/21 EMA trend and momentum confirmation.",
        "VWAP", view["vwap"] or trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "vwap"},
    )


def _midday_box_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                          base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Midday 11:15-13:30 range, traded only on the first post-13:30 break."""
    today = _today_bars(view)
    if not today:
        return None
    def hm(b: dict[str, Any]) -> int | None:
        return _hm(b.get("time"))
    box = [b for b in today if hm(b) is not None and _hm("11:15") <= hm(b) < _hm("13:30")]
    after = [b for b in today if hm(b) is not None and hm(b) >= _hm("13:30")]
    if len(box) < 3 or len(after) < 1:
        return None
    box_hi = max(float(b["h"]) for b in box)
    box_lo = min(float(b["l"]) for b in box)
    last = after[-1]
    broke_before = False
    for b in after[:-1]:
        if side == "bullish" and float(b["c"]) > box_hi:
            broke_before = True; break
        if side == "bearish" and float(b["c"]) < box_lo:
            broke_before = True; break
    if broke_before:
        return None
    close = float(last["c"])
    if side == "bullish" and not close > box_hi:
        return None
    if side == "bearish" and not close < box_lo:
        return None
    blocked = list(base_blocked) + _common_gates(view, side, constraints)
    if side == "bullish":
        trigger = box_hi
        spot_sl = min(float(last["l"]), view["e21"] or float(last["l"])) - 2.0
    else:
        trigger = box_lo
        spot_sl = max(float(last["h"]), view["e21"] or float(last["h"])) + 2.0
    pat = _pattern_at(view["work"], len(view["work"]) - 1, side)
    return _make_candidate(
        view, side, "scalp_midday_box",
        "Midday Range Breakout" if side == "bullish" else "Midday Range Breakdown",
        "MIDDAY", "First close beyond the 11:15–13:30 range with trend and momentum alignment.",
        "MIDDAY BOX HIGH" if side == "bullish" else "MIDDAY BOX LOW",
        trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "midday_box", "box_high": round(box_hi, 2), "box_low": round(box_lo, 2)},
    )


def _orb30_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                     base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """30-minute Opening Range Breakout (one trade/day, range filter, 2:1 RR).

    Based on the Nifty 30-minute ORB research: first 30-minute high/low, skip
    ranges under 40 points, skip >0.8% open gaps, first close beyond the range,
    stop 10 premium points, target 20 premium points (2:1).
    """
    today = view["bars"]
    tf_min = {"1m": 1, "3m": 3, "5m": 5}.get(view["tf"], 5)
    need = max(6, 30 // tf_min)
    if len(today) <= need:
        return None
    orb = today[:need]
    or_high = max(float(b["h"]) for b in orb)
    or_low = min(float(b["l"]) for b in orb)
    width = or_high - or_low
    blocked = list(base_blocked)
    min_range = _f(constraints.get("scalp_orb30_min_range"), 40.0)
    if width < min_range:
        blocked.append(f"OR30 range {width:.0f} pts < {min_range:.0f} — tiny-range skip.")
    prev = _f(view.get("prev_close"))
    op = _f(view.get("day_open"))
    gap_max = _f(constraints.get("scalp_orb30_gap_max_pct"), 0.8)
    gap_pct = abs(op - prev) / prev * 100 if prev else 0.0
    if gap_pct > gap_max:
        blocked.append(f"Open gap {gap_pct:.2f}% > {gap_max:.2f}% — ORB skew skip.")
    # one trade/day: if any prior post-OR candle closed beyond either edge, skip
    for b in today[need:-1]:
        if float(b["c"]) > or_high or float(b["c"]) < or_low:
            return None
    last = today[-1]
    if side == "bullish" and not float(last["c"]) > or_high:
        return None
    if side == "bearish" and not float(last["c"]) < or_low:
        return None
    # opening-range candle direction
    or_dir = "bullish" if float(today[need - 1]["c"]) >= float(today[0]["o"]) else "bearish"
    if constraints.get("scalp_orb30_direction_filter") and side != or_dir:
        blocked.append(f"OR30 direction filter: opening range was {or_dir}.")
    if constraints.get("scalp_orb30_use_filters", False):
        blocked += _common_gates(view, side, constraints)
    if side == "bullish":
        trigger = or_high
        spot_sl = or_low
        pat = _pattern_at(view["work"], len(view["work"]) - 1, "bullish")
    else:
        trigger = or_low
        spot_sl = or_high
        pat = _pattern_at(view["work"], len(view["work"]) - 1, "bearish")
    sl_pts = _f(constraints.get("scalp_orb30_sl_points"), 10.0)
    tgt_pts = _f(constraints.get("scalp_orb30_target_points"), 20.0)
    cand = _make_candidate(
        view, side, "scalp_orb30",
        "ORB 30m Breakout" if side == "bullish" else "ORB 30m Breakdown",
        "ORB30", "30-minute opening range breakout; skip tiny ranges and big gaps; 2:1 premium target.",
        "OR30 HIGH" if side == "bullish" else "OR30 LOW",
        trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "orb30", "or_high": round(or_high, 2), "or_low": round(or_low, 2),
         "or_width": round(width, 2), "target_points": tgt_pts, "sl_points": sl_pts},
    )
    base_score = 55.0
    base_score += 10 if width >= 80 else 6 if width >= 60 else 0
    if view.get("volume_ratio") is not None and view["volume_ratio"] >= 1.2:
        base_score += 5
    if constraints.get("scalp_orb30_use_filters", False):
        base_score += min(12.0, ctx.get("score", 0) * 0.15)
    cand["score"] = 45 if blocked else int(max(0, min(100, round(base_score))))
    _sync_quality(cand)
    return cand


def _h2_signal(bars: list[dict], j: int, side: str, e9s, e21s, tol: float) -> bool:
    b = bars[j]
    rng = max(float(b["h"]) - float(b["l"]), 1e-9)
    body = abs(float(b["c"]) - float(b["o"]))
    if body / rng < 0.35:
        return False
    if side == "bullish":
        return float(b["c"]) > float(b["o"]) and float(b["c"]) >= float(e9s[j]) and float(b["l"]) <= float(e21s[j]) + tol
    return float(b["c"]) < float(b["o"]) and float(b["c"]) <= float(e9s[j]) and float(b["h"]) >= float(e21s[j]) - tol


def _h2_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                  base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Al Brooks-style second pullback (H2/L2) at the 20 EMA (EMA21 here).

    Trend must be intact; two pullback attempts near the 20 EMA with the second
    holding (higher low / lower high), then a signal bar closing back through
    the 9 EMA; enter on the break of the signal bar extreme.
    """
    bars = view["work"]
    if len(bars) < 35 or len(view["bars"]) < 5 or view["e9_series"] is None:
        return None
    e9s, e21s = view["e9_series"], view["e21_series"]
    atr = view["atr"] or 0
    tol = max(atr * 0.22, 4.0)
    idx = len(bars) - 1
    rej = None
    pat = None
    trigger = None
    # Case A (live): signal on the last closed bar and spot breaks its extreme
    if _h2_signal(bars, idx, side, e9s, e21s, tol):
        if (side == "bullish" and view["spot"] > float(bars[idx]["h"])) or (side == "bearish" and view["spot"] < float(bars[idx]["l"])):
            rej, trigger = idx, (float(bars[idx]["h"]) if side == "bullish" else float(bars[idx]["l"]))
    # Case B (replay/next candle): previous bar was the signal, last bar breaks it
    if rej is None and idx >= 1 and _h2_signal(bars, idx - 1, side, e9s, e21s, tol):
        if (side == "bullish" and float(bars[idx]["h"]) > float(bars[idx - 1]["h"])) or (side == "bearish" and float(bars[idx]["l"]) < float(bars[idx - 1]["l"])):
            rej = idx - 1
            trigger = float(bars[idx - 1]["h"]) if side == "bullish" else float(bars[idx - 1]["l"])
    if rej is None or trigger is None:
        return None
    look = int(constraints.get("scalp_h2_lookback") or 10)
    w0 = max(0, rej - look)
    # Trend: 9/21 aligned and 21 EMA sloping with the side
    gap = float(e9s[rej]) - float(e21s[rej])
    slope = float(e21s[rej]) - float(e21s[max(0, rej - 5)])
    if side == "bullish" and not (gap > 0 and slope > 0):
        return None
    if side == "bearish" and not (gap < 0 and slope < 0):
        return None
    # Count pullback attempts that reached the 20 EMA zone and check the last holds.
    attempts: list[tuple[int, float]] = []
    prev_touch = False
    for j in range(w0, rej):
        b = bars[j]
        if side == "bullish":
            touch = float(b["l"]) <= float(e21s[j]) + tol
            val = float(b["l"])
        else:
            touch = float(b["h"]) >= float(e21s[j]) - tol
            val = float(b["h"])
        if touch and not prev_touch:
            attempts.append((j, val))
        prev_touch = touch
    if len(attempts) < 2:
        return None
    first_v, last_v = attempts[0][1], attempts[-1][1]
    if side == "bullish" and last_v < first_v - tol:
        return None
    if side == "bearish" and last_v > first_v + tol:
        return None
    blocked = list(base_blocked)
    min_atr = _f(constraints.get("scalp_min_atr"), 12.0)
    if view["atr"] is None or view["atr"] < min_atr:
        blocked.append(f"ATR below {min_atr:.0f}.")
    h2_adx = _f(constraints.get("scalp_h2_min_adx"), 18.0)
    if view["adx"] is None or view["adx"] < h2_adx:
        blocked.append(f"H2 needs ADX ≥ {h2_adx:.0f} (now {view['adx'] or 0:.1f}).")
    rsi_now = view["rsi"]
    rb = _f(constraints.get("scalp_h2_rsi_bull"), 50.0)
    rs = _f(constraints.get("scalp_h2_rsi_bear"), 50.0)
    if rsi_now is not None:
        if side == "bullish" and rsi_now < rb:
            blocked.append(f"H2 RSI {rsi_now:.1f} < {rb:.0f}.")
        if side == "bearish" and rsi_now > rs:
            blocked.append(f"H2 RSI {rsi_now:.1f} > {rs:.0f}.")
    if view["vwap"]:
        wrong = (view["vwap_price"] < view["vwap"]) if side == "bullish" else (view["vwap_price"] > view["vwap"])
        if wrong:
            blocked.append("H2 price is on the wrong side of VWAP.")
    if constraints.get("scalp_htf_filter", False) and constraints.get("scalp_h2_use_htf", True):
        htf = view.get("htf_align")
        if htf in {"bullish", "bearish"} and htf != side:
            blocked.append(f"HTF {htf} blocks {side}.")
    if side == "bullish":
        swing = min(float(bars[j]["l"]) for j in range(w0, rej + 1))
        spot_sl = min(swing, float(e21s[rej])) - 2.0
        pat = _pattern_at(bars, rej, "bullish")
    else:
        swing = max(float(bars[j]["h"]) for j in range(w0, rej + 1))
        spot_sl = max(swing, float(e21s[rej])) + 2.0
        pat = _pattern_at(bars, rej, "bearish")
    sl_pts = _f(constraints.get("scalp_h2_sl_points"), 12.0)
    tgt_pts = _f(constraints.get("scalp_h2_target_points"), 20.0)
    cand = _make_candidate(
        view, side, "scalp_h2",
        "20 EMA Second Pullback (H2)" if side == "bullish" else "20 EMA Second Pullback (L2)",
        "H2/L2", "Trend intact; two pullbacks to the 20 EMA with the second holding; break of the signal bar.",
        "H2 SIGNAL HIGH" if side == "bullish" else "L2 SIGNAL LOW",
        trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "h2", "attempts": len(attempts), "target_points": tgt_pts, "sl_points": sl_pts},
    )
    return cand


def _in_clock_range(now_hm: int | None, start: str, end: str) -> bool:
    if now_hm is None:
        return False
    a, b = _hm(start), _hm(end)
    return a is not None and b is not None and a <= now_hm <= b


def _dip_reversal_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                            base_blocked: list[str], ctx: dict[str, Any], snap: dict[str, Any]) -> dict[str, Any] | None:
    """Buy a sharp 30-minute Nifty dip in the morning, exit after ~2 hours.

    This is our own event-study result (498 real Upstox sessions, Oct 2024–Dec
    2026): 30-minute down moves of >=0.3–0.4% mean-revert over the next 1.5–2
    hours, but only in the morning; afternoon dips continue lower. It is
    deliberately long-only and does not use the 9/21 trend checklist, because
    the entry happens below VWAP/EMA with weak RSI.
    """
    if side != "bullish" or not constraints.get("scalp_dip_enabled"):
        return None
    bars = view["bars"]
    if not view.get("bar_complete", True):
        bars = bars[:-1]
    look = max(3, int(constraints.get("scalp_dip_lookback") or 6))
    if len(bars) < look + 2:
        return None
    now_hm = _hm((snap.get("session") or {}).get("ist_time"))
    if not _in_clock_range(now_hm, constraints.get("scalp_dip_entry_start") or "09:45",
                           constraints.get("scalp_dip_entry_end") or "12:00"):
        return None
    last = bars[-1]
    ref = bars[-1 - look]
    ret = float(last["c"]) / float(ref["c"]) - 1
    drop_pct = -ret * 100
    min_drop = _f(constraints.get("scalp_dip_min_drop_pct"), 0.3)
    if drop_pct < min_drop:
        return None
    price = float(last["c"])
    spot_now = _f(view.get("spot")) or price
    vwap = _f(view.get("vwap"))
    atr = _f(view.get("atr"))
    stretch = ((vwap - price) / atr) if vwap and atr else 0.0
    min_stretch = _f(constraints.get("scalp_dip_min_vwap_atr"), 0.0)
    blocked = list(base_blocked)
    if min_stretch > 0 and stretch < min_stretch:
        return None
    if atr is None or atr <= 0:
        blocked.append("ATR not available for the dip stop.")
    # A dip in a still-strong tape (RSI not collapsed) had the best hit rate.
    rsi = view.get("rsi")
    score = 68 + min(18, (drop_pct - min_drop) * 35) + min(8, max(0.0, stretch) * 4)
    if rsi is not None and rsi >= 55:
        score += 5
    score = int(max(0, min(96, round(score))))
    sl_pts = _f(constraints.get("scalp_dip_sl_points"), 40.0)
    tgt_pts = _f(constraints.get("scalp_dip_target_points"), 80.0)
    spot_sl = spot_now - (sl_pts / 0.55)
    cand = _make_candidate(
        view, side, "scalp_dip",
        "SANYAM Dip Reversal (Long)",
        "DIP REV", "30-minute displacement down; buy the mean-reversion back toward VWAP; time exit after ~2 hours.",
        "30m DIP LOW", price, spot_sl, constraints, ctx, blocked, None,
        {"setup_style": "dip_reversal", "lookback_bars": look,
         "drop_pct": round(drop_pct, 3), "vwap_stretch_atr": round(stretch, 3),
         "target_points": tgt_pts, "sl_points": sl_pts},
    )
    cand["score"] = score
    _sync_quality(cand, score)
    cand["confluence"] = {**(cand.get("confluence") or {}), "score": score}
    cand["parts"] = {**(cand.get("parts") or {}),
        "displacement": {"points": min(10, int(drop_pct * 10)), "max": 10,
                          "note": f"30m drop {drop_pct:.2f}% (needs {min_drop:.2f}%)."},
        "vwap_stretch": {"points": min(6, int(max(0, stretch) * 3)), "max": 6,
                          "note": f"{stretch:.2f} ATR below VWAP."},
        "rsi": {"points": 5 if (rsi is not None and rsi >= 55) else 2, "max": 5,
                 "note": f"RSI {rsi:.1f} at the dip." if rsi is not None else "RSI warm-up."},
        "time": {"points": 6, "max": 6, "note": "Morning reversion window (09:45–12:00)."},
        "exit": {"points": 3, "max": 3, "note": "Time exit ~2 hours; wide structural stop."},
    }
    return cand


def _afternoon_drive_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                               base_blocked: list[str], ctx: dict[str, Any], snap: dict[str, Any]) -> dict[str, Any] | None:
    """Buy a strong 13:00–14:30 up-move and hold into the close.

    The second event-study result: in the 13:00 hour, a >=0.4% 30-minute
    up-move continued for the next ~1.5 hours, the opposite of the morning
    dip-reversal behaviour.
    """
    if side != "bullish" or not constraints.get("scalp_drive_enabled"):
        return None
    bars = view["bars"]
    if not view.get("bar_complete", True):
        bars = bars[:-1]
    look = max(3, int(constraints.get("scalp_drive_lookback") or 6))
    if len(bars) < look + 2:
        return None
    now_hm = _hm((snap.get("session") or {}).get("ist_time"))
    if not _in_clock_range(now_hm, constraints.get("scalp_drive_entry_start") or "13:00",
                           constraints.get("scalp_drive_entry_end") or "14:30"):
        return None
    last = bars[-1]
    ref = bars[-1 - look]
    rise_pct = (float(last["c"]) / float(ref["c"]) - 1) * 100
    min_rise = _f(constraints.get("scalp_drive_min_rise_pct"), 0.4)
    if rise_pct < min_rise:
        return None
    price = float(last["c"])
    spot_now = _f(view.get("spot")) or price
    vwap = _f(view.get("vwap"))
    atr = _f(view.get("atr"))
    blocked = list(base_blocked)
    if atr is None or atr <= 0:
        blocked.append("ATR not available for the drive stop.")
    if vwap and price < vwap:
        blocked.append(f"Drive needs price above VWAP ({price:.1f} < {vwap:.1f}).")
    score = 68 + min(18, (rise_pct - min_rise) * 35)
    rsi = view.get("rsi")
    if rsi is not None and rsi >= 55:
        score += 5
    score = int(max(0, min(96, round(score))))
    sl_pts = _f(constraints.get("scalp_drive_sl_points"), 40.0)
    tgt_pts = _f(constraints.get("scalp_drive_target_points"), 80.0)
    spot_sl = spot_now - (sl_pts / 0.55)
    cand = _make_candidate(
        view, side, "scalp_drive",
        "SANYAM Afternoon Drive (Long)",
        "DRIVE", "Afternoon 30-minute upside expansion; buy continuation and hold into the close.",
        "30m DRIVE HIGH", price, spot_sl, constraints, ctx, blocked, None,
        {"setup_style": "afternoon_drive", "lookback_bars": look,
         "rise_pct": round(rise_pct, 3), "target_points": tgt_pts, "sl_points": sl_pts},
    )
    cand["score"] = score
    _sync_quality(cand, score)
    cand["confluence"] = {**(cand.get("confluence") or {}), "score": score}
    cand["parts"] = {**(cand.get("parts") or {}),
        "displacement": {"points": min(10, int(rise_pct * 10)), "max": 10,
                          "note": f"30m rise {rise_pct:.2f}% (needs {min_rise:.2f}%)."},
        "vwap": {"points": 6 if (vwap and price >= vwap) else 2, "max": 6,
                  "note": f"Price {price:.1f} vs VWAP {vwap:.1f}." if vwap else "VWAP warm-up."},
        "rsi": {"points": 5 if (rsi is not None and rsi >= 55) else 2, "max": 5,
                 "note": f"RSI {rsi:.1f}." if rsi is not None else "RSI warm-up."},
        "time": {"points": 6, "max": 6, "note": "Afternoon continuation window (13:00–14:30)."},
    }
    return cand


def _second_half_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                           base_blocked: list[str], ctx: dict[str, Any], snap: dict[str, Any]) -> dict[str, Any] | None:
    """Second-half setup finder (afternoon only).

    Two afternoon techniques are evaluated on the completed 5m bar:
    * PM Momentum Drive — a >=0.4% 30-minute expansion in the direction of VWAP.
    * PM VWAP Reclaim — a confirmed close back through session VWAP with 9/21 EMA
      alignment and RSI confirmation.
    It exists because the morning dip/reversal edge does not carry into the
    afternoon; this finder has its own entry window, scoring and exits.
    """
    if not constraints.get("scalp_pm_enabled"):
        return None
    bars = view["bars"]
    if not view.get("bar_complete", True):
        bars = bars[:-1]
    look = 6
    if len(bars) < look + 3:
        return None
    now_hm = _hm((snap.get("session") or {}).get("ist_time"))
    if not _in_clock_range(now_hm, constraints.get("scalp_pm_entry_start") or "12:30",
                           constraints.get("scalp_pm_entry_end") or "14:30"):
        return None
    last = bars[-1]; prev = bars[-2]
    price = float(last["c"]); prev_c = float(prev["c"])
    spot_now = _f(view.get("spot")) or price
    atr = _f(view.get("atr"))
    e9, e21 = _f(view.get("e9")), _f(view.get("e21"))
    rsi = view.get("rsi")
    adx = view.get("adx")
    # session VWAP series on the same bars (spot proxy; live futures VWAP is in view)
    tps = [(float(b["h"]) + float(b["l"]) + float(b["c"])) / 3.0 for b in bars]
    vwaps = []
    csum = 0.0
    for j, tp in enumerate(tps):
        csum += tp
        vwaps.append(csum / (j + 1))
    vw, vw_prev = vwaps[-1], vwaps[-2]
    if view.get("vwap"):
        vw = _f(view.get("vwap"), vw)
    min_move = _f(constraints.get("scalp_pm_min_move_pct"), 0.4)
    ret = (price / float(bars[-1 - look]["c"]) - 1) * 100
    tech = None
    score = 0.0
    tag = ""
    logic = ""
    trigger_name = ""
    # PM Momentum Drive: long-only, aligned with VWAP.
    if side == "bullish" and ret >= min_move and price > vw:
        tech = "pm_drive"
        tag = "PM DRIVE"
        trigger_name = "PM DRIVE HIGH"
        logic = f"Afternoon 30m expansion {ret:.2f}% with price above VWAP; momentum continuation."
        score = 68 + min(18, (ret - min_move) * 28)
        if rsi is not None and rsi >= 55:
            score += 5
        if adx is not None and adx >= 20:
            score += 4
    # PM VWAP reclaim (both directions) needs a crossover and EMA alignment.
    margin = _f(constraints.get("scalp_pm_vwap_margin_atr"), 0.15) * (atr or 0.0)
    if tech is None and side == "bullish" and price > vw + margin and prev_c <= vw_prev and e9 and e21 and e9 > e21 and (rsi is None or rsi >= 50):
        tech = "pm_vwap_reclaim"
        tag = "PM RECLAIM"
        trigger_name = "VWAP RECLAIM HIGH"
        logic = f"Afternoon VWAP reclaim above {vw:.2f} with EMA 9/21 bullish alignment."
        score = 64 + min(14, max(0.0, (price - vw) / max(atr or 1, 1)) * 8) + (5 if rsi is not None and rsi >= 55 else 0)
    if tech is None and side == "bearish" and price < vw - margin and prev_c >= vw_prev and e9 and e21 and e9 < e21 and (rsi is None or rsi <= 50):
        tech = "pm_vwap_reclaim"
        tag = "PM RECLAIM"
        trigger_name = "VWAP RECLAIM LOW"
        logic = f"Afternoon VWAP breakdown below {vw:.2f} with EMA 9/21 bearish alignment."
        score = 64 + min(14, max(0.0, (vw - price) / max(atr or 1, 1)) * 8) + (5 if rsi is not None and rsi <= 45 else 0)
    if tech is None:
        return None
    blocked = list(base_blocked)
    if atr is None or atr <= 0:
        blocked.append("ATR not available for the second-half stop.")
    score = int(max(0, min(94, round(score))))
    sl_pts = _f(constraints.get("scalp_pm_sl_points"), 40.0)
    tgt_pts = _f(constraints.get("scalp_pm_target_points"), 60.0)
    sign = 1 if side == "bullish" else -1
    spot_sl = spot_now - sign * (sl_pts / 0.55)
    name = "PM Momentum Drive" if tech == "pm_drive" else ("PM VWAP Reclaim" if side == "bullish" else "PM VWAP Breakdown")
    cand = _make_candidate(
        view, side, "scalp_pm", name, tag, logic, trigger_name, price, spot_sl,
        constraints, ctx, blocked, None,
        {"setup_style": "second_half", "technique": tech,
         "move_pct": round(ret, 3), "vwap": round(vw, 2),
         "target_points": tgt_pts, "sl_points": sl_pts},
    )
    cand["score"] = score
    _sync_quality(cand, score)
    cand["confluence"] = {**(cand.get("confluence") or {}), "score": score}
    cand["parts"] = {**(cand.get("parts") or {}),
        "technique": {"points": 8, "max": 10, "note": f"{name}: {logic}"},
        "session_time": {"points": 6, "max": 6, "note": "Second-half window (12:30–14:30 IST)."},
        "vwap": {"points": 6 if ((side == "bullish" and price > vw) or (side == "bearish" and price < vw)) else 2,
                  "max": 6, "note": f"Price {price:.1f} vs session VWAP {vw:.2f}."},
        "momentum": {"points": 5 if rsi is not None and ((side == "bullish" and rsi >= 50) or (side == "bearish" and rsi <= 50)) else 3,
                      "max": 5, "note": f"RSI {rsi:.1f}; ADX {adx:.1f}." if rsi is not None and adx is not None else "Momentum warm-up."},
    }
    return cand


def _ignition_candidate(view: dict[str, Any], side: str, constraints: dict[str, Any],
                        base_blocked: list[str], ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Early momentum ignition — shown ONLY as an advisory, never confirmed.

    The strict pullback checklist needs an established EMA trend (gap > 1.5),
    ADX > 20 and RSI 60/40. Strong reversal/expansion candles often start
    before those confirm (for example a rising 5m sequence while the EMA gap
    is still negative and ADX is 13–17). This detector surfaces that early
    shape with honest low confidence for manual judgment only; it is always
    marked blocked so it cannot enter the autonomous trade path.
    """
    if not constraints.get("scalp_ignition_enabled", True):
        return None
    bars = view["bars"]
    if not view.get("bar_complete", True):
        bars = bars[:-1]
    if len(bars) < 6:
        return None
    last = bars[-1]; prev = bars[-2]
    o, h, l, c = (float(last[k]) for k in ("o", "h", "l", "c"))
    rng = h - l
    body = abs(c - o)
    atr = _f(view.get("atr"))
    if rng <= 0 or atr <= 0:
        return None
    min_body = _f(constraints.get("scalp_ignition_min_body_pct"), 0.60)
    min_range = _f(constraints.get("scalp_ignition_min_range_atr"), 1.0) * atr
    if body / rng < min_body or rng < min_range:
        return None
    move_pct = (c / float(bars[-4]["c"]) - 1) * 100
    min_move = _f(constraints.get("scalp_ignition_min_move_pct"), 0.35)
    e9, e21 = _f(view.get("e9")), _f(view.get("e21"))
    rsi = view.get("rsi")
    vwap = _f(view.get("vwap"))
    if side == "bullish":
        if c <= o or c <= float(prev["h"]) or move_pct < min_move:
            return None
        if rsi is not None and rsi < 50:
            return None
        if e9 and e21 and e9 < e21 * 0.999 and (not vwap or c < vwap):
            return None
        trigger = float(prev["h"])
    else:
        if c >= o or c >= float(prev["l"]) or -move_pct < min_move:
            return None
        if rsi is not None and rsi > 50:
            return None
        if e9 and e21 and e9 > e21 * 1.001 and (not vwap or c > vwap):
            return None
        trigger = float(prev["l"])
    pat = _pattern_at(bars, len(bars) - 1, side)
    blocked = list(base_blocked)
    blocked.append("Advisory-only early ignition — trend/ADX checklist not confirmed; never auto-traded even if quality rises.")
    spot_now = _f(view.get("spot")) or c
    sl_pts = _f(constraints.get("scalp_ignition_sl_points"), 20.0)
    tgt_pts = _f(constraints.get("scalp_ignition_target_points"), 30.0)
    sign = 1 if side == "bullish" else -1
    spot_sl = spot_now - sign * (sl_pts / 0.55)
    cand = _make_candidate(
        view, side, "scalp_ignition",
        "Early Momentum Ignition (Advisory)",
        "IGNITE", "Strong body candle breaking the prior candle extreme with a 3-bar impulse before slow trend filters confirm.",
        "IGNITION BREAK", trigger, spot_sl, constraints, ctx, blocked, pat,
        {"setup_style": "ignition_advisory", "move_3bar_pct": round(move_pct, 3),
         "body_pct": round(body / rng * 100, 1), "target_points": tgt_pts, "sl_points": sl_pts},
    )
    score = 44 + min(10, max(0, abs(move_pct) - min_move) * 12)
    if pat:
        score += min(4, int(pat.get("strength", 0)))
    cand["score"] = int(max(35, min(58, round(score))))
    _sync_quality(cand, cand["score"])
    cand["confluence"] = {**(cand.get("confluence") or {}), "score": cand["score"]}
    cand["parts"] = {**(cand.get("parts") or {}),
        "ignition": {"points": 7, "max": 10, "note": f"3-bar move {move_pct:+.2f}%, body {body/rng*100:.0f}% of range, range {rng:.1f} pts."},
        "advisory": {"points": 2, "max": 4, "note": "Early shape before ADX/EMA confirmation; manual risk decision only."},
    }
    return cand


def _strategy_registry(constraints: dict[str, Any]):
    return [
        ("scalp_pullback", "9/21 EMA Pullback", _pullback_candidate, True, constraints.get("scalp_pullback_enabled", True)),
        ("scalp_breakout", "9/21 Breakout", _breakout_candidate, False, constraints.get("scalp_breakout_enabled", True)),
        ("scalp_orb30", "ORB 30m", _orb30_candidate, False, constraints.get("scalp_orb30_enabled", False)),
        ("scalp_h2", "20 EMA Second Pullback (H2/L2)", _h2_candidate, False, constraints.get("scalp_h2_enabled", False)),
        ("scalp_dip", "SANYAM Dip Reversal (Long)", _dip_reversal_candidate, True, constraints.get("scalp_dip_enabled", False)),
        ("scalp_drive", "SANYAM Afternoon Drive (Long)", _afternoon_drive_candidate, True, constraints.get("scalp_drive_enabled", False)),
        ("scalp_pm", "Second-Half Setup Finder", _second_half_candidate, True, constraints.get("scalp_pm_enabled", False)),
        ("scalp_ignition", "Early Momentum Ignition (Advisory)", _ignition_candidate, False, constraints.get("scalp_ignition_enabled", True)),
        ("scalp_orb", "ORB 15m", _orb_candidate, False, constraints.get("scalp_orb_enabled", False)),
        ("scalp_vwap", "VWAP Reclaim", _vwap_candidate, False, constraints.get("scalp_vwap_enabled", False)),
        ("scalp_midday_box", "Midday Range Breakout", _midday_box_candidate, False, constraints.get("scalp_midday_box_enabled", False)),
    ]


def evaluate_scalp_detailed(snap: dict[str, Any], constraints: dict[str, Any], daily_locked: bool = False,
                            daily_lock_reason: str | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Evaluate every enabled strategy on the current bar (OR-style parallel monitor).

    Returns (candidates, strategy_board). The board has one entry per enabled
    strategy with its state on this scan: ACTIVE / BLOCKED / IDLE. Strategies are
    re-evaluated every scan; no strategy is sticky, so the active call can move
    from A to B as soon as A stops qualifying and B becomes valid.
    """
    view = _view(snap, constraints)
    registry = _strategy_registry(constraints)
    floor = _f(constraints.get("min_confidence"), 62.0)
    if len(view["work"]) < 30:
        board = [
            {"strategy_id": sid, "name": name, "state": "IDLE", "score": 0,
             "reason": "warming up (needs 30 warmed bars)", "sides": []}
            for sid, name, fn, ns, enabled in registry if enabled
        ]
        return [], board
    chain = snap.get("option_chain") or {}
    base_blocked = _base_blocked(snap, view, constraints, daily_locked, daily_lock_reason)
    out: list[dict[str, Any]] = []
    sides = []
    if constraints.get("scalp_allow_long", True):
        sides.append("bullish")
    if constraints.get("scalp_allow_short", True):
        sides.append("bearish")
    per: dict[str, list[dict[str, Any]]] = {sid: [] for sid, *_ in registry}
    for side in sides:
        ctx = _context_for(side, view, constraints, chain)
        for sid, name, fn, needs_snap, enabled in registry:
            if not enabled:
                continue
            cand = fn(view, side, constraints, base_blocked, ctx, snap) if needs_snap else fn(view, side, constraints, base_blocked, ctx)
            if cand:
                out.append(cand)
                per[sid].append(cand)
    neutral_floor = _f(constraints.get("scalp_htf_neutral_min_score"), 0.0)
    if constraints.get("scalp_htf_filter") and view.get("htf_align") not in {"bullish", "bearish"} and neutral_floor > 0:
        for c in out:
            if c["score"] < neutral_floor and not c.get("blocked_reasons"):
                c["blocked_reasons"].append(
                    f"15m HTF neutral: needs score ≥ {neutral_floor:.0f} (now {c['score']})."
                )
    out.sort(key=lambda c: (c.get("raw_score", c["score"]), c["score"]), reverse=True)
    advisory_floor = _f(constraints.get("advisory_min_confidence"), 35.0)
    show_advisory = bool(constraints.get("show_advisory_calls", True))
    board: list[dict[str, Any]] = []
    for sid, name, fn, needs_snap, enabled in registry:
        if not enabled:
            continue
        cands = per.get(sid) or []
        if not cands:
            formation = (
                _pullback_formation(view, constraints, base_blocked)
                if sid == "scalp_pullback" else None
            )
            if formation and formation.get("formed", 0) > 0:
                state = "FORMING"
                reason = (
                    f"Forming {formation['formed']}/{formation['total']} · "
                    f"{formation['missing_stage']}: {formation['missing']}"
                )
            else:
                state = "IDLE"
                reason = "no pattern on this bar"
            row: dict[str, Any] = {
                "strategy_id": sid, "name": name, "state": state, "score": 0,
                "reason": reason, "sides": [],
            }
            if formation:
                row["formation"] = formation
                if state == "FORMING":
                    row["side"] = formation.get("side")
                    row["sides"] = [formation.get("side")] if formation.get("side") else []
                    if formation.get("trigger"):
                        row["trigger"] = formation["trigger"]
            board.append(row)
            continue
        best = max(cands, key=lambda c: (c.get("raw_score", c["score"]), c["score"]))
        formation = (
            _pullback_formation(view, constraints, base_blocked, prefer_side=best.get("side"))
            if sid == "scalp_pullback" else None
        )
        blocked = best.get("blocked_reasons") or []
        if not blocked and best["score"] >= floor:
            state, reason = "ACTIVE", "setup valid"
        elif show_advisory and best["score"] >= advisory_floor:
            state = "ADVISORY"
            reason = blocked[0] if blocked else f"score {best['score']} below {floor:.0f} — advisory only"
        elif blocked:
            state, reason = "BLOCKED", blocked[0]
        else:
            state, reason = "BLOCKED", f"score {best['score']} below {floor:.0f}"
        board_quality = best.get("quality_score", best.get("raw_score", best["score"]))
        board_tier = best.get("quality_tier") or (best.get("confluence") or {}).get("tier")
        board_auto_ok = False
        if state in {"ADVISORY", "ACTIVE"}:
            board_auto_ok, _ = quality_auto_eligibility(
                board_quality, board_tier,
                setup_id=best.get("setup_id"),
                setup_extra=best.get("extra") if isinstance(best.get("extra"), dict) else None,
                min_quality=_f(constraints.get("advisory_auto_min_quality"), DEFAULT_ADVISORY_AUTO_MIN_QUALITY),
                label="Confirmed setup" if state == "ACTIVE" else "Advisory",
            )
        board_row = {
            "strategy_id": sid, "name": name, "state": state,
            "side": best["side"], "score": best["score"], "reason": reason,
            "raw_score": best.get("raw_score", best["score"]),
            "quality_score": board_quality,
            "quality_tier": board_tier,
            "quality_passed": best.get("quality_passed"),
            "quality_total": best.get("quality_total"),
            "high_quality_advisory": bool(state == "ADVISORY" and best.get("high_quality")),
            "advisory_auto_eligible": bool(state == "ADVISORY" and board_auto_ok),
            "auto_eligible": bool(state in {"ACTIVE", "ADVISORY"} and board_auto_ok),
            "setup_name": best["name"], "setup_id": best["setup_id"],
            "trigger": best.get("trigger_level"), "sides": sorted({c["side"] for c in cands}),
        }
        if formation:
            board_row["formation"] = formation
        board.append(board_row)
    return out, board


def evaluate_scalp(snap: dict[str, Any], constraints: dict[str, Any], daily_locked: bool = False,
                   daily_lock_reason: str | None = None) -> list[dict[str, Any]]:
    return evaluate_scalp_detailed(snap, constraints, daily_locked, daily_lock_reason)[0]


def scalp_context(snap: dict[str, Any], constraints: dict[str, Any]) -> dict[str, Any]:
    view = _view(snap, constraints)
    chain = snap.get("option_chain") or {}
    bull = _context_for("bullish", view, constraints, chain)
    bear = _context_for("bearish", view, constraints, chain)
    sep = _f(constraints.get("scalp_ema_sep_min"), 1.5)
    gap = _f(view["ema_gap"])
    if gap >= sep:
        ctx = bull
    elif gap <= -sep:
        ctx = bear
    else:
        ctx = bull if bull["score"] >= bear["score"] else bear
    ctx = dict(ctx)
    ctx["bias"] = ctx.get("bias") or "bearish"
    ctx["market_scan"] = True
    other = bear if ctx["bias"] == "bullish" else bull
    ctx["alternate"] = {
        "bias": "bearish" if ctx["bias"] == "bullish" else "bullish",
        "score": other["score"], "tier": other["tier"],
        "passed": other["passed"], "total": other["total"],
    }
    return ctx


# ---------------------------------------------------------------------------
# Contract selection (ATM / 1-strike ITM, delta 0.50-0.65, point-based SL/TP)
# ---------------------------------------------------------------------------
def choose_scalp_contract(snap: dict[str, Any], setup: dict[str, Any], constraints: dict[str, Any]) -> dict[str, Any] | None:
    chain = snap.get("option_chain") or {}
    if not chain.get("available"):
        return None
    spot = _f((snap.get("spot") or {}).get("price"))
    atm = _f(chain.get("atm") or round(spot / 50) * 50)
    option_type = setup["option_type"]
    cands = premium_candidates(chain, spot, option_type, atm, 4, as_of=(snap.get("meta") or {}).get("trading_date"))
    extra = setup.get("extra") or {}
    min_delta = _f(constraints.get("scalp_min_delta"), 0.50)
    max_delta = _f(constraints.get("scalp_max_delta"), 0.65)
    itm_max_delta = max(max_delta, _f(constraints.get("scalp_itm_max_delta"), 0.85))
    itm_min_conf = _f(constraints.get("scalp_itm_min_confidence"), 60.0)
    setup_score = int(min(96, round(_f(setup.get("score"), 0.0))))
    require_itm = setup_score >= itm_min_conf
    target_points = _f(extra.get("target_points"), _f(constraints.get("scalp_target_points"), 17.0))
    sl_cap = _f(extra.get("sl_points"), _f(constraints.get("scalp_sl_points"), 9.0))
    max_lots = int(constraints.get("scalp_max_lots") or 1)
    budget = _f(constraints.get("budget"), 20000.0)
    max_loss = _f(constraints.get("max_loss_per_trade"), 1500.0)
    small_mode = bool(constraints.get("small_target_enabled"))
    st_net_profit = _f(constraints.get("small_target_net_profit"), 350.0)
    st_max_loss = _f(constraints.get("small_target_max_loss"), 100.0)
    st_spread_ratio = _f(constraints.get("small_target_max_spread_ratio"), 0.6)
    st_min_stop = _f(constraints.get("small_target_min_stop_points"), 0.10)
    spot_sl = _f((setup.get("extra") or {}).get("spot_sl"), 0.0)
    session = snap.get("session") or {}
    now_hm = _hm(session.get("ist_time"))
    expiry_itm_after = _hm(constraints.get("scalp_expiry_itm_after") or "13:00")
    expiry_afternoon = bool(session.get("is_expiry_day") and now_hm is not None and expiry_itm_after is not None and now_hm >= expiry_itm_after)

    evaluated = []
    for c in cands:
        strike = _f(c.get("strike"))
        entry = _f(c.get("ask") or c.get("premium"))
        if entry <= 0:
            continue
        delta = abs(_f(c.get("delta")))
        # Correct moneyness relative to spot (premium_candidates labels only by offset).
        if option_type == "CE":
            true_itin = strike < spot
            offset_in = (atm - strike) / 50.0
        else:
            true_itin = strike > spot
            offset_in = (strike - atm) / 50.0
        is_atm = abs(strike - atm) < 1.0
        one_itm = offset_in == 1.0
        c = {**c, "moneyness": "ATM" if is_atm else ("ITM" if true_itin else "OTM")}
        reject = None
        one_strike_itm = bool(one_itm and true_itin)
        any_itm = bool(true_itin and offset_in >= 1.0)
        must_itm = require_itm or expiry_afternoon
        if not (is_atm or one_itm or (must_itm and any_itm)):
            reject = "not ATM or ITM"
        elif must_itm and not any_itm:
            if require_itm:
                reject = f"confidence {setup_score} ≥ {itm_min_conf:.0f} requires an ITM strike"
            else:
                reject = "expiry-day afternoon: use ITM"
        elif not (min_delta <= delta <= (itm_max_delta if any_itm else max_delta)):
            cap = itm_max_delta if any_itm else max_delta
            reject = f"delta {delta:.2f} outside {min_delta:.2f}–{cap:.2f}"
        elif entry < _f(constraints.get("min_premium"), 55.0):
            reject = "premium below minimum filter"
        if reject:
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": reject})
            continue
        structural_pts = abs(spot - spot_sl) * delta if spot_sl else sl_cap
        sl_points = min(sl_cap, max(5.0, structural_pts), max(entry - 0.5, 1.0))
        spread_pts = max(_f(c.get("ask")) - _f(c.get("bid")), 0.0) if small_mode else None
        if small_mode:
            sizing = size_small_target_position(
                entry, st_net_profit, min(max_loss, st_max_loss), budget, max_lots, NIFTY_LOT_SIZE,
                max_spread_ratio=st_spread_ratio, spread_points=spread_pts,
            )
            if sizing.get("ok"):
                sl_points = _f(sizing.get("sl_points"), 0.0)
                stop_room = max(entry - _f(sizing.get("sl_premium")), 0.0)
                if stop_room < st_min_stop:
                    sizing = {
                        **sizing, "ok": False, "lots": 0, "quantity": 0,
                        "reason": (
                            f"Small-target stop room {stop_room:.2f} pts below minimum {st_min_stop:.2f} pts; "
                            "not enough room after charges/slippage."
                        ),
                    }
        else:
            sizing = size_scalp_position(entry, target_points, sl_points, budget, max_loss, max_lots, NIFTY_LOT_SIZE)
        if not sizing.get("ok"):
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": sizing.get("reason")})
            continue
        friction = charge_gate(entry, sizing["quantity"])
        if friction.get("severity") == "fail":
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": friction.get("reason")})
            continue
        if _f(c.get("spread_pct")) > _f(constraints.get("max_spread_pct"), 1.5):
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": f"spread {c.get('spread_pct')}% above gate"})
            continue
        exp_chk = expiry_gate(session, entry, strike, spot, option_type)
        if not exp_chk.get("ok"):
            evaluated.append({**c, "premium": entry, "ask": entry, "reject": exp_chk.get("reason")})
            continue
        net_target = _f(sizing["target"].get("net_profit"))
        net_sl = _f(sizing.get("sl_loss_net"))
        rr = net_target / max(net_sl, 1.0)
        score = 100 - abs(delta - 0.55) * 150 - (15 if expiry_afternoon and not true_itin else 0)
        if any_itm and require_itm:
            score += 12
        elif any_itm:
            score += 3
        if any_itm and offset_in > 1.0:
            score -= min(6.0, 2.5 * (offset_in - 1.0))  # prefer nearest qualifying ITM
        evaluated.append({
            **c, "entry": round(entry, 2), "premium": entry, "ask": entry,
            "sl_info": {
                "sl_points": round(sl_points, 2), "sl_premium": sizing["sl_premium"],
                "source": "small_target_net_loss" if small_mode else ("structure" if structural_pts <= sl_cap else "scalp_cap"),
            },
            "sizing": sizing, "friction": friction, "expiry_check": exp_chk,
            "fair_rr": round(rr, 2), "net_target": net_target, "net_sl": net_sl,
            "score": round(score, 2), "reject": None,
        })
    valid = [e for e in evaluated if not e.get("reject")]
    if not valid:
        reasons = [e.get("reject") for e in evaluated if e.get("reject")]
        return {"error": "No strike passes the scalping strike/delta/budget gates.",
                "detail": reasons[:4], "evaluated": evaluated[:7]}
    valid.sort(key=lambda e: e["score"], reverse=True)
    best = valid[0]
    entry = best["entry"]
    sizing = best["sizing"]
    target = sizing["target"]
    sl = sizing["sl_premium"]
    if small_mode:
        st_meta = sizing.get("small_target") or {}
        charges = round_trip_charges(
            _f(st_meta.get("entry_fill_est"), entry),
            _f(st_meta.get("target_fill_est"), target["exit_premium"]),
            sizing["quantity"],
        )
    else:
        charges = round_trip_charges(entry, target["exit_premium"], sizing["quantity"])
    deployed = entry * sizing["quantity"]
    net = target["net_profit"]
    contract_label = f"NIFTY {chain.get('expiry') or (snap.get('expiry') or {}).get('date') or ''} {int(best['strike'])} {option_type}".strip()
    return {
        "symbol": "NIFTY",
        "expiry": chain.get("expiry") or (snap.get("expiry") or {}).get("date"),
        "strike": best["strike"],
        "option_type": option_type,
        "contract_label": contract_label,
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
            "premium": sl,
            "points": round(entry - sl, 2),
            "pct": round((entry - sl) / entry * 100, 2) if entry else 0.0,
            "source": best["sl_info"]["source"],
            "note": (
                (
                    f"Small-target stop: net loss capped at ₹{sizing.get('sl_loss_net', 0):.0f} after charges "
                    f"and two-tick slippage ({sizing.get('sl_points', 0):.2f} premium points from signal entry)."
                ) if small_mode else (
                    f"Scalp stop capped at ₹{sizing['sl_points']:.0f} premium points (document: ₹8–10, strictly capped)."
                    if best["sl_info"]["source"] == "scalp_cap" else
                    f"Structural stop beyond the 21 EMA / swing (₹{sizing['sl_points']:.1f} points, inside the ₹8–10 cap)."
                )
            ),
        },
        "fair_rr": best.get("fair_rr"),
        "target": {
            "premium": target["exit_premium"],
            "points": target["points"],
            "gross_pct": target["gross_pct"],
            "net_pct": target["net_pct"],
            "gross_profit": target["gross_profit"],
            "net_profit": target["net_profit"],
            "charges": charges,
            "requested_target_points": target_points,
            "requested_net_profit": target.get("requested_net"),
            "target_rr": None,
            "note": (
                target.get("note") if small_mode else
                f"Scalp target +₹{target_points:.0f} premium points; full exit (one lot => no partial)."
            ),
            "runner": None,
        },
        "friction": best["friction"],
        "expiry_check": best["expiry_check"],
        "small_target": (
            {**sizing.get("small_target", {}), "enabled": True}
            if small_mode else {"enabled": False}
        ),
        "scalp": {
            "target_points": target_points, "sl_cap_points": sl_cap,
            "expiry_itm_afternoon": expiry_afternoon,
            "confidence_at_selection": setup_score,
            "itm_min_confidence": itm_min_conf,
            "itm_required": bool(require_itm),
            "itm_max_delta": itm_max_delta,
            "small_target_enabled": small_mode,
        },
        "evaluated_strikes": [
            {k: e.get(k) for k in ("strike", "premium", "delta", "moneyness", "spread_pct", "reject")}
            for e in evaluated
        ],
    }


# ---------------------------------------------------------------------------
# Hypotheses for WAIT / BUY
# ---------------------------------------------------------------------------
def _scalp_hypothesis(snap: dict[str, Any], view: dict[str, Any], ctx: dict[str, Any],
                      best: dict[str, Any] | None, constraints: dict[str, Any],
                      contract: dict[str, Any] | None = None) -> dict[str, Any]:
    side = (best or {}).get("side") or ctx.get("bias") or "bearish"
    option = _SIDE_OPTION.get(side, "CE")
    tf = view["tf"]
    target_points = _f(constraints.get("scalp_target_points"), 17.0)
    sl_points = _f(constraints.get("scalp_sl_points"), 9.0)
    st_contract = (contract or {}).get("small_target") if isinstance(contract, dict) else None
    small_contract = bool(st_contract and st_contract.get("enabled"))
    if small_contract:
        target_points = _f((contract.get("target") or {}).get("points"), target_points)
        sl_points = _f((contract.get("stop_loss") or {}).get("points"), sl_points)
    small_mode = bool(constraints.get("small_target_enabled"))
    e9 = view["e9"]; e21 = view["e21"]; vwap = view["vwap"]
    adx_now = view["adx"]; rsi_now = view["rsi"]; atr_now = view["atr"]
    sign = 1 if side == "bullish" else -1
    spot = view["spot"]
    ref_price = e9 if e9 is not None else spot
    target_spot = ref_price + sign * (target_points / max(_f(constraints.get("scalp_delta_target"), 0.55), 0.1))
    pm_only = (
        bool(constraints.get("scalp_pm_enabled"))
        and not bool(constraints.get("scalp_pullback_enabled"))
        and not bool(constraints.get("scalp_breakout_enabled"))
        and not bool(constraints.get("scalp_dip_enabled"))
        and not bool(constraints.get("scalp_drive_enabled"))
    )
    if pm_only:
        now_hm = _hm((snap.get("session") or {}).get("ist_time"))
        start_hm = _hm(constraints.get("scalp_pm_entry_start") or "12:30")
        end_hm = _hm(constraints.get("scalp_pm_entry_end") or "14:30")
        in_window = now_hm is not None and start_hm is not None and end_hm is not None and start_hm <= now_hm <= end_hm
        now_txt = view["window"]["now"] or "—"
        if not in_window:
            headline = (
                f"Second-Half Setup Finder is resting until 12:30–14:30 IST (now {now_txt}). "
                "It only looks for PM Momentum Drive or PM VWAP Reclaim/Breakdown in the afternoon; it does not use the morning pullback rules."
            )
        else:
            headline = (
                f"Second-Half Setup Finder: no qualifying PM setup yet on {tf}. "
                f"EMA gap {view['ema_gap']:+.1f} pts, ADX {adx_now if adx_now is not None else 'n/a'}, "
                f"RSI {rsi_now if rsi_now is not None else 'n/a'}, ATR {atr_now if atr_now is not None else 'n/a'}."
            )
        pm_target = _f(constraints.get("scalp_pm_target_points"), 60.0)
        pm_sl = _f(constraints.get("scalp_pm_sl_points"), 40.0)
        pm_needs = [
            f"PM Momentum Drive: 30m move ≥ {_f(constraints.get('scalp_pm_min_move_pct'), 0.4):.2f}% with price on the VWAP side (long expansion only).",
            "PM VWAP Reclaim: completed 5m close back through session VWAP with 9/21 EMA alignment and RSI on the correct side of 50.",
            "Entry window: 12:30–14:30 IST only. No morning trading from this profile.",
            f"Contract: ATM or 1-strike ITM, target +₹{pm_target:.0f}, stop −₹{pm_sl:.0f} premium points; time exit at max hold.",
        ]
        out = {
            "state": "waiting" if not best else "blocked",
            "direction": side,
            "headline": headline,
            "trigger": None,
            "target": None,
            "spot": round(spot, 2),
            "timeframe": tf,
            "needs": pm_needs,
            "success_path": [
                f"Entry: ATM/1-ITM {option} on the completed 5m trigger; stop −₹{pm_sl:.0f}, target +₹{pm_target:.0f} premium points.",
                "If you take it, prefer manual paper entry only after confirming the afternoon VWAP/EMA structure.",
            ],
            "invalidation": "A close back through VWAP/EMA against the PM setup or loss of the 30m impulse invalidates the afternoon idea — stand aside.",
        }
        return out
    needs = [
        f"{tf} EMA 9/21 aligned for {side} with a widening gap (now gap {view['ema_gap']:+.1f} pts).",
        f"Price {'above' if side == 'bullish' else 'below'} VWAP (now {view['vwap_price']:.1f} vs {view['vwap']:.1f}; {view['vwap_source']}).",
        f"ADX ≥ {_f(constraints.get('scalp_min_adx'), 20):.0f} and rising (now {adx_now:.1f})." if adx_now is not None else "ADX warming up (needs ~30 candles).",
        f"RSI {'≥' if side == 'bullish' else '≤'} {_f(constraints.get('scalp_rsi_bull'), 60) if side == 'bullish' else _f(constraints.get('scalp_rsi_bear'), 40):.0f} (now {rsi_now:.1f})." if rsi_now is not None else "RSI warming up.",
        f"ATR ≥ {_f(constraints.get('scalp_min_atr'), 12):.0f} (now {atr_now:.1f})." if atr_now is not None else "ATR warming up.",
        f"Window: enter only {', '.join(f'{w[0]}–{w[1]}' for w in (view['window'].get('windows') or []) if isinstance(w, (list, tuple)) and len(w) >= 2)} IST (now {view['window']['now']}).",
        "Trigger: pullback to the 9 EMA (or 9–21 zone) + rejection candle, then enter on the break of that candle's high/low; or a tight 3–6 candle consolidation break with volume.",
        (
            f"Small-target contract: net target ₹{_f(constraints.get('small_target_net_profit'), 350):.0f} "
            f"and max net loss ₹{_f(constraints.get('small_target_max_loss'), 100):.0f} after charges and slippage; "
            "spread must stay tight enough for the stop room."
            if small_mode else
            f"Contract: ATM or 1-strike ITM {option}, delta 0.50–0.65; target +₹{target_points:.0f}, stop −₹{sl_points:.0f} premium points."
        ),
    ]
    success = [
        f"Entry: ATM/1-ITM {option} near {ref_price:.1f} spot; stop ₹{sl_points:.0f} premium points beyond the 21 EMA / swing.",
        f"Target: +₹{target_points:.0f} premium points (~{target_points / 0.55:.0f} spot points at 0.55 delta).",
        "Full exit at target for 1 lot; if holding more lots, trail the remainder with the 9 EMA on spot.",
    ]
    if best:
        trig = best.get("trigger_level") or {}
        headline = (
            f"Best scalp card ({best.get('name')}) is blocked. "
            f"{'; '.join((best.get('blocked_reasons') or [])[:2]) or 'Waiting for the trigger.'}"
        )
        trigger = {
            "name": str(trig.get("name") or "TRIGGER"),
            "price": round(_f(trig.get("price"), ref_price), 2),
            "distance_points": round(abs(spot - _f(trig.get("price"), ref_price)), 2),
            "distance_pct": round(abs(spot - _f(trig.get("price"), ref_price)) / spot * 100, 2) if spot else 0.0,
            "condition": "Break of the rejection candle / consolidation edge with the trend filters aligned.",
        }
        state = "blocked"
    else:
        headline = (
            f"No scalp setup armed on {tf}. "
            f"EMA gap {view['ema_gap']:+.1f} pts, ADX {adx_now if adx_now is not None else 'n/a'}, "
            f"RSI {rsi_now if rsi_now is not None else 'n/a'}, ATR {atr_now if atr_now is not None else 'n/a'}. "
            "Wait for the 9/21 alignment, ADX > 20, a 9 EMA pullback and a rejection candle."
        )
        trigger = {
            "name": "9 EMA pullback",
            "price": round(ref_price, 2),
            "distance_points": round(abs(spot - ref_price), 2),
            "distance_pct": round(abs(spot - ref_price) / spot * 100, 2) if spot else 0.0,
            "condition": "Pullback to the 9 EMA + rejection candle, entry on the break of its high/low.",
        }
        state = "waiting"
    invalidation = (
        f"5m close back below the 9/21 EMA and VWAP, ADX below 20, or the rejection candle extreme lost — stand aside."
        if side == "bullish" else
        f"5m close back above the 9/21 EMA and VWAP, ADX below 20, or the rejection candle extreme reclaimed — stand aside."
    )
    out: dict[str, Any] = {
        "state": "actionable" if contract else state,
        "direction": side,
        "headline": headline,
        "trigger": trigger,
        "target": {"name": "T1", "price": round(target_spot, 2)},
        "spot": round(spot, 2),
        "timeframe": tf,
        "needs": needs,
        "success_path": success,
        "invalidation": invalidation,
    }
    if contract:
        if small_contract:
            out["success_path"] = [
                f"Entry: ₹{_f(contract.get('premium')):.2f} ({contract.get('strike')} {contract.get('option_type')}, delta {_f(contract.get('delta')):.2f}).",
                f"Stop: ₹{_f((contract.get('stop_loss') or {}).get('premium')):.2f} — net max loss ₹{_f(st_contract.get('max_loss_net')):.0f} after charges and slippage; target ₹{_f((contract.get('target') or {}).get('premium')):.2f} — net +₹{_f(st_contract.get('net_profit')):.0f}.",
                "Small-target mode exits the full quantity at target or net-loss stop; no partial exits.",
            ]
        else:
            out["success_path"] = [
                f"Entry: ₹{_f(contract.get('premium')):.2f} ({contract.get('strike')} {contract.get('option_type')}, delta {_f(contract.get('delta')):.2f}).",
                f"Stop: ₹{_f((contract.get('stop_loss') or {}).get('premium')):.2f} (−₹{sl_points:.0f} points); target ₹{_f((contract.get('target') or {}).get('premium')):.2f} (+₹{target_points:.0f} points).",
                f"Exit full quantity at target (1 lot = 65 qty). Trail only a multi-lot remainder with the 9 EMA on spot.",
            ]
    return out


def _entry_window(session: dict[str, Any]) -> dict[str, str]:
    now = datetime.now(IST)
    try:
        hh, mm = [int(x) for x in str(session.get("ist_time") or "").split(":")[:2]]
        start = now.replace(hour=hh, minute=(mm // 5) * 5, second=0, microsecond=0)
    except Exception:
        start = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
    end = start + timedelta(minutes=15)
    return {"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")}


def generate_scalp_signal(
    snap: dict[str, Any],
    constraints: dict[str, Any],
    daily_locked: bool = False,
    daily_lock_reason: str | None = None,
) -> dict[str, Any]:
    """Full scalp decision response (same shape as the legacy pivot engine)."""
    session_now = snap.get("session") or {}
    simulated = bool((snap.get("meta") or {}).get("simulated"))
    if session_now.get("is_trading_day") and not session_now.get("market_open") and not simulated:
        phase = str(session_now.get("phase") or "")
        reason = (
            "Pre-open: wait for the 09:15 regular session; the first scalp window starts at 09:25."
            if phase.startswith("pre_open") else
            "Regular market is closed; no new live entries."
        )
        view = _view(snap, constraints)
        ctx = scalp_context(snap, constraints)
        _, pre_board = evaluate_scalp_detailed(snap, constraints)
        return {
            "action": "NO_TRADE", "direction": None, "setup": None, "contract": None,
            "confidence": 0, "confidence_kind": "preopen", "candidates": [],
            "strategy_board": pre_board, "active_strategy": None,
            "confirmed": False, "call_tier": "no_trade", "confidence_level": "NONE",
            "bar_complete": view.get("bar_complete", True),
            "context": ctx, "confluence": {"score": ctx["score"], "tier": ctx["tier"], "passed": ctx["passed"], "total": ctx["total"], "failed": ctx["failed"]},
            "no_trade_reasons": [reason],
            "warnings": ["Scalp entries start at 09:25 IST and run 09:25–11:15 and 13:30–15:20."],
            "constraints": constraints, "generated_at": datetime.now(IST).isoformat(),
            "event_risk": snap.get("event_risk") or {},
            "entry_window": _entry_window(session_now),
            "hypothesis": _scalp_hypothesis(snap, view, ctx, None, constraints),
        }

    view = _view(snap, constraints)
    candidates, board = evaluate_scalp_detailed(snap, constraints, daily_locked, daily_lock_reason)
    floor = _f(constraints.get("min_confidence"), 62.0)
    advisory_floor = _f(constraints.get("advisory_min_confidence"), 35.0)
    show_advisory = bool(constraints.get("show_advisory_calls", True))
    global_blocked = _base_blocked(snap, view, constraints, daily_locked, daily_lock_reason)

    def passes(c: dict[str, Any]) -> bool:
        return not c["blocked_reasons"] and c["score"] >= floor

    confirmed_pool = [c for c in candidates if passes(c)]
    advisory_pool: list[dict[str, Any]] = []
    if not confirmed_pool and show_advisory and not global_blocked:
        advisory_pool = [c for c in candidates if c["score"] >= advisory_floor]
    is_confirmed = bool(confirmed_pool)
    pool = confirmed_pool if is_confirmed else advisory_pool
    best = pool[0] if pool else None
    event_risk = snap.get("event_risk") or {}
    no_trade_reasons: list[str] = []
    warnings: list[str] = []

    if not best:
        if not candidates:
            pm_only = (
                bool(constraints.get("scalp_pm_enabled"))
                and not bool(constraints.get("scalp_pullback_enabled"))
                and not bool(constraints.get("scalp_breakout_enabled"))
                and not bool(constraints.get("scalp_dip_enabled"))
                and not bool(constraints.get("scalp_drive_enabled"))
            )
            if pm_only:
                now_hm = _hm((snap.get("session") or {}).get("ist_time"))
                sh = _hm(constraints.get("scalp_pm_entry_start") or "12:30")
                eh = _hm(constraints.get("scalp_pm_entry_end") or "14:30")
                if now_hm is not None and sh is not None and eh is not None and sh <= now_hm <= eh:
                    no_trade_reasons.append(
                        "Second-Half Setup Finder: waiting for a PM Momentum Drive (30m expansion ≥ threshold above VWAP) or PM VWAP Reclaim/Breakdown on a completed 5m bar."
                    )
                else:
                    no_trade_reasons.append(
                        f"Second-Half Setup Finder is off until {constraints.get('scalp_pm_entry_start') or '12:30'}–{constraints.get('scalp_pm_entry_end') or '14:30'} IST (now {view['window']['now'] or '—'})."
                    )
            else:
                tf_now = view["tf"]
                enabled_names = [name for sid, name, fn, ns, en in _strategy_registry(constraints) if en]
                sep_now = _f(constraints.get("scalp_ema_sep_min"), 1.5)
                adx_min_now = _f(constraints.get("scalp_min_adx"), 20.0)
                rsi_b_now = _f(constraints.get("scalp_rsi_bull"), 60.0)
                rsi_s_now = _f(constraints.get("scalp_rsi_bear"), 40.0)
                atr_min_now = _f(constraints.get("scalp_min_atr"), 12.0)
                no_trade_reasons.append(
                    f"No setup pattern on the completed {tf_now} bar across {len(enabled_names)} enabled "
                    f"strategies ({', '.join(enabled_names)}). Filters: EMA gap ≥ {sep_now:.1f}, "
                    f"ADX ≥ {adx_min_now:.0f}, RSI {rsi_b_now:.0f}/{rsi_s_now:.0f}, ATR ≥ {atr_min_now:.0f}."
                )
                for b in board:
                    fm = b.get("formation")
                    if b.get("state") != "FORMING" or not fm:
                        continue
                    side_txt = "CE" if fm.get("side") == "bullish" else "PE"
                    no_trade_reasons.append(
                        f"{b.get('name')} ({side_txt}) forming {fm.get('formed')}/{fm.get('total')}: "
                        f"{fm.get('missing_stage')} — {fm.get('missing')}"
                    )
        for c in candidates[:4]:
            if c["blocked_reasons"]:
                no_trade_reasons.append(f"{c['name']} ({c['timeframe']}): {c['blocked_reasons'][0]}")
            elif c["score"] < floor:
                no_trade_reasons.append(f"{c['name']} scored {c['score']}/100, below the {floor:.0f} entry threshold.")
        if daily_locked:
            no_trade_reasons.append(daily_lock_reason or "Daily trading lock is active.")
        if not no_trade_reasons:
            no_trade_reasons.append("Window open but no clean scalp trigger yet; wait for the rejection/break candle.")
        win_txt = ", ".join(f"{w[0]}–{w[1]}" for w in (view["window"].get("windows") or []) if isinstance(w, (list, tuple)) and len(w) >= 2)
        warnings.extend([
            "Capital preservation is a position: WAIT is a valid decision.",
            f"Scalp entry windows: {win_txt or 'configured windows'} IST; skip flat/tight markets.",
        ])
        best_candidate = candidates[0] if candidates else None
        ctx = (best_candidate.get("context") if best_candidate else None) or scalp_context(snap, constraints)
        ctx = dict(ctx)
        ctx["bias"] = ctx.get("bias") or (best_candidate or {}).get("side")
        confluence = (best_candidate.get("confluence") if best_candidate else None) or {
            "score": ctx.get("score"), "tier": ctx.get("tier"), "passed": ctx.get("passed"),
            "total": ctx.get("total"), "failed": ctx.get("failed"),
        }
        confidence = int(max([c["score"] for c in candidates], default=ctx.get("score") or 0))
        return {
            "action": "NO_TRADE", "direction": None, "setup": None, "contract": None,
            "confidence": confidence,
            "confidence_kind": "setup_wait" if best_candidate else "readiness",
            "strategy_board": board, "active_strategy": None,
            "bar_complete": view.get("bar_complete", True),
            "candidates": candidates, "context": ctx, "confluence": confluence,
            "hypothesis": _scalp_hypothesis(snap, view, ctx, best_candidate, constraints),
            "no_trade_reasons": no_trade_reasons, "warnings": warnings,
            "constraints": constraints, "generated_at": datetime.now(IST).isoformat(),
            "event_risk": event_risk, "entry_window": _entry_window(session_now),
        }

    contract = None
    contract_errors: list[str] = []
    chosen = best
    for cand in pool:
        ctry = choose_scalp_contract(snap, cand, constraints)
        if ctry and not ctry.get("error"):
            chosen, contract = cand, ctry
            break
        contract_errors.append(f"{cand['name']}: {(ctry or {}).get('error') or 'no strike'}")
    best = chosen
    if not contract:
        reasons = [
            "No strike passes the scalping strike/delta/budget gates for any armed strategy.",
            *contract_errors[:3],
            f"Top scalp setup: {best['name']} scored {best['score']}/100.",
        ]
        ctx = best.get("context") or scalp_context(snap, constraints)
        return {
            "action": "NO_TRADE", "direction": best["side"], "setup": best, "contract": None,
            "confidence": int(best["score"]), "confidence_kind": "setup_wait",
            "raw_score": int(best.get("quality_score") if best.get("quality_score") is not None else best.get("raw_score", best["score"])),
            "quality_score": int(best.get("quality_score") if best.get("quality_score") is not None else best.get("raw_score", best["score"])),
            "quality_tier": best.get("quality_tier") or (best.get("confluence") or {}).get("tier"),
            "quality_passed": best.get("quality_passed"),
            "quality_total": best.get("quality_total"),
            "high_quality_advisory": False,
            "strategy_board": board, "active_strategy": None,
            "bar_complete": view.get("bar_complete", True),
            "candidates": candidates, "context": ctx, "confluence": best.get("confluence"),
            "hypothesis": _scalp_hypothesis(snap, view, ctx, best, constraints),
            "no_trade_reasons": reasons, "warnings": ["The setup is valid but no ATM/1-ITM strike passes the delta/budget/charge gates."],
            "constraints": constraints, "generated_at": datetime.now(IST).isoformat(),
            "event_risk": event_risk, "entry_window": _entry_window(session_now),
        }

    entry = contract["premium"]
    entry_low = round(max(entry * 0.985, 0.05), 2)
    entry_high = round(entry * 1.012, 2)
    trigger = best["trigger_level"]
    validity = (
        f"Valid while spot holds above {trigger['price']:.2f} and the 9/21 EMA structure remains bullish."
        if best["side"] == "bullish" else
        f"Valid while spot holds below {trigger['price']:.2f} and the 9/21 EMA structure remains bearish."
    )
    rationale = [
        f"SETUP: {best['name']} on {best['timeframe']} — {best['logic']}",
        f"TREND: {best['parts']['trend']['note']} {best['parts']['level']['note']}",
        f"MOMENTUM: {best['parts']['momentum']['note']} {best['parts']['flow']['note']}",
    ]
    confidence = int(min(96, best["score"]))
    if _f(contract.get("spread_pct")) > 1.2:
        confidence = max(0, confidence - 2)
    quality_score = int(best.get("quality_score") if best.get("quality_score") is not None else best.get("raw_score", confidence))
    clq = best.get("confluence") or {}
    quality_tier = best.get("quality_tier") or clq.get("tier")
    quality_passed = int(best.get("quality_passed") if best.get("quality_passed") is not None else (clq.get("passed") or 0))
    quality_total = int(best.get("quality_total") if best.get("quality_total") is not None else (clq.get("total") or 0))
    hq_min = _f(constraints.get("advisory_high_quality_min"), 80.0)
    high_quality_advisory = bool(
        not is_confirmed and (quality_score >= hq_min or (quality_tier == "A" and quality_passed >= 7))
    )
    auto_min = _f(constraints.get("advisory_auto_min_quality"), DEFAULT_ADVISORY_AUTO_MIN_QUALITY)
    if is_confirmed:
        auto_ok, auto_reason = quality_auto_eligibility(
            quality_score, quality_tier,
            setup_id=best.get("setup_id"),
            setup_extra=best.get("extra") if isinstance(best.get("extra"), dict) else None,
            min_quality=auto_min,
            label="Confirmed setup",
        )
        if auto_ok:
            auto_reason = (
                f"Confirmed setup auto-entry eligible: quality {quality_score:g} > {auto_min:g} "
                f"and tier {str(quality_tier).upper()} (A/B only)."
            )
    else:
        auto_ok, auto_reason = advisory_auto_eligibility(
            quality_score, quality_tier,
            setup_id=best.get("setup_id"),
            setup_extra=best.get("extra") if isinstance(best.get("extra"), dict) else None,
            min_quality=auto_min,
        )
    auto_eligible = bool(is_confirmed or auto_ok)
    moneyness = str(contract.get("moneyness") or "").upper() or None
    if moneyness:
        rationale.append(
            f"CONTRACT: {moneyness} {int(float(contract.get('strike') or 0))} {contract.get('option_type')} "
            f"· delta {_f(contract.get('delta')):.2f} · confidence {confidence}/100."
        )
    st_meta_out = contract.get("small_target") if isinstance(contract, dict) else None
    small_enabled_out = bool(st_meta_out and st_meta_out.get("enabled"))
    if small_enabled_out:
        rationale.append(
            f"SMALL-TARGET: net target ₹{_f(st_meta_out.get('net_profit')):.0f} and max net loss "
            f"₹{_f(st_meta_out.get('max_loss_net')):.0f} after charges + two-tick slippage; "
            f"spread {_f(st_meta_out.get('spread_points')):.2f} pts vs stop room {_f(st_meta_out.get('stop_room_points')):.2f} pts."
        )
    if is_confirmed:
        confidence_level = "HIGH" if confidence >= 80 else "MEDIUM"
        call_tier = "confirmed"
        advisory_reasons: list[str] = []
    else:
        confidence_level = "LOW" if confidence >= 50 else "SPECULATIVE"
        call_tier = "advisory"
        advisory_reasons = list(best.get("blocked_reasons") or [])
        if confidence < floor:
            advisory_reasons.append(
                f"Score {confidence}/100 is below the {floor:.0f} confirmed-entry threshold."
            )
        warnings = list(best.get("warnings") or [])
        if auto_ok and high_quality_advisory:
            adv_label = "HIGH-QUALITY AUTO-ELIGIBLE ADVISORY"
        elif auto_ok:
            adv_label = "AUTO-ELIGIBLE ADVISORY"
        elif high_quality_advisory:
            adv_label = "HIGH-QUALITY ADVISORY"
        else:
            adv_label = "ADVISORY ONLY"
        if auto_ok:
            warnings.insert(0, (
                f"{adv_label}: confidence capped at {confidence} because a filter blocked confirmation. "
                f"Underlying setup quality {quality_score}/100 · tier {quality_tier or '—'} · "
                f"{quality_passed}/{quality_total} checks passed. Auto-entry rule met (quality > {auto_min:g} and tier A/B only) — "
                "autonomous paper mode may take this call; failed filters remain visible and manual review is still advised."
            ))
        else:
            warnings.insert(0, (
                f"{adv_label}: confidence capped at {confidence} because a filter blocked confirmation. "
                f"Underlying setup quality {quality_score}/100 · tier {quality_tier or '—'} · "
                f"{quality_passed}/{quality_total} checks passed. {auto_reason} Review failed filters before manual paper trade."
            ))
    for b in board:
        if b.get("strategy_id") == best.get("setup_id"):
            b["chosen"] = True
            b["call_tier"] = call_tier
    active_strategy = {
        "strategy_id": best.get("setup_id"), "name": best.get("name"),
        "side": best.get("side"), "score": best.get("score"),
        "trigger": best.get("trigger_level"), "call_tier": call_tier,
        "auto_eligible": auto_eligible,
        "advisory_auto_eligible": bool(not is_confirmed and auto_ok),
    }
    return {
        "action": f"BUY_{best['option_type']}",
        "direction": best["side"],
        "setup": best,
        "strategy_board": board,
        "active_strategy": active_strategy,
        "bar_complete": view.get("bar_complete", True),
        "contract": contract,
        "confidence": confidence,
        "confidence_level": confidence_level,
        "confidence_kind": "setup",
        "confirmed": bool(is_confirmed),
        "call_tier": call_tier,
        "raw_score": quality_score,
        "quality_score": quality_score,
        "quality_tier": quality_tier,
        "quality_passed": quality_passed,
        "quality_total": quality_total,
        "high_quality_advisory": high_quality_advisory,
        "auto_eligible": auto_eligible,
        "advisory_auto_eligible": bool(not is_confirmed and auto_ok),
        "auto_eligibility_reason": auto_reason,
        "small_target_enabled": small_enabled_out,
        "small_target": st_meta_out if small_enabled_out else {"enabled": False},
        "advisory_reasons": advisory_reasons,
        "hypothesis": _scalp_hypothesis(snap, view, best.get("context") or {}, best, constraints, contract),
        "confidence_breakdown": best["parts"],
        "context": best.get("context"),
        "confluence": best.get("confluence"),
        "rationale": rationale,
        "invalidation": _scalp_hypothesis(snap, view, best.get("context") or {}, best, constraints)["invalidation"],
        "entry_window": _entry_window(session_now),
        "entry_validity": validity,
        "entry_zone": {"low": entry_low, "high": entry_high, "suggested": entry},
        "candidates": candidates,
        "no_trade_reasons": [],
        "warnings": warnings if warnings else list(best.get("warnings") or []),
        "constraints": constraints,
        "decision_mode": constraints.get("decision_mode") or "5m",
        "generated_at": datetime.now(IST).isoformat(),
        "event_risk": event_risk,
    }
