"""Server-side decision loop and autonomous paper trader.

The loop runs on the live feed in both paper modes:

* ``decision_trigger = "instant"`` re-evaluates the engine every few seconds,
  so a setup does not wait for a 2-minute browser timer or a 5-minute close.
  A call must repeat on two consecutive checks before it is persisted or traded;
  that filters a one-tick spike without adding the old multi-minute delay.
* ``decision_trigger = "candle_close"`` keeps the old cadence and only scans at
  the configured decision interval.

Only paper orders are ever placed. Exits stay with the paper monitor.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from backend.market.calendar import IST, is_trading_day
from backend.quant.quality_policy import signal_auto_eligibility
from backend.services.market_context import current_snapshot
from backend.services.paper_service import open_signal
from backend.services.paper_sessions import (
    ensure_session,
    log_event,
    log_feed,
    maybe_close_session,
)
from backend.services.signals import execute_scan
from backend.store import (
    daily_lock_state,
    get_settings,
    log_scan_event,
    save_signal,
    update_signal_ai,
)

log = logging.getLogger(__name__)

_last_mode: str | None = None
_market_phase: str | None = None
_pending_key: tuple | None = None


def _at(now: datetime, hh: int, mm: int) -> bool:
    return now.time() >= datetime.strptime(f"{hh:02d}:{mm:02d}", "%H:%M").time()


def _signal_key(signal: dict) -> tuple:
    contract = signal.get("contract") or {}
    return (
        signal.get("engine_mode") or "sanyam",
        signal.get("action"),
        (signal.get("setup") or {}).get("setup_id"),
        contract.get("strike"),
        contract.get("option_type"),
    )


_LUX_SHARED_RISK_KEYS = (
    "budget", "capital", "max_loss_per_trade", "daily_max_loss", "max_lots",
    "scalp_max_lots", "max_spread_pct", "min_premium", "max_open_positions",
)


_PROFILE_KEYS = (
    "strategy_mode", "scalp_timeframe", "scalp_windows",
    "scalp_pullback_enabled", "scalp_breakout_enabled", "scalp_orb_enabled",
    "scalp_orb30_enabled", "scalp_h2_enabled", "scalp_dip_enabled",
    "scalp_drive_enabled", "scalp_pm_enabled", "scalp_vwap_enabled",
    "scalp_midday_box_enabled", "min_confidence", "show_advisory_calls",
    "advisory_min_confidence", "advisory_auto_min_quality",
    "small_target_enabled", "small_target_net_profit", "small_target_max_loss",
    "small_target_max_spread_ratio", "small_target_min_stop_points",
)


def _profile_changed(signal: dict) -> bool:
    """True when settings or engine mode changed while this scan was in flight."""
    current_settings = get_settings(redact=False)
    current_engine = str((current_settings.get("engine") or {}).get("mode") or "sanyam").lower()
    if current_engine not in {"sanyam", "luxalgo"}:
        current_engine = "sanyam"
    signal_engine = str(signal.get("engine_mode") or "sanyam")
    if signal_engine != current_engine:
        return True
    latest = current_settings.get("risk") or {}
    constraints = signal.get("constraints") or {}
    if signal_engine == "luxalgo":
        # LuxAlgo has its own decision configuration; only shared risk/sizing
        # limits and the Lux config are relevant to an in-flight scan.
        if constraints.get("luxalgo") != ((current_settings.get("engine") or {}).get("luxalgo") or {}):
            return True
        return any(constraints.get(k) != latest.get(k) for k in _LUX_SHARED_RISK_KEYS)
    return any(constraints.get(k) != latest.get(k) for k in _PROFILE_KEYS)


def _decision_minutes(risk: dict) -> int:
    try:
        return max(1, min(60, int(risk.get("decision_minutes") or 5)))
    except Exception:
        return 5


def _decision_slot_ts(now: datetime, minutes: int) -> int | None:
    """Latest completed decision-cadence slot anchored to the 09:15 session open."""
    day_start = now.replace(hour=9, minute=15, second=0, microsecond=0)
    elapsed = (now - day_start).total_seconds()
    interval = max(1, int(minutes)) * 60
    if elapsed < interval:
        return None
    idx = int(elapsed // interval)
    return int(day_start.timestamp()) + idx * interval


async def _persist_signal(signal: dict, origin: str) -> dict:
    if signal.get("confirmed", True) is not False and signal.get("call_tier") != "advisory":
        try:
            from backend.services.signals import annotate_strategy_switch
            annotate_strategy_switch(signal)
        except Exception:
            pass
    signal_id = await asyncio.to_thread(save_signal, signal)
    signal["id"] = signal_id
    signal["persisted"] = True
    await asyncio.to_thread(update_signal_ai, signal_id, signal)
    await asyncio.to_thread(log_scan_event, "scan", f"{signal.get('action')} {signal.get('confidence')} {origin}")
    try:
        advisory = signal.get("confirmed", True) is False or signal.get("call_tier") == "advisory"
        is_buy = str(signal.get("action") or "").startswith("BUY")
        ev_name = "advisory_call" if advisory else ("signal_confirmed" if is_buy else "decision_snapshot")
        log_event(
            ev_name,
            f"#{signal_id} {signal.get('action')} {signal.get('confidence', '')}".strip(),
            origin=origin, signal_id=signal_id,
        )
        from backend.services import paper_sessions
        paper_sessions.log_decision(signal, origin)
    except Exception:
        pass
    try:
        from backend.services.live_decision import set_latest
        set_latest(signal, origin, True)
    except Exception:
        pass
    return signal


async def _try_entry(signal: dict, mode: str) -> dict:
    ok, reason = signal_auto_eligibility(signal)
    if not ok:
        return {"ok": False, "error": reason}
    latest = get_settings(redact=False)
    current_engine = str((latest.get("engine") or {}).get("mode") or "sanyam").lower()
    if str(signal.get("engine_mode") or "sanyam") != current_engine:
        return {"ok": False, "error": "engine mode changed during the scan"}
    risk = latest.get("risk") or {}
    ok, reason = signal_auto_eligibility(signal, risk)
    if not ok:
        return {"ok": False, "error": reason}
    if _profile_changed(signal):
        return {"ok": False, "error": "strategy profile changed during the scan"}
    if str((latest.get("paper") or {}).get("mode") or "manual") != mode:
        return {"ok": False, "error": "paper mode changed during the scan"}
    lock_now = daily_lock_state(float((latest.get("risk") or {}).get("daily_max_loss") or 8000))
    if lock_now.get("locked"):
        log_event("auto_locked", str(lock_now.get("reason_label") or lock_now.get("reason") or "locked"), mode=mode)
        return {"ok": False, "error": "daily lock"}
    snap = await asyncio.to_thread(current_snapshot, False, False)
    if not ((snap.get("session") or {}).get("market_open")):
        log_event("auto_skip", "market not open")
        return {"ok": False, "error": "market not open"}
    return await asyncio.to_thread(open_signal, signal, snap, "autonomous")


async def autonomous_loop() -> None:
    global _last_mode, _market_phase, _pending_key
    last_scan = 0.0
    last_feed = 0.0
    last_history_slot: int | None = None
    while True:
        try:
            settings = get_settings(redact=False)
            paper = settings.get("paper") or {}
            risk = settings.get("risk") or {}
            mode = str(paper.get("mode") or "manual").lower()
            trigger = str(risk.get("decision_trigger") or "instant").lower()
            scan_seconds = max(2, min(int(risk.get("decision_scan_seconds") or 5), 60))
            decision_minutes = _decision_minutes(risk)
            decision_interval = decision_minutes * 60
            if mode != _last_mode:
                log_event("auto_mode", mode, mode=mode)
                _last_mode = mode

            now = datetime.now(IST)
            trading_day = is_trading_day(now.date())
            in_session = trading_day and _at(now, 9, 15) and not _at(now, 15, 30)
            slot_ts = _decision_slot_ts(now, decision_minutes)
            if slot_ts is None:
                last_history_slot = None
            elif last_history_slot is None and (now.timestamp() - slot_ts) > max(10.0, scan_seconds * 2.0):
                # Server started mid-bar: adopt the current completed slot so the
                # first auto_history row lands on the next market-bar boundary.
                last_history_slot = slot_ts

            if not trading_day:
                _market_phase = None
                _pending_key = None
                await asyncio.sleep(30)
                continue

            phase = "open" if in_session else "closed"
            if phase != _market_phase:
                log_event("market_phase", phase, phase=phase)
                _market_phase = phase

            if not in_session:
                _pending_key = None
                if _at(now, 15, 30):
                    await asyncio.to_thread(maybe_close_session)
                await asyncio.sleep(15)
                continue

            ensure_session()

            # One feed heartbeat every few minutes, even when no signal fires.
            feed_every = max(60, min(int(paper.get("feed_log_seconds") or 300), 1800))
            if time.monotonic() - last_feed >= feed_every:
                last_feed = time.monotonic()
                try:
                    snap = await asyncio.to_thread(current_snapshot, False, False)
                    await asyncio.to_thread(log_feed, snap, None, "heartbeat")
                except Exception as exc:
                    log.debug("feed heartbeat failed: %s", exc)

            fast = trigger in {"instant", "fast"}
            should_scan = fast or mode == "autonomous"
            if not should_scan:
                await asyncio.sleep(5)
                continue

            interval = scan_seconds if fast else decision_interval
            if time.monotonic() - last_scan < interval:
                await asyncio.sleep(1)
                continue
            last_scan = time.monotonic()

            signal = await execute_scan(
                use_ai=bool(paper.get("autonomous_use_ai")) and not fast,
                origin="instant" if fast else "autonomous",
                fast=fast,
                persist=not fast,
            )
            if _profile_changed(signal):
                _pending_key = None
                log_event(
                    "profile_changed_discard",
                    f"discarded in-flight {signal.get('action')} from previous settings",
                    mode=mode,
                )
                await asyncio.sleep(1)
                continue
            if not str(signal.get("action") or "").startswith("BUY"):
                _pending_key = None
                if fast and slot_ts is not None and slot_ts != last_history_slot:
                    # Persist one WAIT snapshot per completed market-clock slot
                    # (e.g. 09:20, 09:25 for 5m); restarts/manual scans never
                    # reset or duplicate this cadence.
                    signal = await _persist_signal(signal, "auto_history")
                    last_history_slot = slot_ts
                await asyncio.sleep(1)
                continue
            if signal.get("duplicate_of"):
                _pending_key = None
                log_event("instant_duplicate" if fast else "auto_duplicate",
                          f"signal #{signal.get('duplicate_of')}", mode=mode)
                await asyncio.sleep(1)
                continue
            lock = ((signal.get("scan_meta") or {}).get("daily_lock") or {})
            if lock.get("locked"):
                _pending_key = None
                log_event("auto_locked", str(lock.get("reason_label") or lock.get("reason") or "locked"), mode=mode)
                await asyncio.sleep(1)
                continue

            if fast:
                auto_ok, _ = signal_auto_eligibility(signal, risk)
                if not auto_ok:
                    # Non-qualifying advisory calls are shown and persisted for
                    # the user, but never auto-entered and never require the
                    # two-probe gate.
                    _pending_key = None
                    was_due = slot_ts is not None and slot_ts != last_history_slot
                    signal = await _persist_signal(signal, "instant_advisory")
                    if was_due:
                        last_history_slot = slot_ts
                    await asyncio.sleep(1)
                    continue
                key = _signal_key(signal)
                if key != _pending_key:
                    if _pending_key is not None:
                        log_event(
                            "instant_pending_reset",
                            f"setup changed before confirmation: {(signal.get('setup') or {}).get('setup_id')}",
                            mode=mode,
                        )
                    _pending_key = key
                    log_event("instant_pending", f"{signal.get('action')} {signal.get('contract', {}).get('contract_label') or ''}".strip(), mode=mode)
                    await asyncio.sleep(1)
                    continue
                # Same call on two consecutive fast checks: persist it. In auto
                # mode it becomes a paper entry; in manual mode it becomes a card.
                _pending_key = None
                was_due = slot_ts is not None and slot_ts != last_history_slot
                signal = await _persist_signal(signal, "instant")
                if was_due:
                    last_history_slot = slot_ts
                log_event("instant_call", f"#{signal.get('id')} {signal.get('action')}", mode=mode,
                          signal_id=signal.get("id"))
                if mode == "autonomous":
                    res = await _try_entry(signal, mode)
                    if res.get("ok"):
                        log_event("auto_entry", str(signal.get("contract", {}).get("contract_label") or "paper entry"),
                                  mode=mode, signal_id=signal.get("id"), position_id=res.get("position_id"))
                    else:
                        log_event("auto_entry_rejected", str(res.get("error") or "rejected"),
                                  mode=mode, signal_id=signal.get("id"))
                await asyncio.sleep(1)
                continue

            # candle_close, autonomous mode: execute_scan has already persisted it.
            advisory = signal.get("confirmed", True) is False or signal.get("call_tier") == "advisory"
            auto_ok, _ = signal_auto_eligibility(signal, risk)
            if advisory:
                log_event(
                    "advisory_call",
                    f"#{signal.get('id')} {signal.get('action')} {signal.get('confidence')}/100"
                    + (" [auto-eligible]" if auto_ok else ""),
                    mode=mode, signal_id=signal.get("id"),
                )
            if mode == "autonomous" and auto_ok:
                res = await _try_entry(signal, mode)
                if res.get("ok"):
                    log_event("auto_entry", str(signal.get("contract", {}).get("contract_label") or "paper entry"),
                              mode=mode, signal_id=signal.get("id"), position_id=res.get("position_id"))
                else:
                    log_event("auto_entry_rejected", str(res.get("error") or "rejected"),
                              mode=mode, signal_id=signal.get("id"))
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.warning("decision paper loop: %s", exc)
            try:
                log_event("auto_error", f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
            await asyncio.sleep(10)
