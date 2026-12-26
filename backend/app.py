"""NiftySignal FastAPI application.

Local-first, single-user decision-support terminal. There is no order-placement
endpoint anywhere in this application by design.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import time as _time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from backend.ai.providers import PROVIDER_INFO, list_models, test_connection
from backend.ai.persona import enrich_persona_validity, get_persona_history, get_persona_state, persona_loop, run_persona
from backend.services.auto_profile import auto_profile_loop
from backend.services.signal_validity import enrich_signal_validity
from backend.market.calendar import IST, nifty_expiries, session_phase
from backend.market.news import fetch_news
from backend.market.providers import market_service
from backend.market.feed_v3 import feed_v3
from backend.quant.optionchain import leg_for
from backend.services.backtest import run_replay
from backend.services.signals import (
    analytics,
    execute_scan,
    monitor_paper_trades,
    refresh_analytics_backtest,
)
from backend.services.snapshot import build_snapshot
from backend.services.paper_service import account_view, close_position, open_signal
from backend.services.autonomous import autonomous_loop
from backend.services.live_decision import get_latest
from backend.services.paper_sessions import (
    ensure_session,
    maybe_close_session,
    read_logs,
    recent_sessions,
    session_summary,
    set_paper_settings,
    start_session,
)
from backend.services.market_context import current_snapshot
from backend.paper.broker import live_broker, quote_from_snapshot
from backend.replay.practice import run_practice, latest_practice
from backend.datasets.store import (
    parse_dataset, save_dataset, list_datasets, load_dataset, delete_dataset,
    fetch_url_content, fetch_yahoo_dataset, fetch_upstox_dataset,
)
from backend.store import (
    create_paper_trade,
    daily_lock_state,
    ensure_db,
    get_settings,
    list_paper_trades,
    list_shadow_trades,
    list_signals,
    get_signal,
    log_scan_event,
    record_shadow,
    close_paper_trade,
    lock_daily,
    reset_daily_lock,
    save_settings,
)
from backend.ws import manager
from backend.system_update import (
    UPDATE_HEADER,
    UpdateError,
    is_local_host,
    is_local_origin,
    start_update_job,
    status_payload as system_update_status_payload,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("niftysignal")

_scan_lock = asyncio.Lock()
_monitor_task: asyncio.Task | None = None
_auto_task: asyncio.Task | None = None
_persona_task: asyncio.Task | None = None
_auto_profile_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_db()
    global _monitor_task, _auto_task, _persona_task, _auto_profile_task
    ensure_session()
    feed_v3.start()
    _monitor_task = asyncio.create_task(_monitor_loop())
    _auto_task = asyncio.create_task(autonomous_loop())
    _persona_task = asyncio.create_task(persona_loop())
    _auto_profile_task = asyncio.create_task(auto_profile_loop())

    async def warm():
        try:
            await asyncio.to_thread(refresh_analytics_backtest)
        except Exception as exc:
            log.info("Practice warmup skipped: %s", exc)

    asyncio.create_task(warm())
    yield
    if _monitor_task:
        _monitor_task.cancel()
    if _auto_task:
        _auto_task.cancel()
    if _persona_task:
        _persona_task.cancel()
    if _auto_profile_task:
        _auto_profile_task.cancel()
    await feed_v3.stop()


async def _monitor_loop() -> None:
    while True:
        delay = 10.0
        try:
            risk = get_settings(redact=False).get("risk") or {}
            min_delay = 1.0 if risk.get("small_target_enabled") else 5.0
            delay = max(min_delay, min(60.0, float(risk.get("exit_monitor_seconds") or 10)))
        except Exception:
            pass
        try:
            await asyncio.sleep(delay)
            await monitor_paper_trades()
            await asyncio.to_thread(maybe_close_session)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.debug("paper monitor: %s", exc)


app = FastAPI(title="Sanyam Experimental", version="1.0.0",
              description="Human-in-the-loop Nifty 50 options decision support. No order execution.",
              lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://localhost:3010", "http://127.0.0.1:3010", "http://localhost:3011", "http://127.0.0.1:3011"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled(_request, exc: Exception):
    log.exception("unhandled: %s", exc)
    return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {exc}"})


# ---------------------------------------------------------------------------
# Health / state
# ---------------------------------------------------------------------------
@app.get("/api/feed/status")
async def feed_status() -> dict[str, Any]:
    return feed_v3.status()
@app.get("/api/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    engine_mode = str((settings.get("engine") or {}).get("mode") or "sanyam")
    return {
        "ok": True,
        "app": "Sanyam Experimental",
        "version": "1.0.0",
        "mode": "decision-support-only",
        "engine_mode": engine_mode,
        "engine_label": "LuxAlgo SMC" if engine_mode == "luxalgo" else "Sanyam Engine",
        "order_execution": False,
        "time_ist": datetime.now(IST).isoformat(),
        "session": session_phase(),
        "db": "ready",
        "ai_configured": bool(settings["ai"]["deep"].get("has_key") or settings["ai"]["fast"].get("has_key")),
        "sim_forced": os.getenv("NIFTY_SIM", "").lower() in {"1", "true", "yes"},
    }


# ---------------------------------------------------------------------------
# Local-only self-update (Settings -> App Update)
# ---------------------------------------------------------------------------
def _require_local_update(request: Request) -> None:
    host = request.client.host if request.client else None
    if not is_local_host(host):
        raise HTTPException(403, "App update controls are only available on localhost.")
    if not is_local_origin(request.headers.get("origin")):
        raise HTTPException(403, "App update controls only accept local browser origins.")


@app.get("/api/system/update/status")
async def system_update_status(request: Request, fetch: bool = Query(False)) -> dict[str, Any]:
    _require_local_update(request)
    return await asyncio.to_thread(system_update_status_payload, None, None, fetch=bool(fetch))


@app.post("/api/system/update")
async def system_update_start(request: Request, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    _require_local_update(request)
    if not is_local_origin(request.headers.get("origin")):
        raise HTTPException(403, "App update controls only accept local browser origins.")
    if str(request.headers.get(UPDATE_HEADER) or "") != "1":
        raise HTTPException(403, "Missing local update confirmation header.")
    try:
        return await asyncio.to_thread(start_update_job)
    except UpdateError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/state")
async def state(
    pivot_ref: str = Query("spot", pattern="^(spot|futures)$"),
    scenario: str | None = Query(None),
    sim_time: str | None = Query(None),
) -> dict[str, Any]:
    saved_ui = get_settings(redact=False).get("ui") or {}

    def build() -> dict[str, Any]:
        use_scenario = scenario if scenario not in (None, "auto") else (saved_ui.get("scenario") or scenario)
        use_sim_time = sim_time if sim_time is not None else (saved_ui.get("sim_time") or None)
        snap = build_snapshot(pivot_ref=pivot_ref, scenario=use_scenario, include_news=True, sim_time=use_sim_time)
        settings = get_settings(redact=False)
        engine_mode = str((settings.get("engine") or {}).get("mode") or "sanyam").lower()
        if engine_mode not in {"sanyam", "luxalgo"}:
            engine_mode = "sanyam"
        signals = [enrich_signal_validity(s, snap)
                   for s in list_signals(40, engine_mode=engine_mode)]
        active = [s for s in signals if s.get("action", "").startswith("BUY")][:5]
        risk = settings.get("risk") or {}
        lock = daily_lock_state(float(risk.get("daily_max_loss") or 8000))
        paper = account_view(snap)
        legacy_trades = []
        for pos in paper["positions"]:
            legacy_trades.append({
                "id": pos["id"], "signal_id": pos.get("signal_id"), "created_at": pos.get("entry_ts"),
                "entry_time": pos.get("entry_ts"), "entry_price": pos.get("avg_price"),
                "lots": pos.get("lots"), "qty": pos.get("qty"), "sl": pos.get("sl"),
                "target": pos.get("tp"), "status": "OPEN", "exit_time": None, "exit_price": None,
                "pnl": None, "charges": pos.get("entry_charges"), "payload": pos.get("meta"),
                "ltp": pos.get("ltp"), "mtm": pos.get("mtm"), "mtm_pct": pos.get("mtm_pct"),
                "contract": pos.get("contract"),
            })
        closed_legacy = []
        for t in paper.get("trade_history") or []:
            closed_legacy.append({
                "id": t["id"], "signal_id": t.get("signal_id"), "created_at": t.get("entry_ts"),
                "entry_time": t.get("entry_ts"), "entry_price": t.get("avg_price"),
                "lots": t.get("lots"), "qty": t.get("qty"), "sl": t.get("sl"),
                "target": t.get("tp"), "status": "CLOSED", "exit_time": t.get("exit_ts"),
                "exit_price": t.get("exit_price"), "pnl": t.get("realized_pnl"),
                "charges": (t.get("entry_charges") or 0) + (t.get("exit_charges") or 0),
                "payload": t.get("meta"), "ltp": t.get("exit_price"),
                "mtm": t.get("realized_pnl"), "mtm_pct": t.get("net_pct"),
                "contract": f"NIFTY {t.get('expiry') or ''} {int(float(t.get('strike') or 0))} {t.get('option_type')}".strip(),
            })
        lux_preview = None
        if engine_mode == "luxalgo":
            from backend.quant.luxalgo import analyze_luxalgo_full
            lux_preview = analyze_luxalgo_full(snap, (settings.get("engine") or {}).get("luxalgo") or {})
        return {
            "snapshot": snap,
            "signals": active if active else signals[:3],
            "signal_history": signals[:30],
            "all_signal_count": len(signals),
            "paper_trades": (legacy_trades + closed_legacy)[:20],
            "open_paper_count": len(legacy_trades),
            "paper_account": paper["account"],
            "paper_positions": paper["positions"],
            "paper_orders": paper["orders"],
            "paper_trade_history": paper.get("trade_history") or [],
            "paper_session": session_summary(paper.get("account")),
            "latest_decision": get_latest(20, engine_mode),
            "engine_mode": engine_mode,
            "engine_label": "LuxAlgo SMC" if engine_mode == "luxalgo" else "Sanyam Engine",
            "luxalgo_analysis": lux_preview,
            "persona": enrich_persona_validity(get_persona_state(), snap) if engine_mode == "sanyam" else None,
            "daily": lock,
            "settings": get_settings(redact=True),
            "expiries": nifty_expiries(datetime.now(IST).date(), 6),
            "server_time": datetime.now(IST).isoformat(),
            "watchers": {"order_execution": False, "read_only_broker": True},
        }

    return await asyncio.to_thread(build)


@app.get("/api/pivots")
async def pivots(pivot_ref: str = "spot") -> dict[str, Any]:
    snap = await asyncio.to_thread(build_snapshot, pivot_ref, None, False, False)
    return {"pivots": snap["pivots"], "spot": snap["spot"], "futures": snap["futures"],
            "expiries": snap["expiries"]}


# ---------------------------------------------------------------------------
# Scans / signals
# ---------------------------------------------------------------------------
@app.post("/api/signals/scan")
async def scan(
    payload: dict[str, Any] = Body(default={}),
    scan_id: str | None = Query(None),
) -> dict[str, Any]:
    if _scan_lock.locked():
        raise HTTPException(status_code=429, detail="A scan is already running. Wait for it to finish.")
    async with _scan_lock:
        pivot_ref = payload.get("pivot_ref", "spot")
        saved_ui = get_settings(redact=False).get("ui") or {}
        scenario = payload.get("scenario") or saved_ui.get("scenario") or "auto"
        sim_time = payload.get("sim_time")
        if sim_time is None:
            sim_time = saved_ui.get("sim_time") or None
        use_ai = bool(payload.get("ai", True))
        signal = await execute_scan(pivot_ref=pivot_ref, scenario=scenario, use_ai=use_ai, scan_id=scan_id, sim_time=sim_time)
        return signal


@app.get("/api/signals")
async def signals(limit: int = 20, actionable_only: bool = False,
                  engine_mode: str | None = Query(None, pattern="^(sanyam|luxalgo)$")) -> dict[str, Any]:
    mode = engine_mode
    if mode is None:
        mode = str((await asyncio.to_thread(get_settings, False)).get("engine", {}).get("mode") or "sanyam")
        if mode not in {"sanyam", "luxalgo"}:
            mode = "sanyam"
    rows = await asyncio.to_thread(list_signals, limit, actionable_only, mode)
    try:
        snap = await asyncio.to_thread(current_snapshot, False, False)
        rows = [enrich_signal_validity(s, snap) for s in rows]
    except Exception:
        pass
    return {"signals": rows, "engine_mode": mode}


@app.get("/api/signals/{signal_id}")
async def signal_detail(signal_id: int) -> dict[str, Any]:
    sig = await asyncio.to_thread(get_signal, signal_id)
    if not sig:
        raise HTTPException(404, "Signal not found")
    try:
        snap = await asyncio.to_thread(current_snapshot, False, False)
        sig = enrich_signal_validity(sig, snap)
    except Exception:
        pass
    return sig


@app.post("/api/signals/{signal_id}/paper")
async def take_paper(signal_id: int) -> dict[str, Any]:
    sig = await asyncio.to_thread(get_signal, signal_id)
    if not sig:
        raise HTTPException(404, "Signal not found")
    if not (sig.get("action") or "").startswith("BUY") or not sig.get("contract"):
        raise HTTPException(400, "Only actionable BUY signals can be paper-traded.")
    snap = await asyncio.to_thread(current_snapshot, False, False)
    res = await asyncio.to_thread(open_signal, sig, snap)
    if not res.get("ok"):
        raise HTTPException(409 if "already open" in str(res.get("error")) else 400, res.get("error") or "Paper entry rejected")
    try:
        from backend.store import set_signal_status
        await asyncio.to_thread(set_signal_status, signal_id, "PAPER_OPEN")
    except Exception:
        pass
    await asyncio.to_thread(log_scan_event, "paper_entry", f"signal {signal_id} @ {res.get('fill_price')}")
    return res


@app.post("/api/signals/{signal_id}/dismiss")
async def dismiss(signal_id: int) -> dict[str, Any]:
    sig = await asyncio.to_thread(get_signal, signal_id)
    if not sig:
        raise HTTPException(404, "Signal not found")
    shadow = await asyncio.to_thread(record_shadow, sig)
    try:
        from backend.services.paper_sessions import log_event
        contract = (sig.get("contract") or {}).get("contract_label") or ""
        await asyncio.to_thread(log_event, "signal_skipped", f"#{signal_id} {sig.get('action') or ''} {contract}".strip())
    except Exception:
        pass
    return {"ok": True, "shadow": shadow,
            "note": "Signal skipped and logged for the counterfactual tracker."}


# ---------------------------------------------------------------------------
# Paper trades
# ---------------------------------------------------------------------------
@app.get("/api/paper/account")
async def paper_account() -> dict[str, Any]:
    snap = await asyncio.to_thread(current_snapshot, False, False)
    return await asyncio.to_thread(account_view, snap)


@app.get("/api/paper/positions")
async def paper_positions() -> dict[str, Any]:
    snap = await asyncio.to_thread(current_snapshot, False, False)
    view = await asyncio.to_thread(account_view, snap)
    return {"positions": view["positions"], "account": view["account"]}


@app.get("/api/paper/orders")
async def paper_orders() -> dict[str, Any]:
    return {"orders": await asyncio.to_thread(lambda: live_broker().orders(50))}


@app.post("/api/paper/orders")
async def paper_place_order(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Manual paper order endpoint. Long option entries and closing sells only."""
    side = str(payload.get("side") or "").upper()
    qty = int(payload.get("qty") or 0)
    strike = payload.get("strike")
    opt = str(payload.get("option_type") or "").upper()
    if not strike or opt not in {"CE", "PE"}:
        raise HTTPException(400, "strike and option_type (CE/PE) are required")
    snap = await asyncio.to_thread(current_snapshot, False, False)
    if not (snap.get("session") or {}).get("market_open"):
        raise HTTPException(400, "Paper order rejected: market/simulated session is closed.")
    health = (snap.get("meta") or {}).get("feed_health") or {}
    if not health.get("ok") and not (snap.get("meta") or {}).get("simulated"):
        raise HTTPException(400, health.get("reason") or "Feed is stale; manual paper entry blocked.")
    broker = live_broker()
    if side == "BUY" and qty > 0:
        risk = get_settings(redact=False).get("risk") or {}
        max_open = max(1, int(risk.get("max_open_positions") or 1))
        open_positions = broker.positions(open_only=True)
        if len(open_positions) >= max_open:
            raise HTTPException(400, f"Maximum open paper positions reached ({max_open}). Close a position or raise Max open positions in Settings.")
        same = any(
            abs(float(p.get("strike") or 0) - float(strike)) < 1e-6
            and str(p.get("option_type") or "").upper() == opt
            and str(p.get("expiry") or "") == str(((snap.get("option_chain") or {}).get("expiry") or (snap.get("expiry") or {}).get("date") or ""))
            for p in open_positions
        )
        if same:
            raise HTTPException(400, "That exact contract is already open in the paper book.")
    q = quote_from_snapshot(snap, float(strike), opt)
    if not q:
        raise HTTPException(400, "No quote for that strike/type.")
    expiry = (snap.get("option_chain") or {}).get("expiry") or (snap.get("expiry") or {}).get("date")
    source = str(payload.get("source") or "").lower()
    persona_call_id = str(payload.get("persona_call_id") or "").strip()[:80] or None
    persona_trade = source == "persona" and bool(persona_call_id)
    meta = {"paper": True, "manual": True}
    if persona_trade:
        meta.update({
            "source": "persona", "persona_call_id": persona_call_id,
            "persona_ts": str(payload.get("persona_ts") or "")[:64] or None,
            "persona_setup": str(payload.get("persona_setup") or "")[:120] or None,
        })
    reason = "PERSONA_PAPER" if persona_trade else "MANUAL_ORDER"
    res = await asyncio.to_thread(
        broker.place_order,
        side=side, qty=qty, quote=q, now=datetime.now(IST).isoformat(),
        strike=float(strike), option_type=opt, expiry=expiry,
        order_type=str(payload.get("order_type") or "MARKET").upper(),
        limit_price=float(payload["limit_price"]) if payload.get("limit_price") is not None else None,
        sl=float(payload["sl"]) if payload.get("sl") is not None else None,
        tp=float(payload["tp"]) if payload.get("tp") is not None else None,
        tag="MANUAL", meta=meta, reason=reason,
    )
    if not res.get("ok"):
        raise HTTPException(400, res.get("error") or "Paper order rejected")
    try:
        from backend.services import paper_sessions
        label = f"NIFTY {expiry or ''} {int(float(strike))} {opt}".strip()
        await asyncio.to_thread(
            paper_sessions.log_order, side, label, qty, res.get("fill_price"),
            (res.get("charges") or {}).get("total"), reason, res.get("position_id"),
            None, "persona" if persona_trade else "manual", None,
        )
        await asyncio.to_thread(
            paper_sessions.log_event,
            "persona_paper_order" if persona_trade else "manual_paper_order",
            f"{label} · {qty} qty" + (f" · {persona_call_id}" if persona_trade else ""),
            position_id=res.get("position_id"), persona_id=persona_call_id,
        )
    except Exception:
        pass
    return res


