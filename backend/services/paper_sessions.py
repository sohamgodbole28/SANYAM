"""Paper-session lifecycle, wallet roll-over and day-wise JSONL logs.

Each trading day is one paper session. Orders live in the shared paper broker
so the account/history stay auditable; the session table records the wallet,
mode and day result. Raw feed/decision/order/event logs are written under
`data/sessions/YYYY-MM-DD/`.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, time as dtime
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR
from backend.market.calendar import IST, is_trading_day
from backend.paper.broker import TICK, live_broker, quote_for_position
from backend.store import get_db, get_settings, save_settings

log = logging.getLogger(__name__)
SESSIONS_DIR = DATA_DIR / "sessions"
_session_lock = threading.RLock()


def _today() -> str:
    return datetime.now(IST).date().isoformat()


def _now() -> str:
    return datetime.now(IST).isoformat()


def session_dir(day: str | None = None) -> Path:
    path = SESSIONS_DIR / (day or _today())
    path.mkdir(parents=True, exist_ok=True)
    return path


def _append(kind: str, payload: dict[str, Any], day: str | None = None) -> None:
    try:
        path = session_dir(day) / f"{kind}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, default=str, separators=(",", ":")) + "\n")
    except Exception:
        log.exception("paper session log write failed: %s", kind)


def _market_summary(snap: dict[str, Any] | None) -> dict[str, Any]:
    if not snap:
        return {}
    chain = snap.get("option_chain") or {}
    session = snap.get("session") or {}
    return {
        "spot": (snap.get("spot") or {}).get("price"),
        "change_pct": (snap.get("spot") or {}).get("change_pct"),
        "vix": (snap.get("vix") or {}).get("level"),
        "pcr": chain.get("pcr"),
        "max_pain": chain.get("max_pain"),
        "walls": chain.get("walls"),
        "session": session.get("label") if isinstance(session, dict) else session,
        "market_open": session.get("market_open") if isinstance(session, dict) else None,
        "feed": (snap.get("meta") or {}).get("feed_health"),
        "source": (snap.get("meta") or {}).get("source"),
        "stale": (snap.get("meta") or {}).get("stale"),
        "simulated": (snap.get("meta") or {}).get("simulated"),
    }


def log_feed(snap: dict[str, Any], signal: dict[str, Any] | None = None, origin: str = "manual") -> None:
    _append("feed", {
        "ts": _now(), "origin": origin, "market": _market_summary(snap),
        "action": (signal or {}).get("action"),
        "confidence": (signal or {}).get("confidence"),
    })


def log_decision(
    signal: dict[str, Any],
    origin: str = "manual",
    execution: dict[str, Any] | None = None,
    skip_reason: str | None = None,
) -> None:
    contract = signal.get("contract") or {}
    setup = signal.get("setup") or {}
    ai = signal.get("ai") or {}
    ctx = signal.get("confluence") or {}
    _append("decisions", {
        "ts": _now(),
        "origin": origin,
        "signal_id": signal.get("id"),
        "action": signal.get("action"),
        "confidence": signal.get("confidence"),
        "confidence_kind": signal.get("confidence_kind"),
        "confidence_level": signal.get("confidence_level"),
        "confirmed": signal.get("confirmed"),
        "call_tier": signal.get("call_tier"),
        "quality_score": signal.get("quality_score", signal.get("raw_score")),
        "quality_tier": signal.get("quality_tier"),
        "quality_passed": signal.get("quality_passed"),
        "quality_total": signal.get("quality_total"),
        "high_quality_advisory": bool(signal.get("high_quality_advisory")),
        "auto_eligible": signal.get("auto_eligible"),
        "advisory_auto_eligible": signal.get("advisory_auto_eligible"),
        "auto_eligibility_reason": signal.get("auto_eligibility_reason"),
        "advisory_reasons": (signal.get("advisory_reasons") or [])[:8],
        "engine_mode": signal.get("engine_mode") or "sanyam",
        "setup": setup.get("name"),
        "setup_id": setup.get("setup_id"),
        "setup_logic": setup.get("logic"),
        "setup_timeframe": setup.get("timeframe"),
        "setup_pattern": setup.get("pattern"),
        "setup_parts": setup.get("parts"),
        "trigger_level": setup.get("trigger_level"),
        "contract": contract.get("contract_label") or (
            f"{contract.get('strike')} {contract.get('option_type')}" if contract else None
        ),
        "entry": contract.get("premium"),
        "stop": (contract.get("stop_loss") or {}).get("premium"),
        "target": (contract.get("target") or {}).get("premium"),
        "qty": contract.get("quantity"),
        "lots": contract.get("lots"),
        "confluence": {
            "score": ctx.get("score"), "tier": ctx.get("tier"),
            "passed": ctx.get("passed"), "total": ctx.get("total"),
            "failed": (ctx.get("failed") or [])[:8],
        },
        "confidence_breakdown": signal.get("confidence_breakdown"),
        "context_checks": (
            (setup.get("context") or signal.get("context") or {}).get("checks") or []
        )[:16],
        "rationale": (signal.get("rationale") or [])[:6],
        "invalidation": signal.get("invalidation"),
        "entry_window": signal.get("entry_window"),
        "entry_zone": signal.get("entry_zone"),
        "no_trade_reasons": (signal.get("no_trade_reasons") or [])[:5],
        "warnings": (signal.get("warnings") or [])[:5],
        "ai": {"verdict": ai.get("verdict"), "adjustment": ai.get("confidence_adjustment"), "key_risk": ai.get("key_risk")},
        "duplicate_of": signal.get("duplicate_of"),
        "hypothesis": signal.get("hypothesis"),
        "strategy_board": signal.get("strategy_board"),
        "active_strategy": signal.get("active_strategy"),
        "strategy_switch_from": signal.get("strategy_switch_from"),
        "bar_complete": signal.get("bar_complete"),
        "skip_reason": skip_reason,
        "execution": execution,
        "system": {
            "engine_mode": signal.get("engine_mode") or "sanyam",
            "engine_label": signal.get("engine_label"),
        },
        "scan_meta": {
            k: (signal.get("scan_meta") or {}).get(k)
            for k in ("scan_id", "source", "source_label", "simulated", "feed_health",
                      "generated_at", "bar_complete", "active_strategy", "trigger",
                      "confirmed", "call_tier", "confidence_level", "quality_score",
                      "quality_tier", "high_quality_advisory", "auto_eligible",
                      "advisory_auto_eligible", "engine_mode", "engine_label")
            if (signal.get("scan_meta") or {}).get(k) is not None
        },
        "market": {
            k: (signal.get("market") or {}).get(k)
            for k in ("spot", "futures", "vix", "vix_regime", "session", "expiry",
                      "pcr", "max_pain", "atm", "support_wall", "resistance_wall",
                      "pivots", "nearest_level", "rsi_5m", "rsi_15m", "atr_5m",
                      "ema_alignment_5m", "event_risk", "feed_health")
            if (signal.get("market") or {}).get(k) is not None
        },
    })


def log_order(
    side: str,
    contract: str | None,
    qty: int,
    price: float | None,
    charges: float | None,
    reason: str | None,
    position_id: int | None = None,
    pnl: float | None = None,
    origin: str = "manual",
    signal_id: int | None = None,
) -> None:
    _append("orders", {
        "ts": _now(), "origin": origin, "side": side, "contract": contract,
        "qty": qty, "price": price, "charges": charges, "reason": reason,
        "position_id": position_id, "pnl": pnl, "signal_id": signal_id,
    })


def log_event(name: str, detail: str = "", day: str | None = None, **extra: Any) -> None:
    _append("events", {"ts": _now(), "event": name, "detail": detail, **extra}, day=day)


def _row(day: str | None = None) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM paper_sessions WHERE date=?", (day or _today(),)).fetchone()
    if not row:
        return None
    out = dict(row)
    try:
        out["meta"] = json.loads(out["meta"]) if out.get("meta") else {}
    except Exception:
        out["meta"] = {}
    return out


def _latest_before(day: str) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM paper_sessions WHERE date < ? ORDER BY date DESC LIMIT 1", (day,)
        ).fetchone()
    if not row:
        return None
    out = dict(row)
    try:
        out["meta"] = json.loads(out["meta"]) if out.get("meta") else {}
    except Exception:
        out["meta"] = {}
    return out


def _today_positions(day: str) -> list[dict[str, Any]]:
    broker = live_broker()
    rows = broker.positions(open_only=False)
    return [p for p in rows if str(p.get("entry_ts") or "").startswith(day)]


def _force_close_open(broker, reason: str = "SESSION_ROLL") -> None:
    opens = broker.positions(open_only=True)
    if not opens:
        return
    snap = None
    try:
        from backend.services.market_context import current_snapshot
        snap = current_snapshot(False, False)
    except Exception:
        snap = None
    for p in opens:
        q = quote_for_position(snap, p) if snap else None
        if not q:
            px = float(p.get("avg_price") or 0)
            q = {"bid": px, "ask": px + TICK, "ltp": px, "mid": px, "spread_pct": 0}
        res = broker.close_position(int(p["id"]), q, _now(), reason)
        if res.get("ok"):
            log_order("SELL", f"{p.get('strike')} {p.get('option_type')}", int(p.get("qty") or 0),
                      res.get("fill_price"), (res.get("charges") or {}).get("total"), reason,
                      int(p["id"]), res.get("realized_pnl"), "session", p.get("signal_id"))


def _finalize_row(
    day: str,
    account: dict[str, Any],
    trades: int,
    realized: float | None = None,
) -> dict[str, Any] | None:
    row = _row(day) or {}
    start = float(row.get("starting_cash") or account.get("starting_cash") or 0)
    equity = float(account.get("equity") or 0)
    pnl = round(equity - start, 2) if start else (float(account.get("realized_pnl") or 0) if realized is None else float(realized))
    with get_db() as conn:
        conn.execute(
            "UPDATE paper_sessions SET ending_cash=?, ending_equity=?, realized_pnl=?, trades=?, "
            "status='closed', closed_at=? WHERE date=?",
            (account.get("cash"), account.get("equity"), pnl, trades, _now(), day),
        )
    row = _row(day)
    if row:
        try:
            (session_dir(day) / "session.json").write_text(json.dumps(row, indent=2, default=str))
        except Exception:
            log.exception("session summary write failed")
    return row


def _insert_session(day: str, mode: str, wallet_mode: str, starting: float) -> dict[str, Any]:
    now = _now()
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO paper_sessions(date, mode, wallet_mode, starting_cash, status, created_at) "
            "VALUES(?,?,?,?, 'open', ?)",
            (day, mode, wallet_mode, round(float(starting), 2), now),
        )
    log_event("session_start", f"Wallet ₹{float(starting):,.2f}", day=day, wallet_mode=wallet_mode, mode=mode)
    return _row(day) or {}


def ensure_session() -> dict[str, Any] | None:
    """Create today's session exactly once; return the previous one on holidays."""
    with _session_lock:
        return _ensure_session_locked()


