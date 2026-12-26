"""Signal orchestration, paper-trade monitoring, shadow resolution, analytics."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from backend.ai.pipeline import run_pipeline
from backend.market.calendar import IST
from backend.quant.engine import generate_signal, scan_summary
from backend.quant.optionchain import leg_for
from backend.quant.quality_policy import signal_auto_eligibility
from backend.quant.sizing import round_trip_charges
from backend.services.snapshot import build_snapshot
from backend.store import (
    close_paper_trade,
    daily_lock_state,
    get_settings,
    list_paper_trades,
    list_shadow_trades,
    list_signals,
    log_scan_event,
    resolve_shadow,
    save_signal,
    update_signal_ai,
)
from backend.ws import manager

log = logging.getLogger(__name__)


def _publish_live(signal: dict[str, Any], origin: str, persisted: bool) -> None:
    try:
        from backend.services.live_decision import set_latest
        set_latest(signal, origin, persisted)
    except Exception:
        pass


def annotate_strategy_switch(signal: dict[str, Any], paper_sessions_ref: Any = None) -> bool:
    """Mark a BUY call whose strategy differs from the previous persisted BUY.

    Returns True when a switch was detected. Safe to call once per persisted
    signal; compares only against saved signals, never fast probes.
    """
    try:
        cur_engine = str(signal.get("engine_mode") or "sanyam")
        cur_setup = signal.get("setup") or {}
        cur_id = cur_setup.get("setup_id")
        sig_id = signal.get("id")
        today = datetime.now(IST).date().isoformat()
        prev_buys = [
            x for x in list_signals(12, engine_mode=cur_engine)
            if str(x.get("action", "")).startswith("BUY")
            and (x.get("setup") or {}).get("setup_id")
            and x.get("id") != sig_id
            and not x.get("duplicate_of")
            and x.get("confirmed", True) is not False
            and x.get("call_tier") != "advisory"
            and str(x.get("created_at") or "")[:10] == today
        ]
        if not prev_buys or not cur_id:
            return False
        prev = prev_buys[0]
        prev_setup = prev.get("setup") or {}
        prev_id = prev_setup.get("setup_id")
        if prev_id == cur_id:
            return False
        signal["strategy_switch_from"] = {
            "signal_id": prev.get("id"),
            "setup_id": prev_id,
            "name": prev_setup.get("name") or prev_id,
        }
        note = (
            f"Adaptive switch: {prev_setup.get('name') or prev_id} -> "
            f"{cur_setup.get('name') or cur_id}."
        )
        warnings = list(signal.get("warnings") or [])
        if note not in warnings:
            warnings.append(note)
        signal["warnings"] = warnings
        ref = paper_sessions_ref
        if ref is None:
            try:
                from backend.services import paper_sessions as ref
            except Exception:
                ref = None
        if ref is not None:
            ref.log_event("strategy_switch", f"{prev_id} -> {cur_id}")
        return True
    except Exception as exc:
        log.debug("strategy switch check skipped: %s", exc)
        return False


async def execute_scan(
    pivot_ref: str = "spot",
    scenario: str | None = None,
    use_ai: bool = True,
    scan_id: str | None = None,
    sim_time: str | None = None,
    origin: str = "manual",
    persist: bool = True,
    fast: bool = False,
) -> dict[str, Any]:
    channel = f"scan:{scan_id}" if scan_id else None
    if fast:
        use_ai = False

    async def emit(event: dict[str, Any]) -> None:
        event = {**event, "ts": datetime.now(IST).isoformat()}
        if channel:
            await manager.broadcast(channel, event)

    if channel:
        await emit({"event": "scan_start", "pivot_ref": pivot_ref})

    try:
        from backend.services import paper_sessions
        paper_sessions.ensure_session()
    except Exception:
        paper_sessions = None

    settings = get_settings(redact=False)
    engine_settings = settings.get("engine") or {}
    engine_mode = str(engine_settings.get("mode") or "sanyam").lower()
    if engine_mode not in {"sanyam", "luxalgo"}:
        engine_mode = "sanyam"
    engine_label = "LuxAlgo SMC" if engine_mode == "luxalgo" else "Sanyam Engine"
    constraints = dict(settings.get("risk") or {})
    lock = daily_lock_state(float(constraints.get("daily_max_loss") or 8000))
    constraints["daily_locked"] = lock["locked"]

    await emit({"event": "node_start", "node": "snapshot", "message": "Building verified market snapshot…"})
    snap = await asyncio.to_thread(build_snapshot, pivot_ref, scenario, True, not fast, sim_time)
    await emit({"event": "node_done", "node": "snapshot", "source": snap["meta"]["source"],
                "spot": snap["spot"]["price"], "feed": snap["meta"]["feed_health"]})
    if engine_mode == "luxalgo":
        from backend.quant.luxalgo import generate_luxalgo_signal
        await emit({"event": "node_start", "node": "luxalgo_engine",
                    "message": "Evaluating LuxAlgo Smart Money Concepts structure, order blocks, FVG, liquidity and MTF levels…"})
        signal = await asyncio.to_thread(
            generate_luxalgo_signal, snap, constraints,
            engine_settings.get("luxalgo") or {},
            lock["locked"], lock.get("reason_label"),
        )
        await emit({"event": "node_done", "node": "luxalgo_engine",
                    "action": signal.get("action"), "confidence": signal.get("confidence"),
                    "setup": (signal.get("setup") or {}).get("name")})
        # LuxAlgo mode is explicitly independent from the Sanyam engine and
        # its AI adjustment layer. The deterministic SMC engine is final.
        signal["ai"] = {
            "enabled": False, "note": "LuxAlgo SMC mode: AI review disabled; deterministic SMC engine only.",
            "verdict": "SKIPPED", "grounded": True,
        }
        signal["market"] = signal.get("market") or {}
    else:
        await emit({"event": "node_start", "node": "quant_engine", "message": "Evaluating 9/21 EMA / VWAP / ADX / RSI scalping checklist…"})
        signal = await asyncio.to_thread(
            generate_signal, snap, constraints,
            daily_locked=lock["locked"],
            daily_lock_reason=lock.get("reason_label"),
        )
        await emit({"event": "node_done", "node": "quant_engine",
                    "action": signal.get("action"), "confidence": signal.get("confidence"),
                    "setup": (signal.get("setup") or {}).get("name")})

        if use_ai:
            signal = await run_pipeline(
                snap, signal, settings.get("ai") or {},
                daily_locked=lock["locked"],
                daily_lock_reason=lock.get("reason_label"),
                emit=emit,
            )
        else:
            signal["ai"] = {
                "enabled": False, "note": "AI disabled for this scan; deterministic engine only.",
                "verdict": "CONFIRM", "grounded": True,
            }

        signal["market"] = scan_summary(snap, signal)
    signal["engine_mode"] = engine_mode
    signal["engine_label"] = engine_label
    signal["scan_meta"] = {
        "scan_id": scan_id, "source": snap["meta"]["source"],
        "source_label": snap["meta"]["source_label"],
        "simulated": snap["meta"]["simulated"],
        "feed_health": snap["meta"]["feed_health"],
        "daily_lock": lock,
        "trigger": "instant" if fast else "candle_close",
        "generated_at": signal.get("generated_at"),
        "bar_complete": signal.get("bar_complete", True),
        "active_strategy": signal.get("active_strategy"),
        "confirmed": signal.get("confirmed"),
        "call_tier": signal.get("call_tier"),
        "confidence_level": signal.get("confidence_level"),
        "quality_score": signal.get("quality_score", signal.get("raw_score")),
        "quality_tier": signal.get("quality_tier"),
        "high_quality_advisory": bool(signal.get("high_quality_advisory")),
        "auto_eligible": signal.get("auto_eligible"),
        "advisory_auto_eligible": signal.get("advisory_auto_eligible"),
        "engine_mode": engine_mode,
        "engine_label": engine_label,
    }
    if fast:
        signal.setdefault("warnings", []).insert(
            0, "Fast scan: checked on the live feed; setups still use completed candles. The hard stop remains active."
        )
    # Attach a compact, chart-ready market snapshot for the UI to render the
    # exact context the signal was based on.
    signal["snapshot_brief"] = {
        "spot": snap["spot"],
        "futures": snap["futures"],
        "vix": snap["vix"],
        "pivots": snap["pivots"],
        "option_chain": {
            "expiry": snap["option_chain"].get("expiry"),
            "atm": snap["option_chain"].get("atm"),
            "pcr": snap["option_chain"].get("pcr"),
            "max_pain": snap["option_chain"].get("max_pain"),
            "walls": snap["option_chain"].get("walls"),
        },
        "event_risk": snap["event_risk"],
    }
    # --- Adaptive strategy handoff ------------------------------------
    # Every scan re-evaluates all enabled strategies. The switch note is only
    # computed when a call is about to be persisted, so 5-second fast probes do
    # not spam the audit log with the same handoff.
    if (
        persist
        and signal.get("action", "").startswith("BUY")
        and signal.get("contract")
        and signal.get("confirmed", True) is not False
        and signal.get("call_tier") != "advisory"
    ):
        annotate_strategy_switch(signal, paper_sessions)

    # --- Same-setup cooldown -------------------------------------------
    # Auto-scan every minute must not flood the journal with identical cards.
    # Reuse the active card for 15 minutes if action + setup + contract + the
    # active profile match.
    if signal.get("action", "").startswith("BUY") and signal.get("contract"):
        try:
            from datetime import datetime as _dt
            recent = list_signals(4, engine_mode=engine_mode)
            now_dt = _dt.now(IST).replace(tzinfo=None)
            for prev in recent:
                created = _dt.fromisoformat(str(prev.get("created_at") or "").replace("Z", ""))
                prev_constraints = prev.get("constraints") or {}
                new_constraints = signal.get("constraints") or {}
                profile_keys = [
                    "strategy_mode", "context_mode", "min_confluence", "min_confidence",
                    "scalp_timeframe", "scalp_target_points", "scalp_sl_points",
                    "scalp_htf_filter", "scalp_windows", "scalp_breakout_enabled",
                    "scalp_pullback_enabled", "scalp_orb_enabled", "scalp_orb30_enabled",
                    "scalp_h2_enabled", "scalp_vwap_enabled", "scalp_midday_box_enabled",
                    "scalp_allow_long", "scalp_allow_short", "scalp_min_adx",
                    "scalp_min_atr", "scalp_rsi_bull", "scalp_rsi_bear",
                    "scalp_htf_neutral_min_score", "advisory_min_confidence",
                    "show_advisory_calls", "advisory_auto_min_quality",
                    "advisory_high_quality_min", "small_target_enabled",
                    "small_target_net_profit", "small_target_max_loss",
                    "small_target_max_spread_ratio",
                ]
                same_profile = all(
                    (bool(prev_constraints.get(k)) if k == "context_mode" else prev_constraints.get(k))
                    == (bool(new_constraints.get(k)) if k == "context_mode" else new_constraints.get(k))
                    for k in profile_keys
                )
                if engine_mode == "luxalgo":
                    same_profile = (
                        same_profile
                        and prev_constraints.get("engine_mode") == new_constraints.get("engine_mode")
                        and prev_constraints.get("luxalgo") == new_constraints.get("luxalgo")
                    )
                prev_auto = (
                    bool(prev.get("auto_eligible"))
                    if prev.get("auto_eligible") is not None
                    else signal_auto_eligibility(prev, prev_constraints)[0]
                )
                cur_auto = (
                    bool(signal.get("auto_eligible"))
                    if signal.get("auto_eligible") is not None
                    else signal_auto_eligibility(signal, new_constraints)[0]
                )
                same = (
                    prev.get("status") == "ACTIVE"
                    and prev.get("action") == signal.get("action")
                    and (prev.get("setup") or {}).get("setup_id") == (signal.get("setup") or {}).get("setup_id")
                    and (prev.get("contract") or {}).get("strike") == (signal.get("contract") or {}).get("strike")
                    and (prev.get("contract") or {}).get("option_type") == (signal.get("contract") or {}).get("option_type")
                    and same_profile
                    and prev_auto == cur_auto
                )
                if same and (now_dt - created).total_seconds() < 900:
                    signal["duplicate_of"] = prev.get("id")
                    signal["cooldown_note"] = (
                        f"Same setup already active as signal #{prev.get('id')} at "
                        f"{created.strftime('%H:%M')} IST. Reusing the existing card (15-min cooldown)."
                    )
                    signal["id"] = prev.get("id")
                    if paper_sessions:
                        paper_sessions.log_feed(snap, signal, origin)
                        paper_sessions.log_decision(signal, origin, skip_reason="duplicate_signal")
                    _publish_live(signal, origin, True)
                    return signal
        except Exception as exc:
            log.debug("cooldown check skipped: %s", exc)

    if not persist:
        if paper_sessions:
            paper_sessions.log_feed(snap, signal, origin)
            paper_sessions.log_decision(signal, origin)
        signal["persisted"] = False
        _publish_live(signal, origin, False)
        return signal

    signal_id = await asyncio.to_thread(save_signal, signal)
    signal["id"] = signal_id
    await asyncio.to_thread(update_signal_ai, signal_id, signal)
    await asyncio.to_thread(log_scan_event, "scan", f"{signal['action']} {signal.get('confidence')}")
    if channel:
        await emit({"event": "scan_saved", "signal_id": signal_id})
    if paper_sessions:
        paper_sessions.log_feed(snap, signal, origin)
        paper_sessions.log_decision(signal, origin)
    _publish_live(signal, origin, True)
    return signal


def latest_market_brief() -> dict[str, Any]:
    snap = build_snapshot(include_news=True)
    return snap


def _option_price(snap: dict, trade: dict) -> float | None:
    payload = trade.get("payload")
    if isinstance(payload, str):
        import json
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}
    contract = (payload or {}).get("contract") or {}
    strike = contract.get("strike")
    opt = contract.get("option_type")
    chain = snap.get("option_chain") or {}
    if strike and opt:
        leg = leg_for(chain, float(strike), opt)
        if leg and leg.get("ltp"):
            return float(leg["ltp"])
    return None


async def monitor_paper_trades() -> dict[str, Any]:
    """Mark the live paper account and auto-close SL/TP/time. Resolve shadows."""
    from backend.services.paper_service import mark_live

    shadows = await asyncio.to_thread(list_shadow_trades, 100)
    pending_shadows = [s for s in shadows if s.get("status") == "PENDING"]
    broker_closed: list[dict[str, Any]] = []
    checked = 0
    try:
        from backend.services.market_context import current_snapshot
        snap = await asyncio.to_thread(current_snapshot, False, False)
        res = await asyncio.to_thread(mark_live, snap)
        broker_closed = res.get("closed") or []
        checked = int(res.get("checked") or 0)
    except Exception as exc:
        log.debug("paper mark failed: %s", exc)
    if pending_shadows:
        try:
            from backend.services.market_context import current_snapshot
            snap = await asyncio.to_thread(current_snapshot, False, False)
            for s in pending_shadows:
                created = datetime.fromisoformat(s["created_at"])
                age_s = (datetime.now(IST).replace(tzinfo=None) - created).total_seconds()
                ltp = _option_price(snap, s)
                entry = float(s.get("entry_price") or 0)
                target = float(s.get("target") or 0)
                sl = float(s.get("sl") or 0)
                if ltp is not None and target and ltp >= target:
                    await asyncio.to_thread(resolve_shadow, int(s["id"]), ltp, "TARGET")
                elif ltp is not None and sl and ltp <= sl:
                    await asyncio.to_thread(resolve_shadow, int(s["id"]), ltp, "SL")
                elif age_s > 6 * 3600 or (ltp is not None and age_s > 20 * 60):
                    await asyncio.to_thread(resolve_shadow, int(s["id"]), ltp or entry, "EXPIRED")
        except Exception as exc:
            log.debug("shadow mark failed: %s", exc)
    return {"checked": checked + len(pending_shadows), "closed": broker_closed}


def analytics() -> dict[str, Any]:
    from backend.paper.broker import live_broker
    broker_trades = live_broker().trade_history(300, closed_only=True)
    trades = list_paper_trades(300)
    closed = [
        {
            **(t.get("meta") or {}),
            "pnl": t.get("realized_pnl"),
            "entry_price": t.get("avg_price"),
            "exit_price": t.get("exit_price"),
            "qty": t.get("qty"),
            "payload": t.get("meta") or {},
            "status": "CLOSED",
            "realized_pnl": t.get("realized_pnl"),
            "entry_ts": t.get("entry_ts"),
            "exit_ts": t.get("exit_ts"),
        }
        for t in broker_trades
    ] or [t for t in trades if str(t.get("status", "")).startswith("CLOSED") or t.get("status") in {"TARGET", "SL", "MANUAL"}]
    wins = [t for t in closed if float(t.get("pnl") or 0) > 0]
    losses = [t for t in closed if float(t.get("pnl") or 0) <= 0]
    gross_win = sum(float(t.get("pnl") or 0) for t in wins)
    gross_loss = abs(sum(float(t.get("pnl") or 0) for t in losses))
    n = len(closed)
    stats = {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / n * 100, 2) if n else None,
        "total_pnl": round(sum(float(t.get("pnl") or 0) for t in closed), 2),
        "avg_win": round(gross_win / len(wins), 2) if wins else None,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else None,
        "expectancy": round((gross_win - gross_loss) / n, 2) if n else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "open_trades": len(live_broker().positions(open_only=True)),
    }
    shadows = list_shadow_trades(300)
    resolved = [s for s in shadows if s.get("status") == "RESOLVED" and s.get("pnl_pct") is not None]
    shadow_wins = [s for s in resolved if float(s.get("pnl_pct") or 0) > 0]
    shadow_stats = {
        "skipped": len(shadows),
        "resolved": len(resolved),
        "would_have_won": len(shadow_wins),
        "would_have_lost": len(resolved) - len(shadow_wins),
        "missed_winner_pct": round(len(shadow_wins) / len(resolved) * 100, 2) if resolved else None,
        "avg_pnl_pct": round(sum(float(s.get("pnl_pct") or 0) for s in resolved) / len(resolved), 2) if resolved else None,
        "note": "Skipped-signal counterfactual: measures whether dismissing a card saved or cost money.",
    }

    # Confidence calibration (Brier) from closed trades + backtest outcomes.
    backtest = analytics_backtest()
    outcomes = []
    for t in closed:
        payload = t.get("payload")
        import json
        try:
            payload = json.loads(payload) if isinstance(payload, str) else payload
        except Exception:
            payload = {}
        conf = int((payload or {}).get("confidence") or 0)
        if conf:
            outcomes.append((conf, 1 if float(t.get("pnl") or 0) > 0 else 0))
    for s in backtest.get("signals", []):
        outcomes.append((int(s.get("confidence") or 0), 1 if s.get("outcome") == "WIN" else 0))
    buckets = []
    for lo, hi in ((50, 59), (60, 69), (70, 79), (80, 89), (90, 100)):
        subset = [o for o in outcomes if lo <= o[0] <= hi]
        if subset:
            buckets.append({
                "bucket": f"{lo}-{hi}",
                "count": len(subset),
                "win_rate": round(sum(o[1] for o in subset) / len(subset) * 100, 2),
                "avg_confidence": round(sum(o[0] for o in subset) / len(subset), 2),
            })
    brier = round(sum((o[0] / 100 - o[1]) ** 2 for o in outcomes) / len(outcomes), 4) if outcomes else None

    attribution: dict[str, dict[str, Any]] = {}
    for s in backtest.get("signals", []):
        if s.get("outcome") not in {"WIN", "LOSS", "FLAT"}:
            continue
        key = s.get("setup_name") or "Unknown"
        a = attribution.setdefault(key, {"n": 0, "wins": 0, "pnl": 0.0})
        a["n"] += 1
        a["wins"] += 1 if s.get("outcome") == "WIN" else 0
        a["pnl"] += float(s.get("net_pnl") or 0)
    for k, a in attribution.items():
        a["win_rate"] = round(a["wins"] / a["n"] * 100, 2) if a["n"] else None
        a["avg_pnl"] = round(a["pnl"] / a["n"], 2) if a["n"] else None

    return {
        "live": stats,
        "shadow": shadow_stats,
        "calibration": {"buckets": buckets, "brier": brier, "samples": len(outcomes),
                        "note": "Lower Brier is better. Target < 0.20 for a calibrated signal."},
        "attribution": {"live_backtest": attribution, "backtest": backtest.get("stats", {}),
                        "window_days": backtest.get("days"), "label": backtest.get("label")},
        "recent_trades": closed[:10],
        "updated_at": datetime.now(IST).isoformat(),
    }


_backtest_cache: dict[str, Any] = {}
_backtest_lock = __import__("threading").Lock()


def analytics_backtest() -> dict[str, Any]:
    """Causal paper-practice attribution.

    The Signal Lab uses the same causal replay + genuine paper broker as the
    Practice tab, so its win rate/calibration cannot be inflated by future
    candles or scenario-labelled OI.
    """
    if _backtest_cache:
        return _backtest_cache
    with _backtest_lock:
        if _backtest_cache:
            return _backtest_cache
        from backend.replay.practice import run_practice
        try:
            settings = get_settings(redact=False)
            risk = settings.get("risk") or {}
            result = run_practice(
                days=20, source="simulator", starting_cash=float(risk.get("capital") or 100000),
                constraints=risk, save=False,
            )
            signals = []
            for t in result.get("trades", []):
                pnl = float(t.get("net_pnl") or 0)
                signals.append({
                    "outcome": "WIN" if pnl > 0 else ("LOSS" if pnl < 0 else "FLAT"),
                    "confidence": t.get("confidence"),
                    "setup_name": t.get("setup_name"),
                    "setup_id": t.get("setup_id"),
                    "net_pnl": pnl,
                    "net_pct": t.get("net_pct"),
                    "date": t.get("date"),
                    "entry_time": t.get("entry_time"),
                    "reason": t.get("reason"),
                })
            m = result.get("metrics") or {}
            stats = {**m, "total_net_pnl": m.get("net_pnl")}
            _backtest_cache.update({
                "signals": signals,
                "stats": stats,
                "days": 20,
                "label": "Causal paper practice · 20 sessions · next-minute fills + full charges",
                "practice": {
                    "trades": len(signals), "equity": result.get("equity_curve", [])[-5:],
                    "sources": result.get("sources"), "execution_model": result.get("execution_model"),
                },
            })
        except Exception as exc:
            log.warning("causal attribution practice failed: %s", exc)
            _backtest_cache.update({"signals": [], "stats": {}, "days": 0, "label": "unavailable"})
    return _backtest_cache


def set_analytics_backtest(result: dict[str, Any]) -> None:
    _backtest_cache.clear()
    _backtest_cache.update(result)


def refresh_analytics_backtest() -> dict[str, Any]:
    _backtest_cache.clear()
    return analytics_backtest()
