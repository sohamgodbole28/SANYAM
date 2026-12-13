"""Shared 'current market context' for live paper endpoints and the monitor."""

from __future__ import annotations

from typing import Any

from backend.services.snapshot import build_snapshot
from backend.store import get_settings


def current_snapshot(include_news: bool = False, force: bool = False) -> dict[str, Any]:
    """Build the snapshot the terminal is currently displaying.

    Uses the saved simulator scenario/time (or live feed) so a paper fill is
    evaluated against the exact market context of the signal card, not a
    different default scenario.
    """
    ui = get_settings(redact=False).get("ui") or {}
    return build_snapshot(
        pivot_ref=ui.get("pivot_ref") or "spot",
        scenario=ui.get("scenario") or None,
        include_news=include_news,
        force=force,
        sim_time=ui.get("sim_time") or None,
    )