def _ensure_session_locked() -> dict[str, Any] | None:
    day = _today()
    row = _row(day)
    if row:
        return row
    if not is_trading_day(date.fromisoformat(day)):
        return _latest_before(day)
    settings = get_settings(redact=False)
    paper = settings.get("paper") or {}
    wallet_mode = str(paper.get("wallet_mode") or "continue")
    broker = live_broker()
    prev = _latest_before(day)
    _force_close_open(broker)
    if prev and prev.get("status") == "open":
        prev = _finalize_row(prev["date"], broker.account(), len([
            p for p in broker.positions(open_only=False)
            if str(p.get("entry_ts") or "").startswith(prev["date"]) and p.get("status") == "CLOSED"
        ]), broker.realized_today(prev["date"])) or prev
    if wallet_mode == "continue" and prev:
        starting = float(prev.get("ending_equity") or prev.get("ending_cash") or prev.get("starting_cash") or 0)
    else:
        starting = float(paper.get("starting_cash") or 100000)
    if starting <= 0:
        starting = 100000.0
    broker.set_wallet(starting, reset_realized=(wallet_mode == "new"))
    return _insert_session(day, str(paper.get("mode") or "manual"), wallet_mode, starting)


def start_session(wallet_mode: str, starting_cash: float, mode: str | None = None) -> dict[str, Any]:
    """Set today's wallet before the first trade. Rejected after any trade."""
    with _session_lock:
        return _start_session_locked(wallet_mode, starting_cash, mode)