@app.post("/api/paper/positions/{position_id}/close")
async def paper_close_position(position_id: int, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    snap = await asyncio.to_thread(current_snapshot, False, False)
    res = await asyncio.to_thread(close_position, position_id, snap, payload.get("reason", "MANUAL"))
    if not res.get("ok"):
        raise HTTPException(400, res.get("error") or "Close rejected")
    return res


@app.get("/api/paper/trades")
async def paper_trades() -> dict[str, Any]:
    snap = await asyncio.to_thread(current_snapshot, False, False)
    view = await asyncio.to_thread(account_view, snap)
    return {"trades": view["positions"], "account": view["account"], "orders": view["orders"]}


@app.post("/api/paper/trades/{trade_id}/close")
async def close_trade(trade_id: int, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    snap = await asyncio.to_thread(current_snapshot, False, False)
    res = await asyncio.to_thread(close_position, trade_id, snap, payload.get("reason", "MANUAL"))
    if not res.get("ok"):
        raise HTTPException(400, res.get("error") or "Close rejected")
    return res


@app.post("/api/paper/reset")
async def paper_reset(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    starting = float(payload.get("starting_cash") or 100000)
    await asyncio.to_thread(live_broker().reset, starting)
    try:
        from backend.services.paper_sessions import log_event
        await asyncio.to_thread(log_event, "paper_reset", f"₹{starting:,.2f}")
    except Exception:
        pass
    return await asyncio.to_thread(lambda: account_view(None))


@app.get("/api/paper/session")
async def paper_session() -> dict[str, Any]:
    session = await asyncio.to_thread(session_summary)
    return {
        "session": session,
        "recent": await asyncio.to_thread(recent_sessions, 30),
        "mode": (get_settings(redact=True).get("paper") or {}).get("mode", "manual"),
    }


@app.post("/api/paper/session/config")
async def paper_session_config(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    allowed = {"mode", "wallet_mode", "starting_cash", "autonomous_scan_seconds",
               "autonomous_use_ai", "feed_log_seconds", "log_feed"}
    patch = {k: payload[k] for k in allowed if k in payload}
    if "mode" in patch and patch["mode"] not in {"manual", "autonomous"}:
        raise HTTPException(400, "mode must be manual or autonomous")
    if "wallet_mode" in patch and patch["wallet_mode"] not in {"continue", "new"}:
        raise HTTPException(400, "wallet_mode must be continue or new")
    if "starting_cash" in patch:
        patch["starting_cash"] = max(1000.0, float(patch["starting_cash"]))
    if "autonomous_scan_seconds" in patch:
        patch["autonomous_scan_seconds"] = max(15, min(int(patch["autonomous_scan_seconds"]), 300))
    if "feed_log_seconds" in patch:
        patch["feed_log_seconds"] = max(60, min(int(patch["feed_log_seconds"]), 1800))
    paper = await asyncio.to_thread(set_paper_settings, patch)
    return {"ok": True, "paper": paper, "session": await asyncio.to_thread(session_summary)}


@app.post("/api/paper/session/start")
async def paper_session_start(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    wallet_mode = str(payload.get("wallet_mode") or "continue")
    try:
        starting_cash = max(1000.0, float(payload.get("starting_cash") or 100000))
    except (TypeError, ValueError):
        raise HTTPException(400, "starting_cash must be a number")
    mode = payload.get("mode")
    try:
        session = await asyncio.to_thread(start_session, wallet_mode, starting_cash, mode)
    except ValueError as exc:
        if "not a trading day" in str(exc):
            # Allow weekend/pre-holiday setup: save the rule so the next
            # trading session starts with exactly this wallet.
            await asyncio.to_thread(set_paper_settings, {
                "wallet_mode": wallet_mode, "starting_cash": starting_cash,
            })
            return {
                "ok": True, "pending": True,
                "session": await asyncio.to_thread(session_summary),
                "note": "Saved for the next trading session.",
            }
        raise HTTPException(400, str(exc))
    await asyncio.to_thread(set_paper_settings, {"wallet_mode": wallet_mode, "starting_cash": starting_cash})
    return {"ok": True, "session": session}


@app.get("/api/paper/sessions")
async def paper_sessions_list(limit: int = 30) -> dict[str, Any]:
    return {"sessions": await asyncio.to_thread(recent_sessions, max(1, min(int(limit), 200)))}


@app.get("/api/paper/sessions/{day}/logs")
async def paper_session_logs(day: str, kind: str = "decisions", tail: int = 200) -> dict[str, Any]:
    try:
        logs = await asyncio.to_thread(read_logs, day, kind, tail)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"date": day, "kind": kind, "logs": logs}


@app.post("/api/paper/monitor")
async def monitor() -> dict[str, Any]:
    return await monitor_paper_trades()


@app.post("/api/daily/reset")
async def daily_reset() -> dict[str, Any]:
    settings = await asyncio.to_thread(reset_daily_lock)
    try:
        from backend.services.paper_sessions import log_event
        await asyncio.to_thread(log_event, "daily_resume", "Manual resume")
    except Exception:
        pass
    risk = settings.get("risk") or {}
    return {"ok": True, "daily": daily_lock_state(float(risk.get("daily_max_loss") or 8000))}


@app.post("/api/daily/lock")
async def daily_lock() -> dict[str, Any]:
    """Manual kill switch for the rest of the trading day."""
    settings = await asyncio.to_thread(lock_daily)
    try:
        from backend.services.paper_sessions import log_event
        await asyncio.to_thread(log_event, "daily_stop", "Manual stop for today")
    except Exception:
        pass
    risk = settings.get("risk") or {}
    return {"ok": True, "daily": daily_lock_state(float(risk.get("daily_max_loss") or 8000))}


# ---------------------------------------------------------------------------
# Analytics / replay
# ---------------------------------------------------------------------------
@app.get("/api/analytics")
async def get_analytics(refresh: bool = False) -> dict[str, Any]:
    if refresh:
        await asyncio.to_thread(refresh_analytics_backtest)
    return await asyncio.to_thread(analytics)


@app.post("/api/backtest/refresh")
async def backtest_refresh(days: int = Query(20, ge=5, le=40)) -> dict[str, Any]:
    # The Signal Lab attribution is now the causal paper-practice run, not the
    # old scenario-labelled signal backtest.
    result = await asyncio.to_thread(refresh_analytics_backtest)
    return {"ok": True, "days": 20, "stats": result.get("stats"), "label": result.get("label")}


@app.get("/api/replay")
async def replay(date: str | None = None, tf: str = "5m", dataset_id: str | None = None,
                 engine_mode: str | None = None) -> dict[str, Any]:
    try:
        if not dataset_id and not date:
            raise ValueError("Provide date or dataset_id")
        settings = await asyncio.to_thread(get_settings, False)
        mode = str(engine_mode or (settings.get("engine") or {}).get("mode") or "sanyam").lower()
        if mode not in {"sanyam", "luxalgo"}:
            raise ValueError("engine_mode must be sanyam or luxalgo")
        lux_cfg = (settings.get("engine") or {}).get("luxalgo") or {}
        return await asyncio.to_thread(run_replay, date, tf, "auto", dataset_id, mode, lux_cfg)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ---------------------------------------------------------------------------
# News
# ---------------------------------------------------------------------------
@app.get("/api/news")
async def news(force: bool = False) -> dict[str, Any]:
    return await asyncio.to_thread(fetch_news, force)


@app.get("/api/sentiment")
async def sentiment() -> dict[str, Any]:
    """Deterministic news + options sentiment used by the signal engine."""
    snap = await asyncio.to_thread(build_snapshot, "spot", None, False, False)
    return {
        "sentiment": snap.get("sentiment"),
        "event_risk": snap.get("event_risk"),
        "vix": snap.get("vix"),
        "pcr": (snap.get("option_chain") or {}).get("pcr"),
        "max_pain": (snap.get("option_chain") or {}).get("max_pain"),
        "news_source": (snap.get("news") or {}).get("source"),
        "headlines": ((snap.get("news") or {}).get("items") or [])[:8],
    }


# ---------------------------------------------------------------------------
# Settings / AI
# ---------------------------------------------------------------------------
@app.get("/api/settings")
async def settings_get() -> dict[str, Any]:
    return get_settings(redact=True)


@app.put("/api/settings")
async def settings_put(patch: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if isinstance(patch.get("engine"), dict) and patch["engine"].get("mode") is not None:
        mode = str(patch["engine"].get("mode")).lower()
        if mode not in {"sanyam", "luxalgo"}:
            raise HTTPException(400, "engine.mode must be 'sanyam' or 'luxalgo'.")
        patch = {**patch, "engine": {**patch["engine"], "mode": mode}}
    updated = await asyncio.to_thread(save_settings, patch)
    market_service.invalidate()
    if isinstance(patch, dict) and "engine" in patch:
        try:
            from backend.services.live_decision import clear_latest
            await asyncio.to_thread(clear_latest, updated.get("engine", {}).get("mode"))
        except Exception:
            pass
    if isinstance(patch, dict) and "risk" in patch:
        risk = updated.get("risk") or {}
        summary = {k: risk.get(k) for k in (
            "strategy_mode", "scalp_timeframe", "scalp_windows", "scalp_target_points",
            "scalp_sl_points", "scalp_htf_filter", "scalp_allow_long", "scalp_allow_short",
            "min_confidence", "max_open_positions",
        )}
        try:
            from backend.services.paper_sessions import log_event
            await asyncio.to_thread(log_event, "settings_updated", json.dumps(summary))
        except Exception:
            pass
    return updated


@app.post("/api/engine/mode")
async def set_engine_mode(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Switch the dashboard decision engine between Sanyam and LuxAlgo SMC.

    The switch only changes which decision stream is active. Sanyam settings,
    history and open paper positions remain untouched; LuxAlgo calls persist in
    their own engine_mode stream.
    """
    mode = str(payload.get("mode") or "").lower()
    if mode not in {"sanyam", "luxalgo"}:
        raise HTTPException(400, "mode must be 'sanyam' or 'luxalgo'.")
    updated = await asyncio.to_thread(save_settings, {"engine": {"mode": mode}})
    try:
        from backend.services.live_decision import clear_latest
        await asyncio.to_thread(clear_latest, mode)
        from backend.services.paper_sessions import log_event
        await asyncio.to_thread(log_event, "engine_mode_switch", f"mode={mode}")
    except Exception:
        pass
    return {
        "ok": True,
        "engine_mode": mode,
        "engine_label": "LuxAlgo SMC" if mode == "luxalgo" else "Sanyam Engine",
        "settings": await asyncio.to_thread(get_settings, True),
    }


@app.get("/api/providers")
async def providers() -> dict[str, Any]:
    return {
        "providers": PROVIDER_INFO,
        "note": "OpenAI-compatible covers OpenCode Go, OpenRouter, Groq, Together, DeepSeek, Ollama/vLLM.",
    }


@app.post("/api/settings/test-ai")
async def test_ai(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    role = payload.get("role")
    root = get_settings(redact=False)
    stored = (root.get("ai") or {}) if role in {"fast", "deep"} else ({"persona": root.get("persona") or {}} if role == "persona" else {})
    if payload.get("config"):
        cfg = dict(payload["config"])
        # The UI deliberately shows a masked key. Resolve the real stored key
        # instead of sending bullets in an async HTTP header.
        if role in {"fast", "deep", "persona"}:
            real_key = (stored.get(role) or {}).get("api_key") or ""
            incoming = str(cfg.get("api_key") or "")
            if not incoming or "•" in incoming or ("..." in incoming and len(incoming) < 24):
                cfg["api_key"] = real_key
    elif role in {"fast", "deep", "persona"}:
        cfg = stored.get(role) or {}
    else:
        raise HTTPException(400, "Provide role='fast'|'deep'|'persona' or a config object.")
    return await test_connection(cfg)


# ---------------------------------------------------------------------------
# Broker (read-only by design)
# ---------------------------------------------------------------------------
@app.post("/api/settings/list-models")
async def list_models_endpoint(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    role = payload.get("role")
    root = get_settings(redact=False)
    stored = (root.get("ai") or {}) if role in {"fast", "deep"} else ({"persona": root.get("persona") or {}} if role == "persona" else {})
    if payload.get("config"):
        cfg = dict(payload["config"])
        if role in {"fast", "deep", "persona"}:
            real_key = (stored.get(role) or {}).get("api_key") or ""
            incoming = str(cfg.get("api_key") or "")
            if not incoming or "•" in incoming or ("..." in incoming and len(incoming) < 24):
                cfg["api_key"] = real_key
    elif role in {"fast", "deep", "persona"}:
        cfg = stored.get(role) or {}
    else:
        raise HTTPException(400, "Provide role='fast'|'deep'|'persona' or a config object.")
    try:
        return await list_models(cfg)
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/persona")
async def persona_status() -> dict[str, Any]:
    state = get_persona_state()
    try:
        snap = await asyncio.to_thread(current_snapshot, False, False)
        return enrich_persona_validity(state, snap)
    except Exception:
        return state


@app.get("/api/persona/history")
async def persona_history(limit: int = Query(40, ge=1, le=100)) -> dict[str, Any]:
    rows = get_persona_history(limit)
    try:
        snap = await asyncio.to_thread(current_snapshot, False, False)
        rows = [enrich_persona_validity({"history": [r]}, snap)["history"][0] for r in rows]
    except Exception:
        pass
    return {"history": rows}


@app.post("/api/persona/run")
async def persona_run() -> dict[str, Any]:
    return await run_persona(force=True, origin="manual")


@app.post("/api/persona/test")
async def persona_test(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    root = get_settings(redact=False)
    cfg = dict(payload.get("config") or root.get("persona") or {})
    if payload.get("config"):
        real_key = (root.get("persona") or {}).get("api_key") or ""
        incoming = str(cfg.get("api_key") or "")
        if not incoming or "•" in incoming or ("..." in incoming and len(incoming) < 24):
            cfg["api_key"] = real_key
    return await test_connection(cfg)


_upstox_states: dict[str, float] = {}


def _upstox_state_ok(state: str | None) -> bool:
    if not state:
        return False
    now = _time.time()
    for key in [k for k, ts in _upstox_states.items() if now - ts > 900]:
        _upstox_states.pop(key, None)
    return state in _upstox_states


@app.get("/api/broker/upstox/login-url")
async def upstox_login_url() -> dict[str, Any]:
    from backend.market import upstox
    state = secrets.token_urlsafe(24)
    _upstox_states[state] = _time.time()
    try:
        url = upstox.authorization_url(state)
    except Exception as exc:
        raise HTTPException(400, str(exc))
    return {"url": url, "redirect_uri": upstox.config().get("redirect_uri"), "state": state}


@app.get("/api/broker/upstox/callback", response_class=HTMLResponse)
async def upstox_callback(code: str | None = None, state: str | None = None, error: str | None = None) -> HTMLResponse:
    if error:
        return HTMLResponse(f"<html><body style='font-family:sans-serif;background:#08111f;color:#e8eefc;padding:24px'><h3>Upstox login failed</h3><p>{error[:300]}</p></body></html>", status_code=400)
    if not _upstox_state_ok(state):
        return HTMLResponse("<html><body style='font-family:sans-serif;background:#08111f;color:#e8eefc;padding:24px'><h3>Invalid or expired login state</h3><p>Start the connection again from Settings.</p></body></html>", status_code=400)
    if not code:
        return HTMLResponse("<html><body style='font-family:sans-serif;background:#08111f;color:#e8eefc;padding:24px'><h3>Missing authorization code</h3></body></html>", status_code=400)
    _upstox_states.pop(state, None)
    try:
        from backend.market import upstox
        data = await asyncio.to_thread(upstox.exchange_code, code)
        token = data.get("access_token")
        if not token:
            raise RuntimeError("Upstox did not return an access token.")
        await asyncio.to_thread(save_settings, {"broker": {
            "provider": "upstox",
            "access_token": token,
            "token_updated_at": datetime.now(IST).isoformat(),
            "token_expires_at": upstox.token_expiry(),
            "status": "connected",
        }})
    except Exception as exc:
        return HTMLResponse(f"<html><body style='font-family:sans-serif;background:#08111f;color:#e8eefc;padding:24px'><h3>Could not complete Upstox login</h3><p>{str(exc)[:300]}</p></body></html>", status_code=400)
    return HTMLResponse("""<html><body style='font-family:sans-serif;background:#08111f;color:#e8eefc;padding:24px'>
<h3 style='color:#21d49b'>Upstox connected</h3>
<p>The access token was saved locally. You can close this tab and return to NiftySignal.</p>
<script>setTimeout(function(){window.close()}, 1200)</script>
</body></html>""")


@app.get("/api/market/chain-archive")
async def chain_archive_status() -> dict[str, Any]:
    from backend.market import chain_archive
    return await asyncio.to_thread(chain_archive.status)


@app.post("/api/market/capture-chain")
async def capture_chain() -> dict[str, Any]:
    from backend.market import chain_archive
    try:
        return await asyncio.to_thread(chain_archive.capture_now)
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/broker/test-upstox")
async def test_upstox() -> dict[str, Any]:
    from backend.market import upstox
    return await asyncio.to_thread(upstox.test_connection)


@app.get("/api/broker/status")
async def broker_status() -> dict[str, Any]:
    settings = get_settings(redact=False)
    broker = settings.get("broker") or {}
    safe = (get_settings(redact=True).get("broker") or {})
    provider = broker.get("provider", "none")
    token_present = bool(broker.get("access_token") or os.getenv("UPSTOX_ACCESS_TOKEN"))
    configured = provider == "upstox" and token_present
    return {
        "provider": provider,
        "configured": configured,
        "token_present": token_present,
        "token_updated_at": broker.get("token_updated_at"),
        "token_expires_at": safe.get("token_expires_at") or broker.get("token_expires_at"),
        "token_expired": safe.get("token_expired"),
        "token_refresh_needed": safe.get("token_refresh_needed"),
        "token_hours_left": safe.get("token_hours_left"),
        "redirect_uri": broker.get("redirect_uri"),
        "market_data": provider == "upstox" and token_present,
        "read_only": True,
        "order_execution": False,
        "status": "market_data_ready" if configured else "not_configured",
        "note": (
            "Broker integrations are read-only market-data adapters. NiftySignal never "
            "places, modifies or cancels orders. All execution is manual in your broker terminal."
        ),
    }


@app.get("/api/shadow-trades")
async def shadow_trades() -> dict[str, Any]:
    return {"shadow_trades": await asyncio.to_thread(list_shadow_trades, 100)}


# ---------------------------------------------------------------------------
# Imported past-day datasets (Data Lab)
# ---------------------------------------------------------------------------
import base64 as _base64


def _import_dataset(payload: dict[str, Any], content: bytes, filename: str,
                    option_content: bytes | None = None, option_filename: str = "option_chain.csv") -> dict[str, Any]:
    from datetime import date as _date
    try:
        d = _date.fromisoformat(str(payload.get("date"))[:10])
    except Exception:
        raise HTTPException(400, "date is required as YYYY-MM-DD")
    name = str(payload.get("name") or filename or d.isoformat())[:120]
    prior_high = payload.get("prior_high")
    prior_low = payload.get("prior_low")
    prior_close = payload.get("prior_close")
    prior_vals = [prior_high, prior_low, prior_close]
    prior = None
    if any(v is not None for v in prior_vals):
        if not all(v is not None for v in prior_vals):
            raise HTTPException(400, "Enter prior high, low and close together.")
        try:
            prior = (float(prior_high), float(prior_low), float(prior_close))
        except (TypeError, ValueError):
            raise HTTPException(400, "Prior H/L/C must be numeric.")
    vix = payload.get("vix")
    try:
        parsed = parse_dataset(
            d=d, name=name, content=content, filename=filename,
            prior_high=prior[0] if prior else None,
            prior_low=prior[1] if prior else None,
            prior_close=prior[2] if prior else None,
            vix=float(vix) if vix not in (None, "") else None,
            source=str(payload.get("source") or "upload"),
            option_content=option_content,
            option_filename=option_filename,
        )
        meta = save_dataset(parsed)
        return {"ok": True, "dataset": meta}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/datasets")
async def datasets_list() -> dict[str, Any]:
    return {"datasets": await asyncio.to_thread(list_datasets)}


@app.get("/api/datasets/{dataset_id}")
async def dataset_detail(dataset_id: str) -> dict[str, Any]:
    try:
        ds = await asyncio.to_thread(load_dataset, dataset_id)
        return {
            "dataset": {k: v for k, v in ds.items() if k not in {"candles", "option_rows"}},
            "candles": ds.get("candles", [])[:5] + ds.get("candles", [])[-5:],
            "option_rows": ds.get("option_rows", [])[:20],
        }
    except FileNotFoundError:
        raise HTTPException(404, "Dataset not found")


@app.post("/api/datasets/import")
async def dataset_import(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    raw = payload.get("content_base64") or payload.get("content")
    filename = str(payload.get("filename") or "upload.csv")
    if not raw:
        raise HTTPException(400, "content_base64 is required")
    if isinstance(raw, str) and "," in raw and raw.strip().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        content = _base64.b64decode(raw, validate=False)
    except Exception:
        raise HTTPException(400, "Invalid base64 content")
    opt_raw = payload.get("options_base64")
    option_content = None
    option_filename = str(payload.get("options_filename") or "option_chain.csv")
    if opt_raw:
        if isinstance(opt_raw, str) and "," in opt_raw and opt_raw.strip().startswith("data:"):
            opt_raw = opt_raw.split(",", 1)[1]
        try:
            option_content = _base64.b64decode(opt_raw, validate=False)
        except Exception:
            raise HTTPException(400, "Invalid options base64 content")
    return await asyncio.to_thread(_import_dataset, payload, content, filename, option_content, option_filename)


@app.post("/api/datasets/import-url")
async def dataset_import_url(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    url = str(payload.get("url") or "").strip()
    if not url:
        raise HTTPException(400, "url is required")
    try:
        content, filename = await asyncio.to_thread(fetch_url_content, url)
    except Exception as exc:
        raise HTTPException(400, f"Fetch failed: {exc}")
    payload = {**payload, "filename": payload.get("filename") or filename, "source": "url"}
    return await asyncio.to_thread(_import_dataset, payload, content, payload["filename"])


@app.post("/api/datasets/fetch-yahoo")
async def dataset_fetch_yahoo(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        from datetime import date as _date
        d = _date.fromisoformat(str(payload.get("date"))[:10])
        meta = await asyncio.to_thread(fetch_yahoo_dataset, d, payload.get("name"))
        return {"ok": True, "dataset": meta}
    except Exception as exc:
        raise HTTPException(400, f"Yahoo import failed: {exc}")


@app.post("/api/datasets/fetch-upstox")
async def dataset_fetch_upstox(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        from datetime import date as _date
        d = _date.fromisoformat(str(payload.get("date"))[:10])
        meta = await asyncio.to_thread(fetch_upstox_dataset, d, payload.get("name"))
        return {"ok": True, "dataset": meta}
    except Exception as exc:
        raise HTTPException(400, f"Upstox import failed: {exc}")


@app.delete("/api/datasets/{dataset_id}")
async def dataset_delete(dataset_id: str) -> dict[str, Any]:
    ok = await asyncio.to_thread(delete_dataset, dataset_id)
    if not ok:
        raise HTTPException(404, "Dataset not found")
    return {"ok": True}


# ---------------------------------------------------------------------------
# Historical paper practice
# ---------------------------------------------------------------------------
_practice_lock = asyncio.Lock()


@app.get("/api/practice/latest")
async def practice_latest() -> dict[str, Any]:
    result = await asyncio.to_thread(latest_practice)
    return {"result": result}


@app.post("/api/practice/run")
async def practice_run(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    if _practice_lock.locked():
        raise HTTPException(429, "A practice run is already in progress.")
    async with _practice_lock:
        settings = get_settings(redact=False)
        risk = settings.get("risk") or {}
        days = max(1, min(int(payload.get("days") or 10), 30))
        source = str(payload.get("source") or "auto")
        if source not in {"auto", "real", "simulator"}:
            raise HTTPException(400, "source must be auto, real or simulator")
        starting = float(payload.get("starting_cash") or risk.get("capital") or 100000)
        run_constraints = dict(risk)
        patch = payload.get("constraints") or {}
        if isinstance(patch, dict):
            # Research-run overrides (SL, target, confidence, setup floors).
            for key in ("budget", "max_loss_per_trade", "daily_max_loss", "target_pct", "sl_pct",
                        "min_confidence", "proximity_points", "max_spread_pct", "min_premium",
                        "max_lots", "allow_opening_range", "context_mode", "min_confluence",
                        "context_adjust", "sentiment_gate", "ai_policy", "decision_minutes",
                        "entry_confirmation", "decision_mode", "rr_ratio", "ai_max_calls",
                        "ai_budget_seconds", "breakeven_trigger_pct", "breakeven_lock_pct",
                        "trail_pct", "max_hold_minutes", "profit_lock_trigger_pct",
                        "profit_lock_giveback_pct", "momentum_exit", "momentum_min_profit_pct",
                        "momentum_score_min", "momentum_minutes", "exit_monitor_seconds",
                        "max_trades_per_day", "max_consecutive_losses", "max_open_positions",
                        "strategy_mode", "scalp_timeframe", "scalp_target_points", "scalp_sl_points",
                        "scalp_max_lots", "scalp_min_adx", "scalp_min_atr", "scalp_rsi_bull",
                        "scalp_rsi_bear", "scalp_ema_sep_min", "scalp_tight_range",
                        "scalp_max_breakout_candle", "scalp_min_delta", "scalp_max_delta",
                        "scalp_windows", "scalp_breakout_windows", "scalp_pullback_windows",
                        "scalp_expiry_itm_after", "scalp_delta_target", "scalp_orb_enabled",
                        "scalp_vwap_enabled", "scalp_midday_box_enabled", "scalp_breakout_enabled",
                        "scalp_pullback_enabled", "scalp_allow_long", "scalp_allow_short", "scalp_htf_filter",
                        "scalp_orb30_enabled", "scalp_orb30_min_range", "scalp_orb30_sl_points",
                        "scalp_orb30_target_points", "scalp_orb30_direction_filter", "scalp_orb30_use_filters",
                        "scalp_orb30_gap_max_pct", "scalp_h2_enabled", "scalp_h2_min_adx",
                        "scalp_h2_rsi_bull", "scalp_h2_rsi_bear", "scalp_h2_sl_points",
                        "scalp_h2_target_points", "scalp_h2_lookback", "scalp_h2_use_htf",
                        "scalp_htf_neutral_min_score", "scalp_dip_enabled", "scalp_dip_lookback",
                        "scalp_dip_min_drop_pct", "scalp_dip_min_vwap_atr", "scalp_dip_entry_start",
                        "scalp_dip_entry_end", "scalp_dip_target_points", "scalp_dip_sl_points",
                        "scalp_drive_enabled", "scalp_drive_lookback", "scalp_drive_min_rise_pct",
                        "scalp_drive_entry_start", "scalp_drive_entry_end", "scalp_drive_target_points",
                        "scalp_drive_sl_points", "show_advisory_calls", "advisory_min_confidence",
                        "scalp_pm_enabled", "scalp_pm_entry_start", "scalp_pm_entry_end",
                        "scalp_pm_min_move_pct", "scalp_pm_vwap_margin_atr", "scalp_pm_target_points",
                        "scalp_pm_sl_points", "scalp_ignition_enabled", "scalp_ignition_min_move_pct",
                        "scalp_ignition_min_body_pct", "scalp_ignition_min_range_atr",
                        "scalp_ignition_target_points", "scalp_ignition_sl_points",
                        "scalp_itm_min_confidence", "scalp_itm_max_delta",
                        "advisory_high_quality_min", "advisory_auto_min_quality",
                        "small_target_enabled", "small_target_net_profit", "small_target_max_loss",
                        "small_target_max_spread_ratio", "small_target_min_stop_points",
                        "small_target_cooldown_minutes"):
                if key in patch and patch[key] is not None:
                    run_constraints[key] = patch[key]
            if isinstance(patch.get("setup_min"), dict):
                run_constraints["setup_min"] = patch["setup_min"]
        dataset_ids = payload.get("dataset_ids") or None
        engine_mode = str(payload.get("engine_mode") or (settings.get("engine") or {}).get("mode") or "sanyam").lower()
        if engine_mode not in {"sanyam", "luxalgo"}:
            raise HTTPException(400, "engine_mode must be sanyam or luxalgo")
        lux_config = (settings.get("engine") or {}).get("luxalgo") or {}
        use_ai = bool(payload.get("use_ai")) and engine_mode != "luxalgo"
        ai_settings = settings.get("ai") if use_ai else None
        if dataset_ids:
            if not isinstance(dataset_ids, list) or not all(isinstance(x, str) for x in dataset_ids):
                raise HTTPException(400, "dataset_ids must be a list of dataset ids")
            return await asyncio.to_thread(
                run_practice, days=days, source="dataset", starting_cash=starting,
                constraints=run_constraints, save=True, dataset_ids=dataset_ids,
                use_ai=use_ai, ai_settings=ai_settings,
                engine_mode=engine_mode, lux_config=lux_config,
            )
        return await asyncio.to_thread(
            run_practice, days=days, source=source, starting_cash=starting,
            constraints=run_constraints, save=True,
            use_ai=use_ai, ai_settings=ai_settings,
            engine_mode=engine_mode, lux_config=lux_config,
        )


# ---------------------------------------------------------------------------
# Locked walk-forward validation
# ---------------------------------------------------------------------------
@app.get("/api/validation/lock")
async def validation_lock() -> dict[str, Any]:
    from backend.validation.walkforward import lock_info
    return lock_info()


@app.post("/api/validation/walkforward")
async def validation_walkforward(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    from backend.validation.walkforward import run_walkforward

    datasets = await asyncio.to_thread(list_datasets)
    preferred = [
        d for d in sorted(datasets, key=lambda x: x["date"])
        if d.get("source") == "upstox_1m"
    ]
    if not preferred:
        preferred = sorted(datasets, key=lambda x: x["date"])
    ids = payload.get("dataset_ids") or [d["id"] for d in preferred]
    dates = {d["id"]: d["date"] for d in datasets}
    try:
        return await asyncio.to_thread(
            run_walkforward,
            ids,
            dates=dates,
            profile=str(payload.get("profile") or "max_profit"),
            train_sessions=int(payload.get("train_sessions") or 3),
            capital=float(payload.get("capital") or 100000),
            max_loss_per_trade=float(payload.get("max_loss_per_trade") or 3000),
            daily_max_loss=float(payload.get("daily_max_loss") or 8000),
            decision_mode=str(payload.get("decision_mode") or "5m"),
        )
    except Exception as exc:
        raise HTTPException(400, str(exc))


# ---------------------------------------------------------------------------
# WebSockets
# ---------------------------------------------------------------------------
@app.websocket("/ws/scan/{scan_id}")
async def ws_scan(ws: WebSocket, scan_id: str) -> None:
    channel = f"scan:{scan_id}"
    await manager.connect(ws, channel)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws, channel)
    except Exception:
        manager.disconnect(ws, channel)


@app.websocket("/ws/live")
async def ws_live(ws: WebSocket) -> None:
    await manager.connect(ws, "live")
    try:
        while True:
            # Prefer the V3 tick stream: 1-second spot and rolling candles.
            tick = feed_v3.live_payload()
            if tick:
                await ws.send_json(tick)
                await asyncio.sleep(1)
                continue
            # Fallback for users who have not configured a V3 token: use the
            # cached REST snapshot, but at a much slower cadence.
            snap = await asyncio.to_thread(build_snapshot, "spot", None, True, False)
            await ws.send_json({
                "event": "tick",
                "ts": datetime.now(IST).isoformat(),
                "spot": snap["spot"],
                "futures": snap["futures"],
                "vix": snap["vix"],
                "session": snap["session"],
                "pcr": snap["option_chain"].get("pcr"),
                "max_pain": snap["option_chain"].get("max_pain"),
                "feed_health": snap["meta"]["feed_health"],
                "feed_v3": snap["meta"].get("feed_v3") or {},
                "source": snap["meta"]["source"],
                "event_risk": snap["event_risk"],
            })
            await asyncio.sleep(4)
    except WebSocketDisconnect:
        manager.disconnect(ws, "live")
    except Exception:
        manager.disconnect(ws, "live")


@app.get("/")
async def root() -> dict[str, Any]:
    return {
        "app": "NiftySignal API",
        "docs": "/docs",
        "ui": "Run the Next.js frontend at http://localhost:3000",
        "order_execution": False,
    }
