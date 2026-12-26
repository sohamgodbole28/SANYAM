"""Causal point-in-time replay for the chart.

This replaces the earlier scenario-labelled replay. The decision snapshot only
sees information available at the bar; execution goes through the same
PaperBroker used by live paper trading. Outcomes are displayed after the fact
but are never fed back into the decision.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from backend.market.calendar import IST, is_trading_day, previous_trading_day, session_phase
from backend.paper.broker import PaperBroker
from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal
from backend.quant.luxalgo import generate_luxalgo_signal
from backend.replay.session import ReplaySession
from backend.services.snapshot import resample

log = logging.getLogger(__name__)


def _stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [r for r in records if r.get("outcome") in {"WIN", "LOSS", "FLAT"}]
    wins = [r for r in closed if r["outcome"] == "WIN"]
    losses = [r for r in closed if r["outcome"] == "LOSS"]
    total = sum(float(r.get("net_pnl") or 0) for r in closed)
    gw = sum(float(r.get("net_pnl") or 0) for r in wins)
    gl = abs(sum(float(r.get("net_pnl") or 0) for r in losses))
    return {
        "trades": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 2) if closed else None,
        "total_net_pnl": round(total, 2),
        "avg_net_pnl": round(total / len(closed), 2) if closed else None,
        "expectancy": round(total / len(closed), 2) if closed else None,
        "avg_winner": round(gw / len(wins), 2) if wins else None,
        "avg_loser": round(-gl / len(losses), 2) if losses else None,
        "profit_factor": round(gw / gl, 2) if gl else None,
        "skipped": len([r for r in records if r.get("outcome") == "SKIPPED"]),
    }


def run_replay(day_iso: str | None = None, tf: str = "5m", source: str = "auto",
               dataset_id: str | None = None, engine_mode: str = "sanyam",
               lux_config: dict[str, Any] | None = None) -> dict[str, Any]:
    engine_mode = str(engine_mode or "sanyam").lower()
    if engine_mode not in {"sanyam", "luxalgo"}:
        engine_mode = "sanyam"
    engine_label = "LuxAlgo SMC" if engine_mode == "luxalgo" else "Sanyam Engine"
    if dataset_id:
        from backend.replay.dataset_session import DatasetSession
        session = DatasetSession(dataset_id)
        d = session.d
    else:
        if not day_iso:
            raise ValueError("Provide date or dataset_id")
        d = date.fromisoformat(day_iso)
        if not is_trading_day(d):
            d = previous_trading_day(d)
        session = ReplaySession(d.isoformat(), source)
    n = len(session.candles)
    tf_minutes = {"1m": 1, "3m": 3, "5m": 5, "15m": 15}.get(tf, 5)
    constraints = {**DEFAULT_CONSTRAINTS, "min_confidence": 62.0}
    signals: list[dict[str, Any]] = []
    last_key = None
    for i in range(15, n, 5):
        snap = session.snapshot(i)
        if engine_mode == "luxalgo":
            sig = generate_luxalgo_signal(snap, constraints, lux_config or {})
        else:
            sig = generate_signal(snap, constraints, daily_locked=False)
        if not sig.get("action", "").startswith("BUY") or not sig.get("contract"):
            continue
        contract = sig["contract"]
        setup = sig.get("setup") or {}
        key = (setup.get("setup_id"), setup.get("trigger_level", {}).get("name"), contract.get("strike"))
        if key == last_key:
            continue
        last_key = key
        decision_bar = session.bar(i)
        if i + 1 >= n:
            continue
        q = session.quote(i + 1, float(contract["strike"]), contract["option_type"])
        base = {
            "date": d.isoformat(),
            "engine_mode": engine_mode,
            "engine_label": engine_label,
            "scenario": session.data.get("scenario"),
            "source": session.source,
            "entry_time": session.bar(i + 1)["time"],
            "chart_time": decision_bar["t"],
            "setup_name": setup.get("name"),
            "setup_id": setup.get("setup_id"),
            "action": sig.get("action"),
            "confidence": int(sig.get("confidence") or 0),
            "strike": contract.get("strike"),
            "option_type": contract.get("option_type"),
            "spot": snap["spot"]["price"],
            "spot_at_signal": snap["spot"]["price"],
            "atr": setup.get("atr"),
            "trigger": (setup.get("trigger_level") or {}).get("name"),
            "reasons": (sig.get("rationale") or [])[:3],
            "blocked": [],
        }
        if not q:
            signals.append({**base, "outcome": "SKIPPED", "reason": "no_quote",
                            "entry_premium": contract.get("premium"), "exit_premium": None,
                            "net_pnl": 0, "net_pct": 0, "exit_time": None})
            continue
        zone_high = float((sig.get("entry_zone") or {}).get("high") or contract.get("premium") or 0) * 1.01
        if zone_high and float(q["ask"]) > zone_high:
            signals.append({**base, "outcome": "SKIPPED", "reason": "price_ran_away",
                            "entry_premium": q["ask"], "exit_premium": None,
                            "net_pnl": 0, "net_pct": 0, "exit_time": None})
            continue
        broker = PaperBroker(":memory:", book="replay", starting_cash=10_000_000, slippage_ticks=1)
        res = broker.open_from_signal(
            {**sig, "engine_mode": engine_mode, "id": None}, q,
            now=datetime.fromtimestamp(session.bar(i + 1)["t"], IST).isoformat(),
            meta_extra={"practice_chart": True, "engine_mode": engine_mode},
        )
        if not res.get("ok"):
            signals.append({**base, "outcome": "SKIPPED", "reason": "broker_reject",
                            "entry_premium": q["ask"], "exit_premium": None,
                            "net_pnl": 0, "net_pct": 0, "exit_time": None,
                            "broker_error": res.get("error")})
            continue
        pid = int(res["position_id"])
        exit_i = n - 1
        for j in range(i + 2, n):
            qj = session.quote(j, float(contract["strike"]), contract["option_type"])
            if not qj:
                continue
            ob = session.option_bar(j, float(contract["strike"]), contract["option_type"])
            now_j = datetime.fromtimestamp(session.bar(j)["t"], IST).isoformat()
            out = broker.mark_to_market(
                {pid: qj}, now=now_j,
                session=session_phase(datetime.fromtimestamp(session.bar(j)["t"], IST)),
                bars={pid: ob} if ob else None, square_off_minutes=5,
            )
            if out.get("closed"):
                exit_i = j
                break
        pos = broker.get_position(pid) or {}
        if pos.get("status") == "OPEN":
            qlast = session.quote(n - 1, float(contract["strike"]), contract["option_type"])
            if qlast:
                broker.close_position(
                    pid, qlast,
                    datetime.fromtimestamp(session.bar(n - 1)["t"], IST).isoformat(),
                    "EOD",
                )
                exit_i = n - 1
            pos = broker.get_position(pid) or {}
        pnl = float(pos.get("realized_pnl") or 0)
        entry = float(pos.get("avg_price") or res.get("fill_price") or 0)
        qty = int(pos.get("qty") or contract.get("quantity") or 1)
        signals.append({
            **base,
            "outcome": "WIN" if pnl > 0 else ("LOSS" if pnl < 0 else "FLAT"),
            "reason": pos.get("exit_reason") or "CLOSE",
            "entry_premium": round(entry, 2),
            "exit_premium": round(float(pos.get("exit_price") or entry), 2),
            "exit_time": session.bar(exit_i)["time"],
            "net_pnl": round(pnl, 2),
            "net_pct": round(pnl / (entry * qty) * 100, 2) if entry and qty else 0,
            "mfe_pct": round((float(pos.get("mfe_premium") or entry) - entry) / entry * 100, 2) if entry else 0,
            "mae_pct": round((float(pos.get("mae_premium") or entry) - entry) / entry * 100, 2) if entry else 0,
            "charges": round(float(pos.get("entry_charges") or 0) + float(pos.get("exit_charges") or 0), 2),
            "qty": qty,
        })
    return {
        "date": d.isoformat(),
        "engine_mode": engine_mode,
        "engine_label": engine_label,
        "scenario": session.data.get("scenario"),
        "timeframe": tf,
        "prior": session.data["prior"],
        "pivots": session.pivots["fib"],
        "candles": resample(session.candles, tf_minutes),
        "signals": signals,
        "stats": _stats(signals),
        "source": session.source,
        "label": (
            f"Imported dataset replay · {getattr(session, 'dataset', {}).get('name', dataset_id)}"
            if dataset_id else
            "Causal point-in-time replay · " + ("real Nifty 1m spot" if session.source == "yfinance" else "simulator")
        ) + (f" · {engine_label}" if engine_mode == "luxalgo" else ""),
        "note": (
            "Decisions use only bars/OI/news available at the bar; fills occur on the next minute through "
            "the same PaperBroker as live paper trading. Options are causally reconstructed."
        ),
        "data_note": session.data.get("data_note"),
        "dataset_id": dataset_id,
    }
