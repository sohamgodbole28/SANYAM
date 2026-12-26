"""Ephemeral latest decision for the live UI.

Fast-scan WAIT probes are intentionally not written to the signals journal on
every tick. This module keeps the most recent decision in memory so the call
panel can show the realtime readiness score and all scored checks without flooding
the database.
"""

from __future__ import annotations

import copy
import threading
import time
from typing import Any

_lock = threading.RLock()
_latest: dict[str, Any] | None = None
_latest_by_engine: dict[str, dict[str, Any]] = {}


def _engine_of(signal: dict[str, Any]) -> str:
    return str(signal.get("engine_mode") or "sanyam")


def set_latest(signal: dict[str, Any], origin: str = "scan", persisted: bool = False) -> None:
    global _latest
    if not isinstance(signal, dict):
        return
    # An unconfirmed BUY probe must not be shown as a tradable call. The saved
    # confirmed signal is published by the decision loop after persistence.
    if (
        not persisted
        and str(signal.get("action") or "").startswith("BUY")
        and signal.get("confirmed", True) is not False
        and signal.get("call_tier") != "advisory"
    ):
        return
    data = copy.deepcopy(signal)
    data.pop("candidates", None)
    data.pop("snapshot_brief", None)
    entry = {
        "signal": data,
        "ts": time.time(),
        "origin": origin,
        "persisted": bool(persisted),
        "engine_mode": _engine_of(data),
    }
    with _lock:
        _latest = entry
        _latest_by_engine[entry["engine_mode"]] = entry


def get_latest(max_age: float = 20.0, engine_mode: str | None = None) -> dict[str, Any] | None:
    with _lock:
        entry = _latest_by_engine.get(str(engine_mode)) if engine_mode else _latest
        if not entry:
            return None
        if max_age and time.time() - float(entry.get("ts") or 0) > max_age:
            return None
        return copy.deepcopy(entry)


def clear_latest(engine_mode: str | None = None) -> None:
    """Drop cached ephemeral decision(s) (used when switching engine mode)."""
    global _latest
    with _lock:
        if engine_mode:
            _latest_by_engine.pop(str(engine_mode), None)
        else:
            _latest_by_engine.clear()
            _latest = None
