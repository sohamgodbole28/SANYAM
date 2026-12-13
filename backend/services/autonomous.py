"""Server-side autonomous paper-trader loop.

Only paper orders are placed. The loop:
  * respects manual/autonomous mode,
  * runs only on a trading day during the regular session,
  * uses the saved strategy/risk settings and the same decision engine,
  * opens independently-sized paper positions through the normal paper service,
  * leaves exits to the paper monitor (SL/TP/profit-lock/momentum/square-off),
  * writes a feed heartbeat every few minutes and a decision log for every scan.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from backend.market.calendar import IST, is_trading_day
from backend.services.market_context import current_snapshot
from backend.services.paper_service import open_signal
from backend.services.paper_sessions import (
    ensure_session,
    log_event,
    log_feed,
    maybe_close_session,
)
from backend.services.signals import execute_scan
from backend.store import daily_lock_state, get_settings

log = logging.getLogger(__name__)

_last_mode: str | None = None
_market_phase: str | None = None


def _at(now: datetime, hh: int, mm: int) -> bool:
    return now.time() >= datetime.strptime(f"{hh:02d}:{mm:02d}", "%H:%M").time()


async def autonomous_loop() -> None:
    global _last_mode, _market_phase
    last_scan = 0.0
    last_feed = 0.0
    while True:
        try:
            settings = get_settings(redact=False)
            paper = settings.get("paper") or {}
            mode = str(paper.get("mode") or "manual").lower()
            if mode != _last_mode:
                log_event("auto_mode", mode, mode=mode)
                _last_mode = mode

            now = datetime.now(IST)
            trading_day = is_trading_day(now.date())
            in_session = trading_day and _at(now, 9, 15) and not _at(now, 15, 30)

            if not trading_day:
                _market_phase = None
                await asyncio.sleep(30)
                continue

            phase = "open" if in_session else "closed"
            if phase != _market_phase:
                log_event("market_phase", phase, phase=phase)
                _market_phase = phase

            if not in_session:
                if _at(now, 15, 30):
                    await asyncio.to_thread(maybe_close_session)
                await asyncio.sleep(15)
                continue

            ensure_session()

            # Feed heartbeat: one snapshot every 5 minutes (configurable) in both
            # manual and autonomous mode, so the day's tape is always recorded.
            feed_every = max(60, min(int(paper.get("feed_log_seconds") or 300), 1800))
            if time.monotonic() - last_feed >= feed_every:
                last_feed = time.monotonic()
                try:
                    snap = await asyncio.to_thread(current_snapshot, False, False)
                    await asyncio.to_thread(log_feed, snap, None, "heartbeat")
                except Exception as exc:
                    log.debug("feed heartbeat failed: %s", exc)

            if mode != "autonomous":
                await asyncio.sleep(5)
                continue

            interval = max(15, min(int(paper.get("autonomous_scan_seconds") or 60), 300))
            if time.monotonic() - last_scan < interval:
                await asyncio.sleep(2)
                continue
            last_scan = time.monotonic()

            use_ai = bool(paper.get("autonomous_use_ai"))
            signal = await execute_scan(use_ai=use_ai, origin="autonomous")
            if not str(signal.get("action") or "").startswith("BUY"):
                await asyncio.sleep(2)
                continue
            if signal.get("duplicate_of"):
                log_event("auto_duplicate", f"signal #{signal.get('duplicate_of')}", mode=mode)
                await asyncio.sleep(2)
                continue
            lock = ((signal.get("scan_meta") or {}).get("daily_lock") or {})
            if lock.get("locked"):
                log_event("auto_locked", str(lock.get("reason_label") or lock.get("reason") or "locked"), mode=mode)
                await asyncio.sleep(2)
                continue

            # Re-check the operator's mode and the day lock immediately before
            # touching the paper book: the toggle or a guard may have changed
            # while the scan (or a slow AI audit) was running.
            latest = get_settings(redact=False)
            if str((latest.get("paper") or {}).get("mode") or "manual") != "autonomous":
                await asyncio.sleep(2)
                continue
            lock_now = daily_lock_state(float((latest.get("risk") or {}).get("daily_max_loss") or 8000))
            if lock_now.get("locked"):
                log_event("auto_locked", str(lock_now.get("reason_label") or lock_now.get("reason") or "locked"), mode=mode)
                await asyncio.sleep(2)
                continue

            snap = await asyncio.to_thread(current_snapshot, False, False)
            if not ((snap.get("session") or {}).get("market_open")):
                log_event("auto_skip", "market not open")
                await asyncio.sleep(2)
                continue
            res = await asyncio.to_thread(open_signal, signal, snap, "autonomous")
            if res.get("ok"):
                log_event("auto_entry", str(signal.get("contract", {}).get("contract_label") or "paper entry"),
                          mode=mode, signal_id=signal.get("id"), position_id=res.get("position_id"))
            else:
                log_event("auto_entry_rejected", str(res.get("error") or "rejected"), mode=mode,
                          signal_id=signal.get("id"))
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.warning("autonomous paper loop: %s", exc)
            try:
                log_event("auto_error", f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
            await asyncio.sleep(10)
