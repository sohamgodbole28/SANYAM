"""Historical paper-trading practice runner.

Runs the exact production signal engine and the exact PaperBroker class over a
causal, point-in-time market session. No full-day high/low, future option OI,
future news or future candles are exposed to the engine.

Execution model:
  * signal is evaluated on a completed 5-minute bar at time t
  * order is sent at t+1 minute, filled at that minute's ask + 1 tick
  * stop/target are evaluated intrabar; SL is checked before TP (conservative)
  * MIS square-off at 15:20 IST
  * configurable maximum open positions; daily loss lock from realized paper P&L
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import math
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR
from backend.quant.engine import DEFAULT_CONSTRAINTS
from backend.market.calendar import IST, is_trading_day, previous_trading_day, session_phase
from backend.paper.broker import PaperBroker
from backend.quant.engine import generate_signal
from backend.quant.luxalgo import generate_luxalgo_signal
from backend.quant.microstructure import micro_momentum
from backend.quant.quality_policy import signal_auto_eligibility
from backend.replay.session import ReplaySession

log = logging.getLogger(__name__)
PRACTICE_FILE = DATA_DIR / "practice_last.json"
_last_result: dict[str, Any] | None = None


def _dates(n: int) -> list[date]:
    cur = previous_trading_day()
    out: list[date] = []
    while len(out) < n:
        if is_trading_day(cur):
            out.append(cur)
        cur -= timedelta(days=1)
    return list(reversed(out))


def _pct(a: float, b: float) -> float:
    return round((a - b) / b * 100, 2) if b else 0.0


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _daily_guard(
    day_trades: list[dict[str, Any]],
    daily_realized: float,
    daily_max_loss: float,
    max_trades: int,
    max_losses: int,
    entries_today: int = 0,
) -> tuple[bool, str | None]:
    """Intraday behavioural lock shared by replay and live.

    Order matters: a loss-cap lock is the strongest, then the trade-count cap,
    then the consecutive-loss guard. This prevents new entries only; existing
    positions are still managed by the broker's stop/target.
    """
    if daily_realized <= -abs(daily_max_loss):
        return True, "daily_loss"
    if max_trades and max(len(day_trades), entries_today) >= max_trades:
        return True, "max_trades"
    streak = 0
    for t in reversed(day_trades):
        if float(t.get("net_pnl") or 0) < 0:
            streak += 1
        else:
            break
    if max_losses and streak >= max_losses:
        return True, "loss_streak"
    return False, None


def _guard_label(reason: str | None) -> str | None:
    return {
        "daily_loss": "Daily loss cap reached. New entries are locked for today.",
        "max_trades": "Daily trade limit reached. New entries are locked for today.",
        "loss_streak": "Consecutive-loss guard tripped. New entries are locked for today.",
    }.get(reason or "")


def _resample_1m(candles: list[dict], minutes: int) -> list[dict]:
    """Resample causal 1m candles into N-minute buckets for exit momentum."""
    if minutes <= 1 or not candles:
        return candles
    buckets: dict[int, dict[str, Any]] = {}
    for c in candles:
        dt = datetime.fromtimestamp(c["t"], IST)
        day_start = dt.replace(hour=9, minute=15, second=0, microsecond=0)
        delta = max(int((dt - day_start).total_seconds() // 60), 0)
        bt = int(day_start.timestamp()) + (delta // minutes) * minutes * 60
        b = buckets.get(bt)
        if b is None:
            buckets[bt] = {"t": bt, "o": c["o"], "h": c["h"], "l": c["l"], "c": c["c"], "v": c["v"]}
        else:
            b["h"] = max(b["h"], c["h"])
            b["l"] = min(b["l"], c["l"])
            b["c"] = c["c"]
            b["v"] += c["v"]
    return [buckets[k] for k in sorted(buckets)]


def _apply_ai_size(signal: dict[str, Any], factor: float) -> float:
    """Reduce a paper contract after an AI downgrade. Returns the multiplier."""
    from backend.config import NIFTY_LOT_SIZE
    contract = signal.get("contract") or {}
    qty = int(contract.get("quantity") or 0)
    lot = int(NIFTY_LOT_SIZE)
    if qty < lot * 2:
        return 1.0
    new_qty = max(lot, (int(qty * factor) // lot) * lot)
    if new_qty >= qty:
        return 1.0
    scale = new_qty / qty
    contract["quantity"] = new_qty
    contract["lots"] = new_qty // lot
    contract["deployed_capital"] = round(float(contract.get("deployed_capital") or 0) * scale, 2)
    contract["max_loss"] = round(float(contract.get("max_loss") or 0) * scale, 2)
    target = contract.get("target") or {}
    if target:
        target["gross_profit"] = round(float(target.get("gross_profit") or 0) * scale, 2)
        target["net_profit"] = round(float(target.get("net_profit") or 0) * scale, 2)
        deployed = float(contract.get("premium") or 0) * new_qty
        target["net_pct"] = round(target["net_profit"] / deployed * 100, 2) if deployed else 0
    sizing = contract.get("sizing") or {}
    if sizing:
        sizing["lots"] = new_qty // lot
        sizing["quantity"] = new_qty
    signal.setdefault("ai", {})["size_multiplier"] = round(scale, 2)
    return scale


def _max_drawdown(equity: list[float]) -> dict[str, Any]:
    peak = -1e18
    max_dd = 0.0
    max_dd_pct = 0.0
    for v in equity:
        peak = max(peak, v)
        dd = peak - v
        if dd > max_dd:
            max_dd = dd
            max_dd_pct = dd / peak * 100 if peak else 0
    return {"amount": round(max_dd, 2), "pct": round(max_dd_pct, 3)}


def _confidence_buckets(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets = []
    for lo, hi in ((50, 59), (60, 69), (70, 79), (80, 89), (90, 100)):
        subset = [t for t in trades if lo <= int(t.get("confidence") or 0) <= hi]
        if subset:
            buckets.append({
                "bucket": f"{lo}-{hi}",
                "n": len(subset),
                "wins": sum(1 for t in subset if float(t.get("net_pnl") or 0) > 0),
                "win_rate": round(sum(1 for t in subset if float(t.get("net_pnl") or 0) > 0) / len(subset) * 100, 2),
                "avg_pnl": round(sum(float(t.get("net_pnl") or 0) for t in subset) / len(subset), 2),
            })
    return buckets


def _metrics(
    *,
    broker: PaperBroker,
    trades: list[dict[str, Any]],
    equity_curve: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
    daily: list[dict[str, Any]],
    starting_cash: float,
    charges_paid: float,
    constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    closed = trades
    wins = [t for t in closed if float(t.get("net_pnl") or 0) > 0]
    losses = [t for t in closed if float(t.get("net_pnl") or 0) <= 0]
    gross_win = sum(float(t.get("net_pnl") or 0) for t in wins)
    gross_loss = abs(sum(float(t.get("net_pnl") or 0) for t in losses))
    equity_vals = [float(e["equity"]) for e in equity_curve] or [starting_cash]
    dd = _max_drawdown(equity_vals)
    net = round(sum(float(t.get("net_pnl") or 0) for t in closed), 2)
    r_values = [float(t["r_multiple"]) for t in closed if t.get("r_multiple") is not None]
    holds = [int(t.get("hold_minutes") or 0) for t in closed]
    # Capture only makes sense for winners: how much of the favourable
    # excursion was actually banked after fees.
    captures = [
        float(t["net_pct"]) / float(t["mfe_pct"])
        for t in closed
        if float(t.get("net_pnl") or 0) > 0 and float(t.get("mfe_pct") or 0) > 0
    ]
    mfes = [float(t.get("mfe_pct") or 0) for t in closed]
    maes = [float(t.get("mae_pct") or 0) for t in closed]
    planned_sl = float((constraints or {}).get("sl_pct") or 12)
    gap_losses = [t for t in closed if float(t.get("net_pct") or 0) < -1.25 * planned_sl]
    signals = [d for d in decisions if d.get("action", "").startswith("BUY")]
    taken = [d for d in decisions if d.get("taken")]
    skips = Counter(d.get("skip_reason") for d in decisions if d.get("skip_reason"))
    per_setup: dict[str, dict[str, Any]] = {}
    for t in closed:
        key = t.get("setup_name") or "Unknown"
        row = per_setup.setdefault(key, {"n": 0, "wins": 0, "pnl": 0.0, "r_sum": 0.0})
        row["n"] += 1
        row["wins"] += 1 if float(t.get("net_pnl") or 0) > 0 else 0
        row["pnl"] += float(t.get("net_pnl") or 0)
        row["r_sum"] += float(t.get("r_multiple") or 0)
    for k, row in per_setup.items():
        row["win_rate"] = round(row["wins"] / row["n"] * 100, 2) if row["n"] else None
        row["avg_pnl"] = round(row["pnl"] / row["n"], 2) if row["n"] else None
        row["avg_r"] = round(row["r_sum"] / row["n"], 2) if row["n"] else None
    per_source: dict[str, dict[str, Any]] = {}
    for d in daily:
        row = per_source.setdefault(d["source"], {"days": 0, "trades": 0, "pnl": 0.0})
        row["days"] += 1
        row["trades"] += d["trades"]
        row["pnl"] += d["net_pnl"]
    for row in per_source.values():
        row["pnl"] = round(row["pnl"], 2)
    per_tier: dict[str, dict[str, Any]] = {}
    for t in closed:
        tier = ((t.get("confluence") or {}).get("tier")) or "n/a"
        row = per_tier.setdefault(tier, {"n": 0, "wins": 0, "pnl": 0.0})
        row["n"] += 1
        row["wins"] += 1 if float(t.get("net_pnl") or 0) > 0 else 0
        row["pnl"] += float(t.get("net_pnl") or 0)
    for row in per_tier.values():
        row["pnl"] = round(row["pnl"], 2)
        row["win_rate"] = round(row["wins"] / row["n"] * 100, 2) if row["n"] else None
    confluence_scores = [
        float((t.get("confluence") or {}).get("score"))
        for t in closed if (t.get("confluence") or {}).get("score") is not None
    ]
    return {
        "trades": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 2) if closed else None,
        "net_pnl": net,
        "return_pct": round(net / starting_cash * 100, 2) if starting_cash else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "expectancy": round(net / len(closed), 2) if closed else None,
        "avg_winner": round(gross_win / len(wins), 2) if wins else None,
        "avg_loser": round(-gross_loss / len(losses), 2) if losses else None,
        "avg_r": round(sum(r_values) / len(r_values), 2) if r_values else None,
        "total_r": round(sum(r_values), 2) if r_values else None,
        "avg_hold_minutes": round(sum(holds) / len(holds), 1) if holds else None,
        "avg_mfe_pct": round(sum(mfes) / len(mfes), 2) if mfes else None,
        "avg_mae_pct": round(sum(maes) / len(maes), 2) if maes else None,
        "avg_mfe_capture": round(sum(captures) / len(captures), 2) if captures else None,
        "avg_mfe_capture_label": "winners: net% / MFE%",
        "gap_through_stops": len(gap_losses),
        "decision_points": len(decisions),
        "max_drawdown": dd,
        "charges_paid": round(charges_paid, 2),
        "ending_equity": round(float(broker.account().get("equity") or starting_cash), 2),
        "starting_cash": starting_cash,
        "sessions": len(daily),
        "trades_per_session": round(len(closed) / len(daily), 2) if daily else None,
        "no_trade_sessions": sum(1 for d in daily if d["trades"] == 0),
        "signals_generated": len(signals),
        "signals_taken": len(taken),
        "take_rate": round(len(taken) / len(signals) * 100, 2) if signals else None,
        "skip_reasons": dict(skips),
        "per_setup": per_setup,
        "per_source": per_source,
        "per_confluence": per_tier,
        "avg_confluence": round(sum(confluence_scores) / len(confluence_scores), 1) if confluence_scores else None,
        "calibration": _confidence_buckets(closed),
    }


def run_practice(
    days: int = 10,
    source: str = "auto",
    starting_cash: float = 100_000.0,
    constraints: dict[str, Any] | None = None,
    save: bool = True,
    dataset_ids: list[str] | None = None,
    use_ai: bool = False,
    ai_settings: dict[str, Any] | None = None,
    engine_mode: str = "sanyam",
    lux_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    global _last_result
    engine_mode = str(engine_mode or "sanyam").lower()
    if engine_mode not in {"sanyam", "luxalgo"}:
        engine_mode = "sanyam"
    engine_label = "LuxAlgo SMC" if engine_mode == "luxalgo" else "Sanyam Engine"
    if engine_mode == "luxalgo":
        # LuxAlgo SMC is deterministic; never run the Sanyam AI audit in replay.
        use_ai = False
    raw_constraints = dict(constraints or {})
    cons = {**DEFAULT_CONSTRAINTS, **raw_constraints}
    # One global mode is the source of truth. Explicit old-style overrides are
    # still honoured for API compatibility.
    if "decision_mode" in raw_constraints:
        mode = str(raw_constraints.get("decision_mode") or "5m").lower()
        if mode not in {"5m", "1m", "hybrid", "custom"}:
            mode = "5m"
        cons["decision_mode"] = mode
        if mode == "1m":
            minutes, confirm = 1, "none"
        elif mode == "5m":
            minutes, confirm = 5, "none"
        elif mode == "hybrid":
            minutes, confirm = int(raw_constraints.get("decision_minutes") or 5), "1m"
        else:  # custom
            minutes = int(raw_constraints.get("decision_minutes") or 5)
            confirm = "1m" if raw_constraints.get("entry_confirmation") == "1m" else "none"
        cons["decision_minutes"] = max(1, min(15, minutes))
        cons["entry_confirmation"] = confirm
    cons["capital"] = float(starting_cash)
    broker = PaperBroker(":memory:", book=f"practice-{uuid.uuid4().hex[:8]}", starting_cash=float(starting_cash), slippage_ticks=1)
    data_quality: list[dict[str, Any]] = []
    sessions: list[Any] = []
    if dataset_ids:
        from backend.replay.dataset_session import DatasetSession
        for ds_id in dataset_ids:
            try:
                sessions.append(DatasetSession(ds_id))
            except Exception as exc:
                log.warning("practice: dataset %s failed: %s", ds_id, exc)
                data_quality.append({"date": ds_id, "source": "dataset", "scenario": "error",
                                     "bars": 0, "note": str(exc), "option_surface": "n/a"})
    else:
        for d0 in _dates(int(days)):
            try:
                sessions.append(ReplaySession(d0.isoformat(), source))
            except Exception as exc:
                log.warning("practice: session %s failed: %s", d0, exc)
    # Always replay chronologically, regardless of the order the caller supplied.
    sessions.sort(key=lambda sess: sess.d)
    dates = [sess.d for sess in sessions]
    decisions: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []
    daily: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    trade_context: dict[int, dict[str, Any]] = {}
    charges_paid = 0.0
    ai_counts: Counter = Counter()
    ai_ready = False
    ai_provider_error: str | None = None
    if use_ai and ai_settings:
        try:
            from backend.ai.providers import ProviderError, resolve
            for role in ("deep", "fast"):
                cfg = ai_settings.get(role) or {}
                if not cfg:
                    continue
                try:
                    resolve(cfg)
                    ai_ready = True
                    break
                except ProviderError as exc:
                    ai_provider_error = str(exc)
        except Exception as exc:
            ai_provider_error = f"{type(exc).__name__}: {exc}"
    ai_available = ai_ready
    ai_errors = 0
    ai_calls = 0
    max_ai_calls = max(1, int(cons.get("ai_max_calls") or 4))
    ai_budget_seconds = max(30, int(cons.get("ai_budget_seconds") or 240))
    ai_started = time.monotonic()
    ai_budget_exhausted = False

    for session in sessions:
        d = session.d
        n = len(session.candles)
        if n < 60:
            continue
        day_signals = 0
        day_taken = 0
        day_skip = Counter()
        day_trade_ids: list[int] = []
        last_entry_by_key: dict[str, datetime] = {}
        daily_realized = broker.realized_today(d.isoformat())
        square_index = min(n - 1, 365)  # 15:20 IST
        cadence = max(1, min(int(cons.get("decision_minutes") or 5), 15))
        # Decisions at the end of each completed cadence bucket. The engine
        # still evaluates the completed 5m/15m structure; 1m only makes the
        # decision/entry cadence finer.
        decision_indices = list(range(15, n, cadence))
        snap: dict[str, Any] | None = None
        for i in range(15, n):
            if i == square_index:
                for pos in broker.positions(open_only=True):
                    q = session.quote(i, float(pos["strike"]), pos["option_type"])
                    if q:
                        broker.close_position(
                            int(pos["id"]), q,
                            datetime.fromtimestamp(session.bar(i)["t"], IST).isoformat(),
                            "SQUARE_OFF",
                        )
            # mark open positions every minute with the causal quote and bar
            open_positions = broker.positions(open_only=True)
            if open_positions:
                quotes = {}
                bars = {}
                for pos in open_positions:
                    ctx = trade_context.get(int(pos["id"]))
                    # Do not manage a position on the same 1-minute bar used as
                    # its fill: fills are at that bar's quote close, so using the
                    # bar's full high/low would be a lookahead.
                    if ctx and i <= int(ctx.get("entry_index", -1)):
                        continue
                    q = session.quote(i, float(pos["strike"]), pos["option_type"])
                    if q:
                        quotes[int(pos["id"])] = q
                        ob = session.option_bar(i, float(pos["strike"]), pos["option_type"])
                        if ob:
                            bars[int(pos["id"])] = ob
                if quotes:
                    # Completed candles only: the same bar's own high/low is
                    # already handled by the broker's `bars` argument.
                    mom_min = max(1, min(int(cons.get("momentum_minutes") or 1), 15))
                    if mom_min > 1:
                        mom_bars = _resample_1m(session.candles[:i + 1], mom_min)
                        micro = micro_momentum(mom_bars[-4:], 3)
                    else:
                        micro = micro_momentum(session.candles[max(0, i - 3):i + 1], 3)
                    broker.mark_to_market(
                        quotes,
                        now=datetime.fromtimestamp(session.bar(i)["t"], IST).isoformat(),
                        session=session_phase(datetime.fromtimestamp(session.bar(i)["t"], IST)),
                        bars=bars,
                        square_off_minutes=5,
                        breakeven_trigger_pct=float(cons.get("breakeven_trigger_pct") or 0),
                        breakeven_lock_pct=float(cons.get("breakeven_lock_pct") or 0),
                        trail_pct=float(cons.get("trail_pct") or 0),
                        max_hold_minutes=int(cons.get("max_hold_minutes") or 0),
                        profit_lock_trigger_pct=float(cons.get("profit_lock_trigger_pct") or 0),
                        profit_lock_giveback_pct=float(cons.get("profit_lock_giveback_pct") or 0),
                        momentum_exit=bool(cons.get("momentum_exit")),
                        momentum_min_profit_pct=float(cons.get("momentum_min_profit_pct") or 0),
                        momentum_score_min=float(cons.get("momentum_score_min") or 0.10),
                        micro_direction=micro.get("direction"),
                        micro_score=float(micro.get("score") or 0),
                    )
            # entry/exit bookkeeping after protective exits
            open_ids = {int(p["id"]) for p in broker.positions(open_only=True)}
            for pid in list(trade_context):
                if pid not in open_ids:
                    # position closed; collect it
                    closed = broker.get_position(pid)
                    if closed and closed["status"] == "CLOSED":
                        ctx = trade_context.pop(pid)
                        trade = _trade_record(closed, ctx, session)
                        trades.append(trade)
                        day_trade_ids.append(pid)
                        charges_paid += float(closed.get("entry_charges") or 0) + float(closed.get("exit_charges") or 0)
            # avoid reusing stale day_signal counters
            if i not in decision_indices:
                continue
            snap = session.snapshot(i)
            bar_dt = datetime.fromtimestamp(session.bar(i)["t"], IST)
            daily_realized = broker.realized_today(d.isoformat())
            day_trades = [t for t in trades if t.get("date") == d.isoformat()]
            daily_locked, guard_reason = _daily_guard(
                day_trades,
                daily_realized,
                float(cons.get("daily_max_loss") or 8000),
                int(cons.get("max_trades_per_day") or 0),
                int(cons.get("max_consecutive_losses") or 0),
                entries_today=day_taken,
            )
            if engine_mode == "luxalgo":
                sig = generate_luxalgo_signal(
                    snap, cons, lux_config or {},
                    daily_locked=daily_locked,
                    daily_lock_reason=_guard_label(guard_reason),
                )
            else:
                sig = generate_signal(
                    snap, cons, daily_locked=daily_locked,
                    daily_lock_reason=_guard_label(guard_reason),
                )
            ai_info: dict[str, Any] | None = None
            can_audit = (
                ai_calls < max_ai_calls and
                (time.monotonic() - ai_started) < ai_budget_seconds
            )
            if (use_ai and ai_settings and sig.get("action", "").startswith("BUY")
                    and not daily_locked and not can_audit):
                ai_budget_exhausted = True
                ai_info = {
                    "enabled": ai_ready,
                    "verdict": "SKIPPED",
                    "confidence_adjustment": 0,
                    "confidence_before": sig.get("confidence"),
                    "confidence_after": sig.get("confidence"),
                    "grounded": True,
                    "veto": False,
                    "event_risk": None,
                    "key_risk": f"AI audit cap reached ({max_ai_calls} calls / {ai_budget_seconds}s).",
                    "error": None,
                    "nodes_ok": 0,
                    "nodes_total": 0,
                    "policy": str(cons.get("ai_policy") or "advisory"),
                    "skipped_budget": True,
                }
            elif (use_ai and ai_settings and sig.get("action", "").startswith("BUY")
                    and not daily_locked):
                ai_calls += 1
                try:
                    from backend.ai.pipeline import run_pipeline
                    sig = asyncio.run(run_pipeline(
                        snap, sig, ai_settings,
                        daily_locked=daily_locked,
                        daily_lock_reason=_guard_label(guard_reason),
                    ))
                except Exception as exc:
                    log.warning("practice AI audit failed: %s", exc)
                    sig.setdefault("ai", {})["error"] = f"{type(exc).__name__}: {exc}"
                raw_ai = sig.get("ai") or {}
                if raw_ai.get("enabled"):
                    ai_available = True
                verdict = str(raw_ai.get("verdict") or "")
                nodes = raw_ai.get("nodes") or []
                if raw_ai.get("enabled") and nodes and not any(n.get("ok") for n in nodes):
                    verdict = "ERROR"
                    ai_errors += 1
                if verdict:
                    ai_counts[verdict] += 1
                ai_info = {
                    "enabled": bool(raw_ai.get("enabled")),
                    "verdict": verdict or ("IDLE" if not raw_ai.get("enabled") else "CONFIRM"),
                    "confidence_adjustment": raw_ai.get("confidence_adjustment"),
                    "confidence_before": raw_ai.get("confidence_before"),
                    "confidence_after": raw_ai.get("confidence_after"),
                    "grounded": raw_ai.get("grounded"),
                    "veto": bool(raw_ai.get("veto")),
                    "event_risk": raw_ai.get("event_risk"),
                    "key_risk": raw_ai.get("key_risk"),
                    "error": raw_ai.get("error"),
                    "nodes_ok": sum(1 for n in nodes if n.get("ok")),
                    "nodes_total": len(nodes),
                }
                policy = str(cons.get("ai_policy") or "advisory")
                ai_info["policy"] = policy
                if ai_info.get("verdict") == "DOWNGRADE":
                    if policy == "veto_downgrade":
                        sig["original_action"] = sig.get("action")
                        sig["action"] = "NO_TRADE"
                        sig["no_trade_reasons"] = [
                            f"AI downgrade veto: {ai_info.get('key_risk') or 'the auditor downgraded this setup.'}"
                        ]
                        ai_info["veto"] = True
                    elif policy == "half_size":
                        _apply_ai_size(sig, 0.5)
            if engine_mode == "luxalgo":
                ai_info = {
                    "enabled": False,
                    "verdict": "SKIPPED",
                    "confidence_adjustment": 0,
                    "confidence_before": sig.get("confidence"),
                    "confidence_after": sig.get("confidence"),
                    "grounded": True,
                    "veto": False,
                    "event_risk": None,
                    "key_risk": "LuxAlgo SMC deterministic replay: AI audit disabled.",
                    "error": None,
                    "nodes_ok": 0,
                    "nodes_total": 0,
                    "policy": "disabled",
                }
            day_signals += 1 if sig.get("action", "").startswith("BUY") else 0
            info = session.decision_info(snap)
            decision = {
                "ts": bar_dt.isoformat(),
                "date": d.isoformat(),
                "time": bar_dt.strftime("%H:%M"),
                "engine_mode": engine_mode,
                "engine_label": engine_label,
                "action": sig.get("action"),
                "confidence": sig.get("confidence"),
                "setup": (sig.get("setup") or {}).get("name"),
                "setup_id": (sig.get("setup") or {}).get("setup_id"),
                "contract": (sig.get("contract") or {}).get("contract_label"),
                "strike": (sig.get("contract") or {}).get("strike"),
                "option_type": (sig.get("contract") or {}).get("option_type"),
                "reference_price": (sig.get("contract") or {}).get("premium"),
                "confidence_raw": sig.get("confidence_raw") or sig.get("confidence"),
                "quality_score": sig.get("quality_score", sig.get("raw_score")),
                "quality_tier": sig.get("quality_tier"),
                "quality_passed": sig.get("quality_passed"),
                "quality_total": sig.get("quality_total"),
                "high_quality_advisory": bool(sig.get("high_quality_advisory")),
                "small_target": sig.get("small_target") if isinstance(sig.get("small_target"), dict) else None,
                "auto_eligible": False,
                "advisory_auto_eligible": False,
                "auto_eligibility_reason": None,
                "ai": ai_info,
                "rationale": (sig.get("rationale") or [])[:3],
                "confluence": sig.get("confluence"),
                "context": sig.get("context") or {},
                "no_trade_reasons": (sig.get("no_trade_reasons") or [])[:2],
                "info": info,
                "taken": False,
                "skip_reason": guard_reason if daily_locked else None,
                "source": session.source,
                "scenario": session.data.get("scenario"),
            }
            auto_ok, auto_reason = signal_auto_eligibility(sig, cons)
            advisory_sig = sig.get("confirmed", True) is False or sig.get("call_tier") == "advisory"
            decision["auto_eligible"] = bool(str(sig.get("action") or "").startswith("BUY") and auto_ok)
            decision["advisory_auto_eligible"] = bool(
                str(sig.get("action") or "").startswith("BUY") and advisory_sig and auto_ok
            )
            decision["auto_eligibility_reason"] = auto_reason
            if sig.get("action", "").startswith("BUY") and sig.get("contract"):
                contract = sig["contract"]
                open_positions = broker.positions(open_only=True)
                max_open = max(1, int(cons.get("max_open_positions") or 1))
                same_contract_open = any(
                    abs(float(p.get("strike") or 0) - float(contract.get("strike") or 0)) < 1e-6
                    and str(p.get("option_type") or "").upper() == str(contract.get("option_type") or "").upper()
                    and str(p.get("expiry") or "") == str(contract.get("expiry") or "")
                    for p in open_positions
                )
                cooldown_key = f"{decision['setup_id']}:{contract.get('strike')}"
                last_entry = last_entry_by_key.get(cooldown_key)
                cooldown_seconds = (
                    300.0 if engine_mode == "luxalgo" else
                    max(30.0, _f(cons.get("small_target_cooldown_minutes"), 3.0) * 60.0)
                    if cons.get("small_target_enabled") else 1200.0
                )
                if daily_locked:
                    decision["skip_reason"] = guard_reason or "daily_loss_lock"
                elif not auto_ok:
                    decision["skip_reason"] = "advisory_not_auto_eligible"
                elif len(open_positions) >= max_open:
                    decision["skip_reason"] = "max_open_positions"
                elif same_contract_open:
                    decision["skip_reason"] = "same_contract_open"
                elif last_entry and (bar_dt - last_entry).total_seconds() < cooldown_seconds:
                    decision["skip_reason"] = "same_setup_cooldown"
                else:
                    confirm = str(cons.get("entry_confirmation") or "none")
                    fill_i = i + (2 if confirm == "1m" else 1)
                    if fill_i >= n:
                        decision["skip_reason"] = "no_next_minute_quote"
                    else:
                        confirm_ok = True
                        if confirm == "1m":
                            cb = session.bar(i + 1)
                            direction = "bullish" if contract["option_type"] == "CE" else "bearish"
                            rng = max(float(cb["h"]) - float(cb["l"]), 1e-9)
                            close_loc = (float(cb["c"]) - float(cb["l"])) / rng
                            direction_ok = float(cb["c"]) > float(cb["o"]) if direction == "bullish" else float(cb["c"]) < float(cb["o"])
                            location_ok = close_loc >= 0.5 if direction == "bullish" else close_loc <= 0.5
                            micro = micro_momentum(session.candles[max(0, i - 1):i + 2], 3)
                            micro_ok = micro.get("direction") in {direction, "neutral"} or abs(float(micro.get("score") or 0)) <= 0.02
                            confirm_ok = bool(direction_ok and location_ok and micro_ok)
                            decision["confirmation"] = {
                                "time": datetime.fromtimestamp(cb["t"], IST).strftime("%H:%M"),
                                "passed": confirm_ok,
                                "close": round(float(cb["c"]), 2),
                                "direction_ok": bool(direction_ok),
                                "location_ok": bool(location_ok),
                                "micro": micro.get("direction"),
                            }
                            if not confirm_ok:
                                decision["skip_reason"] = "1m_confirmation_failed"
                        if confirm_ok:
                            q = session.quote(fill_i, float(contract["strike"]), contract["option_type"])
                            if not q:
                                decision["skip_reason"] = "missing_execution_quote"
                            else:
                                zone_high = float((sig.get("entry_zone") or {}).get("high") or contract.get("premium") or 0) * 1.01
                                if zone_high and float(q["ask"]) > zone_high:
                                    decision["skip_reason"] = "price_ran_away"
                                elif not q["bid"] or q["ask"] <= q["bid"]:
                                    decision["skip_reason"] = "no_two_sided_quote"
                                elif float(q.get("spread_pct") or 0) > float(cons.get("max_spread_pct") or 1.5):
                                    decision["skip_reason"] = "spread_gate"
                                else:
                                    res = broker.open_from_signal(
                                        {**sig, "id": None},
                                        q,
                                        now=datetime.fromtimestamp(session.bar(fill_i)["t"], IST).isoformat(),
                                        meta_extra={"practice": True, "signal_price": contract.get("premium"),
                                                    "signal_ts": bar_dt.isoformat(),
                                                    "decision_info": info,
                                                    "entry_confirmation": confirm},
                                    )
                                    if res.get("ok"):
                                        decision["taken"] = True
                                        decision["skip_reason"] = None
                                        decision["fill_price"] = res["fill_price"]
                                        day_taken += 1
                                        pid = int(res["position_id"])
                                        trade_context[pid] = {
                                            "decision": decision,
                                            "signal": {
                                                "action": sig.get("action"),
                                                "confidence": sig.get("confidence"),
                                                "setup_name": decision["setup"],
                                                "setup_id": decision["setup_id"],
                                                "premium": contract.get("premium"),
                                                "ask": contract.get("ask"),
                                                "entry_zone": sig.get("entry_zone"),
                                                "rationale": (sig.get("rationale") or [])[:3],
                                                "invalidation": sig.get("invalidation"),
                                                "ai": ai_info,
                                                "confluence": sig.get("confluence"),
                                                "context": sig.get("context"),
                                            },
                                            "entry_index": fill_i,
                                        }
                                        last_entry_by_key[cooldown_key] = bar_dt
                                    else:
                                        decision["skip_reason"] = "broker_reject"
                                        decision["broker_error"] = res.get("error")
                                        day_skip["broker_reject"] += 1
            else:
                day_skip[(decision["no_trade_reasons"] or ["no_setup"])[0][:80]] += 1
            if decision.get("skip_reason"):
                day_skip[decision["skip_reason"]] += 1
            decisions.append(decision)
            # equity at each decision boundary
            marks = {int(p["id"]): (session.quote(i, float(p["strike"]), p["option_type"]) or {}) for p in broker.positions(open_only=True)}
            acct = broker.account(marks)
            equity_curve.append({
                "ts": bar_dt.isoformat(), "date": d.isoformat(), "time": bar_dt.strftime("%H:%M"),
                "equity": acct["equity"], "cash": acct["cash"], "realized": acct["realized_pnl"],
                "unrealized": acct["unrealized_pnl"], "open_positions": acct["open_positions"],
            })
        # close any residual position at the last bar
        for pos in broker.positions(open_only=True):
            q = session.quote(n - 1, float(pos["strike"]), pos["option_type"])
            if q:
                broker.close_position(int(pos["id"]), q, datetime.fromtimestamp(session.bar(n - 1)["t"], IST).isoformat(), "EOD")
        # collect any remaining closed positions
        for pid in list(trade_context):
            closed = broker.get_position(pid)
            if closed and closed["status"] == "CLOSED":
                ctx = trade_context.pop(pid)
                trade = _trade_record(closed, ctx, session)
                trades.append(trade)
                day_trade_ids.append(pid)
                charges_paid += float(closed.get("entry_charges") or 0) + float(closed.get("exit_charges") or 0)
        day_trades = [t for t in trades if t["date"] == d.isoformat()]
        day_pnl = round(sum(float(t["net_pnl"]) for t in day_trades), 2)
        day_source = session.source
        data_quality.append({
            "date": d.isoformat(), "source": day_source, "scenario": session.data.get("scenario"),
            "bars": n, "note": session.data.get("data_note"),
            "option_surface": (
                "archived real chain" if getattr(session, "_archive_chain", False) else
                "real intraday chain" if getattr(session, "_intraday", False) else "causal reconstructed"
            ),
            "dataset_id": getattr(session, "dataset_id", None),
            "dataset_name": (getattr(session, "dataset", {}) or {}).get("name"),
            "quality": (getattr(session, "dataset", {}) or {}).get("quality"),
        })
        daily.append({
            "date": d.isoformat(),
            "source": day_source,
            "scenario": session.data.get("scenario"),
            "bars": n,
            "signals": day_signals,
            "taken": day_taken,
            "trades": len(day_trades),
            "net_pnl": day_pnl,
            "realized_total": broker.realized_today(d.isoformat()),
            "equity_end": round(float(broker.account().get("equity") or starting_cash), 2),
            "spot_open": session.data["open"],
            "spot_close": session.candles[-1]["c"],
            "spot_move_pct": _pct(session.candles[-1]["c"], session.data["open"]),
            "skip_reasons": dict(day_skip),
            "data_note": session.data.get("data_note"),
            "info_policy": "5m decision close; next-minute fill; no future bars/OI/news",
        })

    # finish metrics
    marks = {}
    acct = broker.account(marks)
    if not equity_curve:
        equity_curve = [{"ts": datetime.now(IST).isoformat(), "equity": acct["equity"], "cash": acct["cash"],
                         "realized": acct["realized_pnl"], "unrealized": 0, "open_positions": 0}]
    metrics = _metrics(
        broker=broker, trades=trades, equity_curve=equity_curve, decisions=decisions,
        daily=daily, starting_cash=float(starting_cash), charges_paid=charges_paid,
        constraints=cons,
    )
    metrics["ai_requested"] = bool(use_ai)
    metrics["ai_enabled"] = bool(ai_ready)
    metrics["ai_audits"] = sum(ai_counts.values())
    metrics["ai_max_calls"] = max_ai_calls
    metrics["ai_budget_exhausted"] = ai_budget_exhausted
    metrics["ai_verdicts"] = dict(ai_counts)
    metrics["ai_errors"] = ai_errors
    metrics["engine_mode"] = engine_mode
    metrics["engine_label"] = engine_label
    sources = Counter(d["source"] for d in data_quality)
    result = {
        "generated_at": datetime.now(IST).isoformat(),
        "source_requested": "dataset" if dataset_ids else source,
        "engine_mode": engine_mode,
        "engine_label": engine_label,
        "sources": dict(sources),
        "sessions": len(daily),
        "days": len(sessions) if dataset_ids else int(days),
        "starting_cash": round(float(starting_cash), 2),
        "ending_equity": metrics["ending_equity"],
        "metrics": metrics,
        "daily": daily,
        "trades": trades,
        "decisions": decisions,
        "equity_curve": equity_curve,
        "data_quality": data_quality,
        "execution_model": {
            "decision_bar": f"completed {cons.get('decision_minutes') or 5}m close",
            "decision_minutes": cons.get("decision_minutes") or 5,
            "entry_confirmation": cons.get("entry_confirmation") or "none",
            "decision_mode": cons.get("decision_mode") or "5m",
            "fill": "next 1m ask/bid + 1 tick",
            "slippage_ticks": 1,
            "tick": 0.05,
            "sl_tp": "intrabar, SL checked before TP, gap-aware",
            "square_off": "15:20 IST",
            "positions": f"max {cons.get('max_open_positions') or 1} open",
            "charges": "full Indian F&O schedule per leg",
            "no_lookahead": "candles/OI/news sliced to decision time; prior-session pivots; prior-close VIX",
        },
        "constraints": cons,
        "ai": {
            "requested": bool(use_ai),
            "enabled": bool(ai_available),
            "provider": ((ai_settings or {}).get("deep") or {}).get("provider") if ai_settings else None,
            "model": ((ai_settings or {}).get("deep") or {}).get("model") if ai_settings else None,
            "verdicts": dict(ai_counts),
            "errors": ai_errors,
            "policy": str(cons.get("ai_policy") or "advisory"),
            "ready": ai_ready,
            "error": ai_provider_error,
            "audits": sum(ai_counts.values()),
            "max_calls": max_ai_calls,
            "budget_seconds": ai_budget_seconds,
            "budget_exhausted": ai_budget_exhausted,
        },
        "label": (
            ("Paper practice · imported dataset · " if dataset_ids else "Paper practice · causal historical replay · ")
            + (f"{engine_label} · " if engine_mode == "luxalgo" else "")
            + ", ".join(f"{k}:{v}" for k, v in sources.items())
        ),
    }
    # serialise JSON for UI
    try:
        result = json.loads(json.dumps(result, default=str))
    except Exception:
        pass
    if save:
        _last_result = result
        try:
            PRACTICE_FILE.write_text(json.dumps(result, default=str, indent=1))
        except Exception as exc:
            log.info("practice save failed: %s", exc)
    return result


def _trade_record(closed: dict[str, Any], ctx: dict[str, Any], session: ReplaySession) -> dict[str, Any]:
    meta = closed.get("meta") or {}
    signal = ctx.get("signal") or {}
    decision = ctx.get("decision") or {}
    entry = float(closed.get("avg_price") or 0)
    exit_px = float(closed.get("exit_price") or 0)
    qty = int(closed.get("qty") or 0)
    net = float(closed.get("realized_pnl") or 0)
    entry_ts = datetime.fromisoformat(closed["entry_ts"])
    exit_ts = datetime.fromisoformat(closed["exit_ts"]) if closed.get("exit_ts") else entry_ts
    risk_sl = float(closed.get("initial_sl") or meta.get("initial_sl") or closed.get("sl") or entry)
    planned_risk = max((entry - risk_sl) * qty, 1)
    mfe = float(closed.get("mfe_premium") or entry)
    mae = float(closed.get("mae_premium") or entry)
    net_pct = net / (entry * qty) * 100 if entry and qty else 0
    mfe_pct = (mfe - entry) / entry * 100 if entry else 0
    decision_info = signal.get("decision_info") or decision.get("info") or {}
    decision_ts = decision_info.get("info_cutoff")
    decision_time = None
    analysis_to_fill = None
    try:
        if decision_ts:
            dt = datetime.fromisoformat(decision_ts)
            decision_time = dt.strftime("%H:%M")
            analysis_to_fill = max(0, int((entry_ts - dt).total_seconds()))
    except Exception:
        pass
    return {
        "id": int(closed["id"]),
        "date": closed["entry_ts"][:10],
        "entry_ts": closed["entry_ts"],
        "exit_ts": closed.get("exit_ts"),
        "entry_time": entry_ts.strftime("%H:%M"),
        "decision_ts": decision_ts,
        "decision_time": decision_time,
        "analysis_to_fill_seconds": analysis_to_fill,
        "exit_time": exit_ts.strftime("%H:%M"),
        "hold_minutes": int((exit_ts - entry_ts).total_seconds() // 60),
        "contract": f"NIFTY {closed.get('expiry') or ''} {int(float(closed['strike']))} {closed['option_type']}",
        "strike": closed["strike"],
        "option_type": closed["option_type"],
        "qty": qty,
        "lots": closed.get("lots"),
        "entry": entry,
        "exit": exit_px,
        "sl": closed.get("sl"),
        "tp": closed.get("tp"),
        "reason": closed.get("exit_reason") or (closed.get("meta") or {}).get("exit_reason") or "CLOSE",
        "net_pnl": round(net, 2),
        "net_pct": round(net_pct, 2),
        "r_multiple": round(net / planned_risk, 2),
        "mfe_pct": round(mfe_pct, 2),
        "mae_pct": round((mae - entry) / entry * 100, 2) if entry else 0,
        "capture_ratio": round(net_pct / mfe_pct, 2) if mfe_pct > 0 else None,
        "entry_charges": round(float(closed.get("entry_charges") or 0), 2),
        "exit_charges": round(float(closed.get("exit_charges") or 0), 2),
        "confidence": signal.get("confidence") or decision.get("confidence"),
        "setup_name": signal.get("setup_name") or decision.get("setup"),
        "setup_id": signal.get("setup_id") or decision.get("setup_id"),
        "action": signal.get("action") or decision.get("action"),
        "signal_premium": signal.get("premium"),
        "fill_slippage": round(entry - float(signal.get("ask") or entry), 2) if signal.get("ask") else None,
        "decision_info": decision_info,
        "confirmation": decision.get("confirmation"),
        "confluence": signal.get("confluence"),
        "context": signal.get("context"),
        "ai": signal.get("ai"),
        "rationale": signal.get("rationale"),
        "engine_mode": decision.get("engine_mode") or signal.get("engine_mode") or "sanyam",
        "engine_label": decision.get("engine_label") or ("LuxAlgo SMC" if (decision.get("engine_mode") == "luxalgo") else "Sanyam Engine"),
        "scenario": session.data.get("scenario"),
        "source": session.source,
        "meta": meta,
    }


def latest_practice() -> dict[str, Any] | None:
    global _last_result
    if _last_result:
        return _last_result
    if PRACTICE_FILE.exists():
        try:
            _last_result = json.loads(PRACTICE_FILE.read_text())
            return _last_result
        except Exception:
            return None
    return None
