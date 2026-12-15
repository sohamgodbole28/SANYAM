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
    with _lock:
        _latest = {
            "signal": data,
            "ts": time.time(),
            "origin": origin,
            "persisted": bool(persisted),
        }


def get_latest(max_age: float = 20.0) -> dict[str, Any] | None:
    with _lock:
        if not _latest:
            return None
        if max_age and time.time() - float(_latest.get("ts") or 0) > max_age:
            return None
        return copy.deepcopy(_latest)