def _start_session_locked(wallet_mode: str, starting_cash: float, mode: str | None = None) -> dict[str, Any]:
    day = _today()
    if not is_trading_day(date.fromisoformat(day)):
        raise ValueError("Today is not a trading day.")
    broker = live_broker()
    row = _row(day)
    existing = _today_positions(day)
    if existing or broker.positions(open_only=True):
        raise ValueError("Today's session already has a trade. Use the next session or reset the paper account.")
    wallet_mode = "new" if wallet_mode == "new" else "continue"
    settings = get_settings(redact=False)
    paper = settings.get("paper") or {}
    _force_close_open(broker)
    if wallet_mode == "continue":
        prev = _latest_before(day)
        if prev and prev.get("status") == "open":
            prev = _finalize_row(prev["date"], broker.account(), len([
                p for p in broker.positions(open_only=False)
                if str(p.get("entry_ts") or "").startswith(prev["date"]) and p.get("status") == "CLOSED"
            ]), broker.realized_today(prev["date"])) or prev
        starting = float(
            (prev.get("ending_equity") or prev.get("ending_cash") or prev.get("starting_cash"))
            if prev else starting_cash
        )
    else:
        starting = float(starting_cash or paper.get("starting_cash") or 100000)
    if starting <= 0:
        raise ValueError("Starting cash must be positive.")
    broker.set_wallet(starting, reset_realized=(wallet_mode == "new"))
    mode = mode or str(paper.get("mode") or "manual")
    if row:
        with get_db() as conn:
            conn.execute(
                "UPDATE paper_sessions SET mode=?, wallet_mode=?, starting_cash=?, status='open' WHERE date=?",
                (mode, wallet_mode, round(starting, 2), day),
            )
        log_event("session_wallet_updated", f"Wallet ₹{starting:,.2f}", day=day, wallet_mode=wallet_mode)
        return _row(day) or {}
    return _insert_session(day, mode, wallet_mode, starting)


