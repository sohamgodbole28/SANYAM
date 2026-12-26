"""Auto-entry eligibility policy for deterministic engine signals.

Auto-trading is strict quality-gated:

* quality ``quality_score`` must be strictly greater than
  ``advisory_auto_min_quality`` (default 55), and
* checklist ``quality_tier`` must be **A or B**. C and D tiers are manual-only
  for every call, whether confirmed or advisory.

Confirmed calls still need the normal no-blocker/score floor to be confirmed,
but a confirmed C/D-tier setup is *not* autonomous. Advisory calls otherwise
keep confidence capped but become auto-eligible when the A/B quality rule is
met.

Early Momentum Ignition is intentionally excluded: it is designed as an early,
speculative advisory and stays manual-only even if its raw score happens to
cross the quality threshold.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ADVISORY_AUTO_MIN_QUALITY = 55.0
AUTO_ADVISORY_TIERS = ("A", "B")
MANUAL_ONLY_ADVISORY_SETUPS = {"scalp_ignition", "ignition_advisory"}


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def is_confirmed_signal(signal: dict[str, Any]) -> bool:
    """True for a normal confirmed BUY (legacy signals without tier default true)."""
    return signal.get("confirmed", True) is not False and signal.get("call_tier") != "advisory"


def quality_auto_eligibility(
    quality_score: Any,
    quality_tier: Any,
    *,
    setup_id: str | None = None,
    setup_extra: dict[str, Any] | None = None,
    min_quality: Any = DEFAULT_ADVISORY_AUTO_MIN_QUALITY,
    label: str = "Advisory",
) -> tuple[bool, str]:
    """Return (eligible, reason) for the shared quality gate (A/B tiers only)."""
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
        return False, f"{label} auto-entry needs a setup quality score and tier; place it manually if you accept the risk."
    tier = str(quality_tier or "").strip().upper()
    if score <= floor:
        return False, (
            f"{label} auto-entry needs quality > {floor:g} (Q{score:g} is not above it); "
            "place it manually if you accept the risk."
        )
    if tier not in AUTO_ADVISORY_TIERS:
        return False, (
            f"{label} auto-entry excludes tier {tier or '—'} — only A/B tiers auto-trade; "
            "place it manually if you accept the risk."
        )
    return True, f"{label} auto-entry allowed: quality {score:g} > {floor:g} and tier {tier} (A/B only)."


def advisory_auto_eligibility(
    quality_score: Any,
    quality_tier: Any,
    *,
    setup_id: str | None = None,
    setup_extra: dict[str, Any] | None = None,
    min_quality: Any = DEFAULT_ADVISORY_AUTO_MIN_QUALITY,
) -> tuple[bool, str]:
    """Backward-compatible wrapper for the advisory quality gate."""
    return quality_auto_eligibility(
        quality_score,
        quality_tier,
        setup_id=setup_id,
        setup_extra=setup_extra,
        min_quality=min_quality,
        label="Advisory",
    )


def luxalgo_auto_eligibility(signal: dict[str, Any], risk: dict[str, Any]) -> tuple[bool, str]:
    """LuxAlgo SMC mode has its own auto-entry rule, independent of Sanyam.

    Only confirmed LuxAlgo calls whose SMC confluence quality score is above
    the configured threshold (A/B tier) may be auto-papered. Advisory calls
    are never auto-entered in LuxAlgo mode.
    """
    if str(signal.get("engine_mode") or "sanyam") != "luxalgo":
        return signal_auto_eligibility(signal, risk)
    constraints = signal.get("constraints") or {}
    # Lux has its own auto-entry floor in its config; fall back to the shared
    # advisory floor only for older signals that predate the Lux config field.
    lux_cfg = constraints.get("luxalgo") if isinstance(constraints.get("luxalgo"), dict) else {}
    raw_min = lux_cfg.get("auto_min_quality") if isinstance(lux_cfg, dict) else None
    if raw_min is None:
        raw_min = risk.get("advisory_auto_min_quality") if isinstance(risk, dict) else None
    if raw_min is None:
        raw_min = constraints.get("advisory_auto_min_quality")
    floor = _f(raw_min, DEFAULT_ADVISORY_AUTO_MIN_QUALITY)
    confirmed = is_confirmed_signal(signal)
    score = signal.get("quality_score", signal.get("raw_score", signal.get("confidence")))
    tier = str(signal.get("quality_tier") or (signal.get("confluence") or {}).get("tier") or "").upper()
    if not confirmed:
        return False, "LuxAlgo SMC advisory calls are manual-only; wait for a confirmed SMC call."
    if tier not in AUTO_ADVISORY_TIERS:
        return False, f"LuxAlgo SMC auto-entry needs tier A/B (got {tier or '—'}); place manually."
    if _f(score) <= floor:
        return False, f"LuxAlgo SMC auto-entry needs quality > {floor:g} (got {_f(score):g})."
    return True, f"LuxAlgo SMC confirmed: quality {_f(score):g} > {floor:g} and tier {tier} (A/B only)."


def signal_auto_eligibility(
    signal: dict[str, Any],
    risk: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Decide whether a BUY signal may be placed by autonomous paper mode."""
    if str(signal.get("engine_mode") or "sanyam") == "luxalgo":
        return luxalgo_auto_eligibility(signal, risk or {})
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
    confirmed = is_confirmed_signal(signal)
    label = "Confirmed setup" if confirmed else "Advisory"
    ok, reason = quality_auto_eligibility(
        score,
        tier,
        setup_id=setup.get("setup_id") or signal.get("setup_id"),
        setup_extra=setup.get("extra") if isinstance(setup, dict) else None,
        min_quality=floor,
        label=label,
    )
    if ok and confirmed:
        return True, f"Confirmed setup auto-entry eligible: quality {float(score):g} > {floor:g} and tier {str(tier).upper()} (A/B only)."
    return ok, reason


def annotate_auto_eligibility(signal: dict[str, Any], risk: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach auto-entry fields to a BUY signal in place and return it."""
    ok, reason = signal_auto_eligibility(signal, risk)
    is_buy = str(signal.get("action") or "").startswith("BUY")
    advisory = not is_confirmed_signal(signal)
    signal["auto_eligible"] = bool(is_buy and ok)
    signal["advisory_auto_eligible"] = bool(is_buy and advisory and ok)
    signal["auto_eligibility_reason"] = reason
    return signal
