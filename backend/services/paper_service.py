"""Live paper-account integration: quotes, marks, fills, account views."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.market.calendar import IST
from backend.paper.broker import PaperBroker, live_broker, quote_for_position, quote_from_snapshot
from backend.quant.optionchain import leg_for


def _marks(broker: PaperBroker, snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    marks = {}
    for pos in broker.positions(open_only=True):
        q = quote_for_position(snapshot, pos)
        if q:
            marks[int(pos["id"])] = q
    return marks


def _enrich_position(pos: dict[str, Any], mark: dict[str, Any] | None) -> dict[str, Any]:
    d = dict(pos)
    entry = float(d.get("avg_price") or 0)
    qty = int(d.get("qty") or 0)
    ltp = float((mark or {}).get("ltp") or entry)
    bid = float((mark or {}).get("bid") or 0)
    d["ltp"] = round(ltp, 2)
    d["bid"] = round(bid, 2) if bid else None
    d["ask"] = round(float((mark or {}).get("ask") or 0), 2) if mark else None
    d["mtm"] = round((ltp - entry) * qty, 2)
    d["mtm_pct"] = round((ltp - entry) / entry * 100, 2) if entry else 0.0
    d["deployed"] = round(entry * qty, 2)
    risk_sl = float(d.get("initial_sl") or d.get("sl") or entry)
    d["planned_risk"] = round(max((entry - risk_sl) * qty, 0), 2)
    d["r_multiple"] = round(d["mtm"] / d["planned_risk"], 2) if d["planned_risk"] else None
    d["contract"] = f"NIFTY {d.get('expiry') or ''} {int(float(d.get('strike') or 0))} {d.get('option_type')}".strip()
    d["signal_id"] = d.get("signal_id")
    return d


def account_view(snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        from backend.services.paper_sessions import ensure_session
        ensure_session()
    except Exception:
        pass
    broker = live_broker()
    marks = _marks(broker, snapshot) if snapshot else {}
    positions = broker.positions(open_only=True)
    acct = broker.account(marks)
    enriched = [_enrich_position(p, marks.get(int(p["id"]))) for p in positions]
    return {
        "account": acct,
        "positions": enriched,
        "orders": broker.orders(25),
        "trade_history": broker.trade_history(50, closed_only=True),
        "realized_today": broker.realized_today(),
        "read_only": True,
        "order_execution": False,
        "note": "Simulated broker fills against the current option bid/ask. No real order is ever sent.",
    }


def open_signal(signal: dict[str, Any], snapshot: dict[str, Any], origin: str = "manual") -> dict[str, Any]:
    contract = signal.get("contract") or {}
    if not contract:
        return {"ok": False, "error": "Signal has no contract."}
    session = snapshot.get("session") or {}
    if not session.get("market_open"):
        return {"ok": False, "error": "Market/simulated session is closed. Paper entries require an open session."}
    health = (snapshot.get("meta") or {}).get("feed_health") or {}
    if not health.get("ok") and not (snapshot.get("meta") or {}).get("simulated"):
        return {"ok": False, "error": health.get("reason") or "Feed is stale; paper entry blocked."}
    try:
        from backend.services.paper_sessions import ensure_session
        ensure_session()
    except Exception:
        pass
    broker = live_broker()
    try:
        from backend.store import get_settings
        risk = get_settings(redact=False).get("risk") or {}
    except Exception:
        risk = {}
    max_open = max(1, int(risk.get("max_open_positions") or 1))
    open_positions = broker.positions(open_only=True)
    if len(open_positions) >= max_open:
        return {
            "ok": False,
            "error": f"Maximum open paper positions reached ({max_open}). Close a position or raise Max open positions in Settings.",
        }
    same_contract_open = any(
        abs(float(p.get("strike") or 0) - float(contract.get("strike") or 0)) < 1e-6
        and str(p.get("option_type") or "").upper() == str(contract.get("option_type") or "").upper()
        and str(p.get("expiry") or "") == str(contract.get("expiry") or "")
        for p in open_positions
    )
    if same_contract_open:
        return {"ok": False, "error": "That exact contract is already open in the paper book."}
    q = quote_from_snapshot(snapshot, float(contract["strike"]), contract["option_type"])
    if not q:
        return {"ok": False, "error": "No two-sided quote for this contract in the current chain."}
    max_spread = 1.5
    if float(q.get("spread_pct") or 0) > max_spread:
        return {"ok": False, "error": f"Spread {q.get('spread_pct')}% exceeds the {max_spread}% paper-fill gate."}
    zone = signal.get("entry_zone") or {}
    if zone.get("high") and float(q["ask"]) > float(zone["high"]) * 1.01:
        return {
            "ok": False,
            "error": f"Price ran away: ask ₹{q['ask']} is above the card's entry zone high ₹{zone['high']}. Re-scan before entering.",
        }
    now = datetime.now(IST).isoformat()
    res = broker.open_from_signal(
        signal, q, now,
        meta_extra={
            "paper": True,
            "engine_mode": str(signal.get("engine_mode") or "sanyam"),
            "spot_at_entry": (snapshot.get("spot") or {}).get("price"),
            "session": session.get("label"),
            "feed": health.get("feed_label"),
            "source": (snapshot.get("meta") or {}).get("source"),
            "origin": origin,
        },
    )
    if not res.get("ok"):
        return res
    res["position"] = _enrich_position(broker.get_position(int(res["position_id"])) or {}, q)
    try:
        from backend.services import paper_sessions
        paper_sessions.log_order(
            "BUY", contract.get("contract_label") or f"{contract.get('strike')} {contract.get('option_type')}",
            int(contract.get("quantity") or res.get("qty") or 0), res.get("fill_price"),
            (res.get("charges") or {}).get("total"), "SIGNAL_ENTRY", int(res["position_id"]), None, origin,
            signal.get("id"),
        )
        paper_sessions.log_event("paper_entry", contract.get("contract_label") or "paper entry", origin=origin,
                                 position_id=int(res["position_id"]))
    except Exception:
        pass
    return res


def close_position(position_id: int, snapshot: dict[str, Any], reason: str = "MANUAL", origin: str = "manual") -> dict[str, Any]:
    broker = live_broker()
    pos = broker.get_position(position_id)
    if not pos or pos["status"] != "OPEN":
        return {"ok": False, "error": "Position is not open."}
    q = quote_for_position(snapshot, pos)
    if not q:
        return {"ok": False, "error": "No quote available to close this position."}
    now = datetime.now(IST).isoformat()
    res = broker.close_position(position_id, q, now, reason)
    if res.get("ok"):
        res["closed_position"] = broker.get_position(position_id)
        try:
            from backend.services import paper_sessions
            paper_sessions.log_order(
                "SELL", f"{pos.get('strike')} {pos.get('option_type')}", int(pos.get("qty") or 0),
                res.get("fill_price"), (res.get("charges") or {}).get("total"), reason,
                int(position_id), res.get("realized_pnl"), origin, pos.get("signal_id"),
            )
        except Exception:
            pass
        sid = pos.get("signal_id")
        if sid:
            try:
                from backend.store import set_signal_status
                set_signal_status(int(sid), "PAPER_CLOSED")
            except Exception:
                pass
    return res


def mark_live(snapshot: dict[str, Any]) -> dict[str, Any]:
    broker = live_broker()
    positions = broker.positions(open_only=True)
    if not positions:
        return {"checked": 0, "closed": []}
    marks = {}
    for p in positions:
        q = quote_for_position(snapshot, p)
        if q:
            marks[int(p["id"])] = q
    try:
        from backend.store import get_settings
        risk = get_settings(redact=False).get("risk") or {}
    except Exception:
        risk = {}
    # Exit monitor runs on the live snapshot, so it can react inside the
    # decision candle. It is intentionally quote-driven: true tick/order-book
    # HFT is not available from the Upstox REST feed.
    micro = {"direction": None, "score": 0.0}
    try:
        from backend.quant.microstructure import micro_momentum
        mom_min = max(1, min(int(risk.get("momentum_minutes") or 1), 15))
        tf_key = "1m" if mom_min == 1 else ("3m" if mom_min == 3 else ("5m" if mom_min == 5 else "15m"))
        candles_tf = (snapshot.get("candles") or {}).get(tf_key) or []
        if len(candles_tf) < 4:
            candles_tf = (snapshot.get("candles") or {}).get("1m") or []
        if len(candles_tf) >= 4:
            micro = micro_momentum(candles_tf[-4:], 3)
    except Exception:
        pass
    try:
        from backend.services.paper_sessions import ensure_session
        ensure_session()
    except Exception:
        pass
    closed = broker.mark_to_market(
        marks,
        now=datetime.now(IST).isoformat(),
        session=snapshot.get("session") or {},
        bars=None,
        square_off_minutes=5,
        breakeven_trigger_pct=float(risk.get("breakeven_trigger_pct") or 0),
        breakeven_lock_pct=float(risk.get("breakeven_lock_pct") or 0),
        trail_pct=float(risk.get("trail_pct") or 0),
        max_hold_minutes=int(risk.get("max_hold_minutes") or 0),
        profit_lock_trigger_pct=float(risk.get("profit_lock_trigger_pct") or 0),
        profit_lock_giveback_pct=float(risk.get("profit_lock_giveback_pct") or 0),
        momentum_exit=bool(risk.get("momentum_exit")),
        momentum_min_profit_pct=float(risk.get("momentum_min_profit_pct") or 0),
        momentum_score_min=float(risk.get("momentum_score_min") or 0.10),
        micro_direction=micro.get("direction"),
        micro_score=float(micro.get("score") or 0),
    )
    for res in closed.get("closed") or []:
        try:
            from backend.services import paper_sessions
            pos = broker.get_position(int(res.get("position_id") or 0)) or {}
            paper_sessions.log_order(
                "SELL", f"{pos.get('strike')} {pos.get('option_type')}", int(pos.get("qty") or 0),
                res.get("fill_price"), (res.get("charges") or {}).get("total"),
                str(pos.get("exit_reason") or "AUTO_EXIT"), int(res.get("position_id") or 0),
                res.get("realized_pnl"), "auto_exit", pos.get("signal_id"),
            )
        except Exception:
            pass
    return {"checked": len(positions), **closed}
