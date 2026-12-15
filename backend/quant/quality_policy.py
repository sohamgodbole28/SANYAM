"""Auto-entry eligibility policy for deterministic engine signals.

Confirmed setups (no blocked filters, score above the entry floor) are
auto-tradable as before. An advisory setup — one where a filter blocked
confirmation and confidence was capped — becomes auto-tradable only when BOTH
quality conditions hold:

* underlying setup quality ``quality_score`` is strictly greater than
  ``advisory_auto_min_quality`` (default 55), and
* checklist ``quality_tier`` is C or better (A/B/C).

Early Momentum Ignition is intentionally excluded: it is designed as an early,
speculative advisory and stays manual-only even if its raw score happens to
cross the quality threshold.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ADVISORY_AUTO_MIN_QUALITY = 55.0
AUTO_ADVISORY_TIERS = ("A", "B", "C")
MANUAL_ONLY_ADVISORY_SETUPS = {"scalp_ignition", "ignition_advisory"}


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def is_confirmed_signal(signal: dict[str, Any]) -> bool:
    """True for a normal confirmed BUY (legacy signals without tier default true)."""
    return signal.get("confirmed", True) is not False and signal.get("call_tier") != "advisory"


def advisory_auto_eligibility(
    quality_score: Any,
    quality_tier: Any,
    *,
    setup_id: str | None = None,
    setup_extra: dict[str, Any] | None = None,
    min_quality: Any = DEFAULT_ADVISORY_AUTO_MIN_QUALITY,
) -> tuple[bool, str]:
    """Return (eligible, human-readable reason) for an advisory setup."""
    sid = str(setup_id or "").strip()
    style = str((setup_extra or {}).get("setup_style") or "").strip()
    if sid in MANUAL_ONLY_ADVISORY_SETUPS or style in MANUAL_ONLY_ADVISORY_SETUPS:
        return False, "Early Momentum Ignition is advisory-only and stays manual; place it manually if you accept the risk."
    floor = _f(min_quality, DEFAULT_ADVISORY_AUTO_MIN_QUALITY)
    try:
        score = float(quality_score)
    except (TypeError, ValueError):
        score = None
    if score is None or score != score:
        return False, "Advisory auto-entry needs a setup quality score and tier; place it manually if you accept the risk."
    tier = str(quality_tier or "").strip().upper()
    if score <= floor:
        return False, (
            f"Advisory auto-entry needs quality > {floor:g} (Q{score:g} is not above it); "
            "place it manually if you accept the risk."
        )
    if tier not in AUTO_ADVISORY_TIERS:
        return False, (
            f"Advisory auto-entry needs tier C or better (got {tier or '—'}); "
            "place it manually if you accept the risk."
        )
    return True, f"Advisory auto-entry allowed: quality {score:g} > {floor:g} and tier {tier} (C or better)."


def signal_auto_eligibility(
    signal: dict[str, Any],
    risk: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Decide whether a BUY signal may be placed by autonomous paper mode."""
    if is_confirmed_signal(signal):
        return True, "Confirmed setup — autonomous entry eligible."
    constraints = signal.get("constraints") or {}
    raw_min = None
    if isinstance(risk, dict) and risk.get("advisory_auto_min_quality") is not None:
        raw_min = risk.get("advisory_auto_min_quality")
    elif isinstance(constraints, dict) and constraints.get("advisory_auto_min_quality") is not None:
        raw_min = constraints.get("advisory_auto_min_quality")
    floor = _f(raw_min, DEFAULT_ADVISORY_AUTO_MIN_QUALITY)
    setup = signal.get("setup") or {}
    cl = signal.get("confluence") or {}
    score = signal.get("quality_score")
    if score is None:
        score = signal.get("raw_score")
    tier = signal.get("quality_tier") or cl.get("tier")
    return advisory_auto_eligibility(
        score,
        tier,
        setup_id=setup.get("setup_id") or signal.get("setup_id"),
        setup_extra=setup.get("extra") if isinstance(setup, dict) else None,
        min_quality=floor,
    )


def annotate_auto_eligibility(signal: dict[str, Any], risk: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach auto-entry fields to a BUY signal in place and return it."""
    ok, reason = signal_auto_eligibility(signal, risk)
    is_buy = str(signal.get("action") or "").startswith("BUY")
    advisory = not is_confirmed_signal(signal)
    signal["auto_eligible"] = bool(is_buy and ok)
    signal["advisory_auto_eligible"] = bool(is_buy and advisory and ok)
    signal["auto_eligibility_reason"] = reason
    return signal
