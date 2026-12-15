"""Live validity checks for rule-based (deterministic engine) BUY signals.

Used by the Today's Call → History tab so a missed call can be judged against
the current market: still valid, price ran away, stop hit, target reached,
entry window passed, old session, etc. Advisory/UI helper only — it never
mutates a saved signal or places an order.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.market.calendar import IST
from backend.store import get_settings


def _round(v: Any, d: int = 2) -> float | None:
    try:
        n = float(v)
        if n != n:
            return None
        return round(n, d)
    except Exception:
        return None


def _parse_ts(ts: Any) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt.astimezone(IST)
    except Exception:
        return None


def _tick(v: float) -> float:
    return round(round(float(v) * 20) / 20, 2)


def _window_end_minutes(window: Any) -> int | None:
    if not isinstance(window, dict):
        return None
    end = str(window.get("end") or "").strip()
    if not end:
        return None
    try:
        hh, mm = end.split(":")[:2]
        return int(hh) * 60 + int(mm)
    except Exception:
        return None


def assess_signal_validity(
    signal: dict[str, Any] | None,
    snap: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return a live validity object for a deterministic rule-based signal."""
    now = now or datetime.now(IST)
    signal = signal or {}
    snap = snap or {}
    action = str(signal.get("action") or "").upper()
    contract = signal.get("contract") or {}
    chain = snap.get("option_chain") or {}
    session = snap.get("session") or {}
    meta = snap.get("meta") or {}
    risk = get_settings(redact=False).get("risk") or {}
    try:
        plan_sl = max(0.5, float(risk.get("scalp_sl_points") or 8))
        plan_tp = max(0.5, float(risk.get("scalp_target_points") or 10))
    except Exception:
        plan_sl, plan_tp = 8.0, 10.0

    entry = _round(contract.get("premium") or (signal.get("entry_zone") or {}).get("suggested"))
    stop = _round((contract.get("stop_loss") or {}).get("premium"))
    target = _round((contract.get("target") or {}).get("premium"))
    spot_read = _round((signal.get("market") or {}).get("spot") or (signal.get("setup") or {}).get("spot_at_signal"))

    def base(status: str, label: str, tone: str, allow: bool, reason: str, **extra: Any) -> dict[str, Any]:
        out = {
            "status": status, "label": label, "tone": tone, "allow_trade": allow,
            "reason": reason, "entry": entry, "stop": stop, "target": target,
            "spot": _round((snap.get("spot") or {}).get("price")),
            "spot_at_read": spot_read,
            "checked_at": now.isoformat(),
        }
        out.update(extra)
        return out

    if action not in {"BUY_CE", "BUY_PE"} or not contract or not contract.get("strike") or not contract.get("option_type"):
        return base("wait", "No trade", "muted", False, "Rule engine was WAIT — no option plan to trade.")
    opt = str(contract.get("option_type") or "").upper()
    strike = float(contract.get("strike") or 0)
    ts_dt = _parse_ts(signal.get("created_at") or signal.get("generated_at"))
    age_min = round(max(0.0, (now - ts_dt).total_seconds() / 60.0), 1) if ts_dt else None
    call_expiry = str(contract.get("expiry") or "")[:10]
    chain_expiry = str(chain.get("expiry") or "")[:10]

    if ts_dt and ts_dt.date() != now.date():
        return base("expired", "Old session", "down", False,
                    "Call is from an earlier session — contract and levels are no longer live.",
                    age_minutes=age_min, expiry=call_expiry or None)
    if call_expiry and chain_expiry and call_expiry != chain_expiry:
        return base("expired", "Expired contract", "down", False,
                    f"Call was for {call_expiry} expiry; live chain is {chain_expiry}.",
                    age_minutes=age_min, expiry=call_expiry)
    if not session.get("market_open"):
        return base("closed", "Market closed", "muted", False,
                    "Market is closed — paper entries are blocked until the next open.",
                    age_minutes=age_min, expiry=call_expiry or chain_expiry or None)
    health = meta.get("feed_health") or {}
    simulated = bool(meta.get("simulated"))
    if (not health.get("ok") or meta.get("stale")) and not simulated:
        return base("stale_feed", "Feed stale", "warn", False,
                    health.get("reason") or "Live feed is stale — wait for fresh quotes before trading.",
                    age_minutes=age_min, expiry=call_expiry or chain_expiry or None)

    try:
        from backend.quant.optionchain import leg_for
        leg = leg_for(chain, strike, opt) or {}
    except Exception:
        leg = {}
    ltp = _round(leg.get("ltp")) or 0.0
    bid = _round(leg.get("bid")) or 0.0
    ask = _round(leg.get("ask")) or 0.0
    if ltp <= 0:
        return base("unavailable", "No live quote", "muted", False,
                    f"No live quote for {int(strike)} {opt} in the current option chain.",
                    age_minutes=age_min, expiry=call_expiry or chain_expiry or None)
    chg_pct = round((ltp - entry) / entry * 100.0, 2) if entry else None
    common = dict(
        ltp=ltp, bid=bid or None, ask=ask or None, change_pct=chg_pct,
        age_minutes=age_min, expiry=call_expiry or chain_expiry or None,
    )
    if stop and ltp <= stop:
        return base("invalid", "Stop hit — invalid", "down", False,
                    f"Live premium ₹{ltp:.2f} is at/below the call stop ₹{stop:.2f}; the setup already failed.",
                    **common)
    if target and ltp >= target:
        return base("target_hit", "Target reached", "warn", False,
                    f"Live premium ₹{ltp:.2f} already reached the call target ₹{target:.2f}; the move was missed.",
                    **common)

    spot = _round((snap.get("spot") or {}).get("price"))
    setup = signal.get("setup") or {}
    extra = setup.get("extra") if isinstance(setup, dict) else {}
    spot_sl = _round((extra or {}).get("spot_sl")) if isinstance(extra, dict) else None
    if opt == "CE" and spot and spot_sl and spot <= spot_sl:
        return base("invalid", "Spot stop hit — invalid", "down", False,
                    f"Spot ₹{spot:.0f} is at/below the call's spot stop ₹{spot_sl:.0f}; setup invalidated.",
                    **common)
    if opt == "PE" and spot and spot_sl and spot >= spot_sl:
        return base("invalid", "Spot stop hit — invalid", "down", False,
                    f"Spot ₹{spot:.0f} is at/above the call's spot stop ₹{spot_sl:.0f}; setup invalidated.",
                    **common)

    sl = stop if stop and stop < ltp - 0.05 else max(0.05, _tick(ltp - plan_sl))
    tp = target if target and target > ltp + 0.05 else _tick(ltp + plan_tp)
    common.update(suggested_sl=round(sl, 2), suggested_tp=round(tp, 2))

    zone = signal.get("entry_zone") or {}
    zone_high = _round(zone.get("high")) if isinstance(zone, dict) else None
    executable = ask if ask > 0 else ltp
    ran_zone = bool(zone_high and executable > zone_high * 1.01)
    ran_pct = bool(entry and chg_pct is not None and chg_pct >= 12.0)
    ran_target = bool(entry and target and target > entry and ltp >= entry + 0.40 * (target - entry))
    if ran_zone or ran_pct or ran_target:
        if ran_zone:
            why = f"Ask ₹{executable:.2f} is above the call's entry zone high ₹{zone_high:.2f}; chasing here would be rejected by the engine's paper gate."
        else:
            why = f"Live premium ₹{ltp:.2f} is +{chg_pct:.1f}% vs call entry ₹{entry:.2f}; chasing here has worse risk/reward."
        return base("ran_away", "Price ran away", "warn", False, why, **common)

    end_min = _window_end_minutes(signal.get("entry_window"))
    if end_min is not None and ts_dt and ts_dt.date() == now.date():
        now_min = now.hour * 60 + now.minute
        if now_min > end_min:
            hh, mm = divmod(end_min, 60)
            return base("window_closed", "Entry window passed", "warn", True,
                        f"Call's entry window closed at {hh:02d}:{mm:02d}; premium ₹{ltp:.2f} is still inside plan but the fresh setup window has passed.",
                        **common)
    if age_min is not None and age_min > 30:
        return base("stale", "Stale call", "warn", True,
                    f"Call is {age_min:.0f} min old; premium still ₹{ltp:.2f} but levels may have drifted.",
                    **common)
    change_txt = f"{chg_pct:+.1f}% vs entry" if chg_pct is not None else "inside its plan"
    return base("tradeable", "Valid now", "up", True,
                f"Live premium ₹{ltp:.2f} ({change_txt}); inside the call's entry zone, stop and target.",
                **common)


def enrich_signal_validity(
    signal: dict[str, Any] | None,
    snap: dict[str, Any] | None,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    if not isinstance(signal, dict):
        return signal
    out = dict(signal)
    out["validity"] = assess_signal_validity(signal, snap, now=now)
    return out
