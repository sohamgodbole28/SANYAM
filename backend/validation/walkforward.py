"""Locked-parameter walk-forward validation.

No parameter tuning happens here. The profiles are fixed; the function splits
sessions chronologically, evaluates the same locked profile on train and test,
and reports whether the test sample is large enough to mean anything.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from backend.market.calendar import IST
from backend.quant.engine import DEFAULT_CONSTRAINTS
from backend.replay.practice import run_practice

LOCK_VERSION = "2026-12-13.1"

LOCKED_PROFILES: dict[str, dict[str, Any]] = {
    "balanced": {
        "label": "Balanced",
        "context_mode": True,
        "min_confluence": 8,
        "sl_pct": 12.0,
        "target_pct": 20.0,
        "sentiment_gate": True,
        "ai_policy": "advisory",
    },
    "loss_control": {
        "label": "Loss-control",
        "context_mode": True,
        "min_confluence": 8,
        "sl_pct": 10.0,
        "target_pct": 22.0,
        "sentiment_gate": True,
        "ai_policy": "advisory",
    },
    "max_profit": {
        "label": "Max-profit",
        "context_mode": True,
        "min_confluence": 8,
        "sl_pct": 10.0,
        "target_pct": 25.0,
        "sentiment_gate": True,
        "ai_policy": "advisory",
    },
}


def _hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:12]


def lock_info() -> dict[str, Any]:
    return {
        "version": LOCK_VERSION,
        "created_at": "2026-12-13T00:00:00+05:30",
        "profiles": LOCKED_PROFILES,
        "note": "Parameters are frozen for validation. Changing them starts a new research version.",
    }


def _split(dataset_ids: list[str], train_sessions: int, dates: dict[str, str]) -> tuple[list[str], list[str]]:
    ordered = sorted(dataset_ids, key=lambda x: dates.get(x, x))
    if len(ordered) < 4:
        raise ValueError("Need at least 4 sessions for a walk-forward split.")
    train_n = max(1, min(int(train_sessions), len(ordered) - 1))
    return ordered[:train_n], ordered[train_n:]


def run_walkforward(
    dataset_ids: list[str],
    *,
    dates: dict[str, str],
    profile: str = "max_profit",
    train_sessions: int = 3,
    capital: float = 100_000.0,
    max_loss_per_trade: float = 3000.0,
    daily_max_loss: float = 8000.0,
    decision_mode: str = "5m",
) -> dict[str, Any]:
    if profile not in LOCKED_PROFILES:
        raise ValueError(f"Unknown locked profile: {profile}")
    if decision_mode not in {"5m", "1m", "hybrid"}:
        decision_mode = "5m"
    train_ids, test_ids = _split(dataset_ids, train_sessions, dates)
    locked = dict(LOCKED_PROFILES[profile])
    constraints = {
        **DEFAULT_CONSTRAINTS,
        **locked,
        "capital": float(capital),
        "budget": float(capital),
        "max_loss_per_trade": float(max_loss_per_trade),
        "daily_max_loss": float(daily_max_loss),
        "decision_mode": decision_mode,
    }
    train = run_practice(
        dataset_ids=train_ids, source="dataset", starting_cash=float(capital),
        constraints=constraints, save=False,
    )
    test = run_practice(
        dataset_ids=test_ids, source="dataset", starting_cash=float(capital),
        constraints=constraints, save=False,
    )
    tm = test["metrics"]
    trades = int(tm.get("trades") or 0)
    net = float(tm.get("net_pnl") or 0)
    pf = float(tm.get("profit_factor") or 0)
    win = float(tm.get("win_rate") or 0)
    dd = float((tm.get("max_drawdown") or {}).get("pct") or 0)
    if trades < 20:
        status = "insufficient-sample"
        verdict = f"Only {trades} out-of-sample trades. Need at least 20 before judging the edge."
    elif net > 0 and pf >= 1.5 and win >= 50 and dd <= 5:
        status = "validated"
        verdict = "Out-of-sample sample passed the minimum locked criteria."
    else:
        status = "not-validated"
        verdict = "Out-of-sample sample did not meet the locked profit/drawdown criteria."
    payload = {
        "generated_at": datetime.now(IST).isoformat(),
        "lock_version": LOCK_VERSION,
        "profile": profile,
        "profile_label": locked.get("label", profile),
        "decision_mode": decision_mode,
        "parameter_hash": _hash(constraints),
        "constraints": constraints,
        "train": {
            "dates": [dates.get(x) for x in train_ids],
            "metrics": train["metrics"],
            "daily": train["daily"],
        },
        "test": {
            "dates": [dates.get(x) for x in test_ids],
            "metrics": test["metrics"],
            "daily": test["daily"],
            "trades": test["trades"],
            "decisions": test["decisions"],
        },
        "status": status,
        "verdict": verdict,
        "note": "The test window is never used to choose or tune parameters.",
    }
    return payload