def maybe_close_session() -> dict[str, Any] | None:
    with _session_lock:
        return _maybe_close_session_locked()


def _maybe_close_session_locked() -> dict[str, Any] | None:
    day = _today()
    row = _row(day)
    if not row or row.get("status") != "open":
        return row
    now = datetime.now(IST)
    if now.time() < dtime(15, 30):
        return row
    broker = live_broker()
    _force_close_open(broker, "SESSION_CLOSE")
    acct = broker.account()
    trades = len([p for p in _today_positions(day) if str(p.get("status")) == "CLOSED"])
    realized = broker.realized_today(day)
    log_event("session_close", f"Equity ₹{acct.get('equity'):,.2f}", day=day, trades=trades)
    return _finalize_row(day, acct, trades, realized)


def session_summary(account: dict[str, Any] | None = None) -> dict[str, Any] | None:
    row = ensure_session()
    if not row:
        return None
    if account is None:
        account = live_broker().account()
    out = dict(row)
    if out.get("status") == "open" and str(out.get("date")) == _today():
        live_mode = (get_settings(redact=False).get("paper") or {}).get("mode")
        if live_mode in {"manual", "autonomous"}:
            out["mode"] = live_mode
    today = _today_positions(str(row["date"]))
    out.update({
        "current_cash": account.get("cash"),
        "current_equity": account.get("equity"),
        "current_realized": live_broker().realized_today(str(row["date"])),
        "day_pnl": round(float(account.get("equity") or 0) - float(row.get("starting_cash") or 0), 2),
        "open_positions": account.get("open_positions"),
        "today_trades": len(today),
        "day_return_pct": account.get("return_pct"),
        "logs_dir": str(session_dir(row["date"])),
    })
    return out


def recent_sessions(limit: int = 30) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM paper_sessions ORDER BY date DESC LIMIT ?", (int(limit),)).fetchall()
    out = []
    for row in rows:
        d = dict(row)
        try:
            d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
        except Exception:
            d["meta"] = {}
        out.append(d)
    return out


def read_logs(day: str, kind: str = "decisions", tail: int = 200) -> list[dict[str, Any]]:
    if kind not in {"feed", "decisions", "orders", "events"}:
        raise ValueError("Unknown log kind")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("day must be YYYY-MM-DD") from exc
    path = session_dir(day) / f"{kind}.jsonl"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-max(1, min(int(tail), 2000)):]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def set_paper_settings(patch: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings(redact=False)
    paper = dict(settings.get("paper") or {})
    paper.update(patch)
    save_settings({"paper": paper})
    mode = paper.get("mode")
    if mode in {"manual", "autonomous"}:
        with get_db() as conn:
            conn.execute("UPDATE paper_sessions SET mode=? WHERE date=?", (mode, _today()))
    log_event("paper_settings", str({k: paper.get(k) for k in ("mode", "wallet_mode", "starting_cash", "autonomous_scan_seconds", "autonomous_use_ai")}))
    return paper
