"""Optional time-of-day profile schedule.

When ``risk.auto_profile_switch`` is true, the backend switches:
  * 09:00–12:29 IST -> Lab Best (pullback, all-day)
  * 12:30–15:30 IST -> Second-Half Setup Finder (PM drive / VWAP reclaim)
It writes a coherent risk patch (profile_id + target-plan fields) so the
autonomous loop uses the right strategy even if the browser is closed.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from backend.market.calendar import IST, is_trading_day
from backend.store import get_settings, save_settings

log = logging.getLogger(__name__)

_TARGET_STOP_FIELDS = (
    ("scalp_target_points", "scalp_sl_points"),
    ("scalp_pm_target_points", "scalp_pm_sl_points"),
    ("scalp_dip_target_points", "scalp_dip_sl_points"),
    ("scalp_drive_target_points", "scalp_drive_sl_points"),
    ("scalp_ignition_target_points", "scalp_ignition_sl_points"),
)


def _plan_fields(target: float, stop: float) -> dict[str, float]:
    out: dict[str, float] = {}
    for t, s in _TARGET_STOP_FIELDS:
        out[t] = target
        out[s] = stop
    return out


_COMMON: dict[str, Any] = {
    "strategy_mode": "scalp",
    "scalp_timeframe": "5m",
    "scalp_windows": [["09:25", "15:20"]],
    "scalp_max_lots": 1,
    "scalp_min_adx": 20,
    "scalp_min_atr": 12,
    "scalp_rsi_bull": 60,
    "scalp_rsi_bear": 40,
    "scalp_ema_sep_min": 1.5,
    "scalp_tight_range": 40,
    "scalp_max_breakout_candle": 40,
    "scalp_min_delta": 0.5,
    "scalp_max_delta": 0.65,
    "scalp_allow_long": True,
    "scalp_allow_short": True,
    "scalp_htf_filter": True,
    "scalp_breakout_enabled": False,
    "scalp_orb_enabled": False,
    "scalp_orb30_enabled": False,
    "scalp_h2_enabled": False,
    "scalp_vwap_enabled": False,
    "scalp_midday_box_enabled": False,
    "scalp_dip_enabled": False,
    "scalp_drive_enabled": False,
    "scalp_ignition_enabled": True,
    "min_confidence": 62,
    "show_advisory_calls": True,
    "advisory_min_confidence": 35,
    "advisory_auto_min_quality": 55,
    "small_target_enabled": False,
    "small_target_net_profit": 350,
    "small_target_max_loss": 100,
    "max_open_positions": 2,
    "max_trades_per_day": 15,
    "max_consecutive_losses": 5,
    "max_loss_per_trade": 3000,
    "profit_lock_trigger_pct": 0,
    "profit_lock_giveback_pct": 0,
    "breakeven_trigger_pct": 0,
    "breakeven_lock_pct": 0,
    "trail_pct": 0,
    "momentum_exit": False,
    "decision_trigger": "instant",
    "decision_scan_seconds": 5,
}

MORNING_PATCH: dict[str, Any] = {
    **_COMMON,
    **_plan_fields(20, 15),
    "profile_id": "lab_best",
    "trade_plan_id": "lab",
    "scalp_pullback_enabled": True,
    "scalp_pm_enabled": False,
    "max_hold_minutes": 0,
    "max_trades_per_day": 15,
}

AFTERNOON_PATCH: dict[str, Any] = {
    **_COMMON,
    **_plan_fields(60, 40),
    "profile_id": "pm_finder",
    "trade_plan_id": "research",
    "scalp_pullback_enabled": False,
    "scalp_pm_enabled": True,
    "scalp_pm_entry_start": "12:30",
    "scalp_pm_entry_end": "14:30",
    "scalp_pm_min_move_pct": 0.4,
    "scalp_pm_vwap_margin_atr": 0.15,
    "scalp_pm_target_points": 60,
    "scalp_pm_sl_points": 40,
    "max_hold_minutes": 90,
    "max_trades_per_day": 15,
}


def current_schedule(now: datetime | None = None) -> str | None:
    now = now or datetime.now(IST)
    if not is_trading_day(now.date()):
        return None
    hm = now.hour * 60 + now.minute
    if 9 * 60 <= hm < 12 * 60 + 30:
        return "lab_best"
    if 12 * 60 + 30 <= hm <= 15 * 60 + 30:
        return "pm_finder"
    return None


def apply_schedule(now: datetime | None = None) -> dict[str, Any] | None:
    """Switch the saved profile if auto_profile_switch is enabled and due."""
    now = now or datetime.now(IST)
    settings = get_settings(redact=False)
    risk = settings.get("risk") or {}
    if not risk.get("auto_profile_switch"):
        return None
    target = current_schedule(now)
    if not target or risk.get("profile_id") == target:
        return None
    patch = MORNING_PATCH if target == "lab_best" else AFTERNOON_PATCH
    old = risk.get("profile_id") or "custom"
    save_settings({"risk": patch})
    try:
        from backend.services.paper_sessions import log_event
        log_event("auto_profile_switch", f"{old} -> {target}", profile_id=target)
    except Exception:
        pass
    log.info("auto profile switch %s -> %s", old, target)
    return {"from": old, "to": target, "at": now.isoformat()}


async def auto_profile_loop() -> None:
    while True:
        try:
            await asyncio.sleep(20)
            await asyncio.to_thread(apply_schedule)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.debug("auto profile loop: %s", exc)
