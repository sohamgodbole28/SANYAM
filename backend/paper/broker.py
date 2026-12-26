"""Genuine paper-trading broker for Nifty options.

This is not a spreadsheet of trades. It maintains a cash account, position lot,
order lifecycle, fills, statutory charges, realized/unrealized P&L and
stop/target management. The same class is used by:

* the live terminal (quotes from the current snapshot), and
* the historical replay/practice runner (quotes from a causal option surface).

The broker never places a real order. Execution is simulated against the
bid/ask of the supplied quote, with a tick of slippage on market orders and a
full charge breakdown on every fill.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR, NIFTY_LOT_SIZE
from backend.market.calendar import IST

TICK = 0.05
FREEZE_QTY = 1800          # NSE Nifty options freeze quantity (conservative)
DEFAULT_SLIPPAGE_TICKS = 1
LIVE_DB = DATA_DIR / "paper.db"


def round_tick(value: float, direction: str | None = None) -> float:
    """Round to the Nifty option tick (0.05). Direction can be up/down/nearest."""
    if value <= 0:
        return TICK
    raw = value / TICK
    if direction == "up":
        n = math.ceil(raw - 1e-9)
    elif direction == "down":
        n = math.floor(raw + 1e-9)
    else:
        n = round(raw)
    return round(max(n * TICK, TICK), 2)


def leg_charges(price: float, qty: int, side: str) -> dict[str, float]:
    """Per-leg statutory + brokerage charges (buy or sell)."""
    value = max(float(price), 0.0) * max(int(qty), 0)
    buy = side.upper() == "BUY"
    brokerage = 20.0
    exchange = value * 0.00035
    sebi = value * 0.000001
    stt = 0.0 if buy else value * 0.001
    stamp = value * 0.00003 if buy else 0.0
    ipft = value * 0.000005
    gst = (brokerage + exchange + sebi + ipft) * 0.18
    total = brokerage + exchange + sebi + stt + stamp + ipft + gst
    return {
        "brokerage": round(brokerage, 2),
        "exchange": round(exchange, 2),
        "sebi": round(sebi, 2),
        "stt": round(stt, 2),
        "stamp": round(stamp, 2),
        "ipft": round(ipft, 2),
        "gst": round(gst, 2),
        "total": round(total, 2),
    }


def _quote_ok(quote: dict[str, Any] | None) -> bool:
    if not quote:
        return False
    try:
        bid = float(quote.get("bid") or 0)
        ask = float(quote.get("ask") or 0)
        ltp = float(quote.get("ltp") or 0)
    except (TypeError, ValueError):
        return False
    return bid > 0 and ask > bid and ltp > 0


class PaperBroker:
    def __init__(
        self,
        db_path: Path | str = LIVE_DB,
        book: str = "live",
        starting_cash: float = 100_000.0,
        slippage_ticks: int = DEFAULT_SLIPPAGE_TICKS,
    ):
        self.book = book
        self.db_path = str(db_path)
        self.slippage_ticks = max(int(slippage_ticks), 0)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15)
        self.conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()
        self._ensure_account(starting_cash)

    # ------------------------------------------------------------------
    # Schema / account
    # ------------------------------------------------------------------
    def _init_schema(self) -> None:
        with self._lock, self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pb_account (
                    book TEXT PRIMARY KEY,
                    starting_cash REAL NOT NULL,
                    cash REAL NOT NULL,
                    realized REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pb_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    strike REAL NOT NULL,
                    option_type TEXT NOT NULL,
                    expiry TEXT,
                    qty INTEGER NOT NULL,
                    lots INTEGER NOT NULL,
                    avg_price REAL NOT NULL,
                    sl REAL,
                    tp REAL,
                    status TEXT NOT NULL,
                    entry_ts TEXT NOT NULL,
                    exit_ts TEXT,
                    exit_price REAL,
                    entry_charges REAL NOT NULL DEFAULT 0,
                    exit_charges REAL NOT NULL DEFAULT 0,
                    realized_pnl REAL,
                    tag TEXT,
                    signal_id INTEGER,
                    meta TEXT,
                    mfe_premium REAL,
                    mae_premium REAL,
                    initial_sl REAL,
                    peak_close REAL,
                    exit_reason TEXT
                );
                CREATE TABLE IF NOT EXISTS pb_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    order_type TEXT NOT NULL,
                    limit_price REAL,
                    status TEXT NOT NULL,
                    fill_price REAL,
                    fill_ts TEXT,
                    charges REAL,
                    position_id INTEGER,
                    tag TEXT,
                    reason TEXT,
                    meta TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_pb_pos_book ON pb_positions(book, status);
                CREATE INDEX IF NOT EXISTS idx_pb_ord_book ON pb_orders(book, id DESC);
                """
            )
            try:
                cols = {row[1] for row in self.conn.execute("PRAGMA table_info(pb_positions)").fetchall()}
                if "exit_reason" not in cols:
                    self.conn.execute("ALTER TABLE pb_positions ADD COLUMN exit_reason TEXT")
                if "initial_sl" not in cols:
                    self.conn.execute("ALTER TABLE pb_positions ADD COLUMN initial_sl REAL")
                if "peak_close" not in cols:
                    self.conn.execute("ALTER TABLE pb_positions ADD COLUMN peak_close REAL")
            except Exception:
                pass

    def _ensure_account(self, starting_cash: float) -> None:
        now = datetime.now(IST).isoformat()
        with self._lock, self.conn:
            row = self.conn.execute("SELECT book FROM pb_account WHERE book=?", (self.book,)).fetchone()
            if not row:
                self.conn.execute(
                    "INSERT INTO pb_account(book, starting_cash, cash, realized, created_at, updated_at) VALUES(?,?,?,?,?,?)",
                    (self.book, float(starting_cash), float(starting_cash), 0.0, now, now),
                )

    def reset(self, starting_cash: float | None = None) -> dict[str, Any]:
        with self._lock, self.conn:
            acct = self.conn.execute("SELECT starting_cash FROM pb_account WHERE book=?", (self.book,)).fetchone()
            cash = float(starting_cash if starting_cash is not None else (acct["starting_cash"] if acct else 100_000))
            now = datetime.now(IST).isoformat()
            self.conn.execute("DELETE FROM pb_positions WHERE book=?", (self.book,))
            self.conn.execute("DELETE FROM pb_orders WHERE book=?", (self.book,))
            self.conn.execute(
                "INSERT INTO pb_account(book, starting_cash, cash, realized, created_at, updated_at) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(book) DO UPDATE SET starting_cash=excluded.starting_cash, "
                "cash=excluded.cash, realized=0, updated_at=excluded.updated_at",
                (self.book, cash, cash, 0.0, now, now),
            )
        return self.account()

    def set_wallet(self, starting_cash: float, reset_realized: bool = False) -> dict[str, Any]:
        """Set the wallet for a new paper session without deleting trade history."""
        cash = max(float(starting_cash), 0.0)
        now = datetime.now(IST).isoformat()
        with self._lock, self.conn:
            acct = self.conn.execute("SELECT realized FROM pb_account WHERE book=?", (self.book,)).fetchone()
            realized = 0.0 if reset_realized else float((acct or {})["realized"] or 0)
            self.conn.execute(
                "INSERT INTO pb_account(book, starting_cash, cash, realized, created_at, updated_at) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(book) DO UPDATE SET starting_cash=excluded.starting_cash, "
                "cash=excluded.cash, realized=excluded.realized, updated_at=excluded.updated_at",
                (self.book, cash, cash, realized, now, now),
            )
        return self.account()

    def _account_row(self) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM pb_account WHERE book=?", (self.book,)).fetchone()
        return dict(row) if row else {}

    def account(self, marks: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
        """Cash, equity, deployed premium and unrealized P&L.

        marks: optional {position_id: quote}. If omitted, positions are valued
        at their entry price (useful only immediately after a fill).
        """
        with self._lock:
            acct = self._account_row()
            positions = self.positions(open_only=True)
        marks = marks or {}
        market_value = 0.0
        unrealized = 0.0
        deployed = 0.0
        est_exit_charges = 0.0
        for p in positions:
            q = marks.get(int(p["id"])) or {}
            bid = float(q.get("bid") or p["avg_price"])
            val = bid * int(p["qty"])
            market_value += val
            unrealized += (bid - float(p["avg_price"])) * int(p["qty"])
            deployed += float(p["avg_price"]) * int(p["qty"])
            est_exit_charges += leg_charges(bid, int(p["qty"]), "SELL")["total"]
        cash = float(acct.get("cash") or 0)
        equity = cash + market_value - est_exit_charges
        return {
            "book": self.book,
            "starting_cash": round(float(acct.get("starting_cash") or 0), 2),
            "cash": round(cash, 2),
            "equity": round(equity, 2),
            "realized_pnl": round(float(acct.get("realized") or 0), 2),
            "unrealized_pnl": round(unrealized, 2),
            "deployed_premium": round(deployed, 2),
            "market_value": round(market_value, 2),
            "estimated_exit_charges": round(est_exit_charges, 2),
            "open_positions": len(positions),
            "return_pct": round((equity - float(acct.get("starting_cash") or 0)) / float(acct.get("starting_cash") or 1) * 100, 3),
            "updated_at": acct.get("updated_at"),
        }

    # ------------------------------------------------------------------
    # Orders / positions
    # ------------------------------------------------------------------
    def positions(self, open_only: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM pb_positions WHERE book=?"
        if open_only:
            sql += " AND status='OPEN'"
        sql += " ORDER BY id DESC"
        with self._lock:
            rows = self.conn.execute(sql, (self.book,)).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            try:
                d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out

    def get_position(self, position_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM pb_positions WHERE book=? AND id=?", (self.book, position_id)).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
        except Exception:
            d["meta"] = {}
        return d

    def orders(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM pb_orders WHERE book=? ORDER BY id DESC LIMIT ?", (self.book, int(limit))
            ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            try:
                d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out

    def _record_order(self, *, ts: str, symbol: str, side: str, qty: int, order_type: str,
                      limit_price: float | None, status: str, fill_price: float | None,
                      fill_ts: str | None, charges: float, position_id: int | None,
                      tag: str | None, reason: str | None, meta: dict[str, Any] | None) -> int:
        with self._lock, self.conn:
            cur = self.conn.execute(
                """INSERT INTO pb_orders(book, ts, symbol, side, qty, order_type, limit_price, status,
                   fill_price, fill_ts, charges, position_id, tag, reason, meta)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (self.book, ts, symbol, side, int(qty), order_type, limit_price, status,
                 fill_price, fill_ts, float(charges), position_id, tag, reason,
                 json.dumps(meta or {}, default=str)),
            )
            return int(cur.lastrowid)

    def _create_position(self, *, now: str, symbol: str, strike: float, option_type: str,
                         expiry: str | None, qty: int, fill_price: float, sl: float | None,
                         tp: float | None, entry_charges: float, tag: str | None,
                         signal_id: int | None, meta: dict[str, Any] | None) -> int:
        lots = max(int(qty) // NIFTY_LOT_SIZE, 0)
        with self._lock, self.conn:
            cur = self.conn.execute(
                """INSERT INTO pb_positions(book, symbol, strike, option_type, expiry, qty, lots,
                   avg_price, sl, tp, status, entry_ts, entry_charges, tag, signal_id, meta,
                   mfe_premium, mae_premium, initial_sl, peak_close, exit_reason)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (self.book, symbol, float(strike), option_type.upper(), expiry, int(qty), lots,
                 float(fill_price), sl, tp, "OPEN", now, float(entry_charges), tag, signal_id,
                 json.dumps(meta or {}, default=str), float(fill_price), float(fill_price),
                 float(sl) if sl else None, float(fill_price), None),
            )
            return int(cur.lastrowid)

    def _update_cash(self, delta: float, realized_delta: float = 0.0) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "UPDATE pb_account SET cash=cash+?, realized=realized+?, updated_at=? WHERE book=?",
                (float(delta), float(realized_delta), datetime.now(IST).isoformat(), self.book),
            )

    def place_order(
        self,
        *,
        side: str,
        qty: int,
        quote: dict[str, Any] | None,
        now: str,
        symbol: str = "NIFTY",
        strike: float | None = None,
        option_type: str | None = None,
        expiry: str | None = None,
        order_type: str = "MARKET",
        limit_price: float | None = None,
        sl: float | None = None,
        tp: float | None = None,
        tag: str | None = None,
        signal_id: int | None = None,
        meta: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        side = side.upper()
        qty = int(qty)
        if side not in {"BUY", "SELL"}:
            return {"ok": False, "error": "side must be BUY or SELL"}
        if qty <= 0:
            return {"ok": False, "error": "quantity must be positive"}
        if qty % NIFTY_LOT_SIZE != 0:
            return {"ok": False, "error": f"quantity must be a multiple of the Nifty lot ({NIFTY_LOT_SIZE})"}
        if qty > FREEZE_QTY:
            return {"ok": False, "error": f"quantity exceeds the Nifty freeze quantity ({FREEZE_QTY})"}
        if not _quote_ok(quote):
            return {"ok": False, "error": "no executable two-sided quote"}

        if side == "BUY":
            ask = float(quote["ask"])
            slip = self.slippage_ticks * TICK
            if order_type.upper() == "MARKET":
                fill = round_tick(ask + slip, "up")
            else:
                if limit_price is None:
                    return {"ok": False, "error": "limit order requires limit_price"}
                if float(limit_price) < ask:
                    return {
                        "ok": False,
                        "error": (
                            f"Resting limit buy at ₹{limit_price} is below the ask ₹{ask}. "
                            f"This paper broker only fills marketable orders; use MARKET or a crossing limit."
                        ),
                    }
                fill = round_tick(min(ask, float(limit_price)), "down")
            charges = leg_charges(fill, qty, "BUY")
            cost = fill * qty + charges["total"]
            acct = self._account_row()
            if cost > float(acct.get("cash") or 0) + 1e-6:
                return {"ok": False, "error": f"insufficient paper cash: need ₹{cost:.2f}, available ₹{float(acct.get('cash') or 0):.2f}"}
            self._update_cash(-cost)
            pos_id = self._create_position(
                now=now, symbol=symbol, strike=float(strike or 0), option_type=option_type or "CE",
                expiry=expiry, qty=qty, fill_price=fill, sl=float(sl) if sl else None,
                tp=float(tp) if tp else None, entry_charges=charges["total"], tag=tag,
                signal_id=signal_id, meta=meta,
            )
            oid = self._record_order(ts=now, symbol=symbol, side=side, qty=qty, order_type=order_type.upper(),
                                     limit_price=limit_price, status="FILLED", fill_price=fill, fill_ts=now,
                                     charges=charges["total"], position_id=pos_id, tag=tag, reason=reason,
                                     meta={**(meta or {}), "charges_breakdown": charges, "strike": strike,
                                           "option_type": option_type, "expiry": expiry,
                                           "signal_id": signal_id})
            return {"ok": True, "status": "FILLED", "order_id": oid, "position_id": pos_id,
                    "fill_price": fill, "qty": qty, "charges": charges, "slippage": round(fill - ask, 2)}

        # SELL: only closing an existing long option position. No naked shorts.
        pos = None
        pos_id_hint = (meta or {}).get("position_id")
        if pos_id_hint:
            pos = self.get_position(int(pos_id_hint))
        if pos is None or pos["status"] != "OPEN":
            open_positions = self.positions(open_only=True)
            if len(open_positions) == 1:
                pos = open_positions[0]
        if pos is None or pos["status"] != "OPEN":
            return {"ok": False, "error": "no open long position to sell (NiftySignal is buy-only on entry)"}
        if qty > int(pos["qty"]):
            return {"ok": False, "error": f"sell quantity {qty} exceeds open position {pos['qty']}"}
        bid = float(quote["bid"])
        slip = self.slippage_ticks * TICK
        if order_type.upper() == "MARKET":
            fill = round_tick(bid - slip, "down")
        else:
            if limit_price is None:
                return {"ok": False, "error": "limit order requires limit_price"}
            if float(limit_price) > bid:
                return {
                    "ok": False,
                    "error": (
                        f"Resting limit sell at ₹{limit_price} is above the bid ₹{bid}. "
                        f"This paper broker only fills marketable orders; use MARKET or a crossing limit."
                    ),
                }
            fill = round_tick(max(bid, float(limit_price)), "up")
        charges = leg_charges(fill, qty, "SELL")
        proceeds = fill * qty - charges["total"]
        entry_charges_alloc = float(pos["entry_charges"]) * (qty / max(int(pos["qty"]), 1))
        realized = (fill - float(pos["avg_price"])) * qty - entry_charges_alloc - charges["total"]
        self._update_cash(proceeds, realized)
        with self._lock, self.conn:
            remaining = int(pos["qty"]) - qty
            if remaining <= 0:
                self.conn.execute(
                    "UPDATE pb_positions SET status='CLOSED', exit_ts=?, exit_price=?, exit_charges=?, "
                    "realized_pnl=?, exit_reason=? WHERE book=? AND id=?",
                    (now, fill, charges["total"], realized, reason or "CLOSE", self.book, pos["id"]),
                )
            else:
                self.conn.execute(
                    "UPDATE pb_positions SET qty=?, lots=?, entry_charges=entry_charges-?, exit_charges=exit_charges+?, "
                    "realized_pnl=COALESCE(realized_pnl,0)+? WHERE book=? AND id=?",
                    (remaining, remaining // NIFTY_LOT_SIZE, entry_charges_alloc, charges["total"],
                     realized, self.book, pos["id"]),
                )
        oid = self._record_order(ts=now, symbol=symbol, side=side, qty=qty, order_type=order_type.upper(),
                                 limit_price=limit_price, status="FILLED", fill_price=fill, fill_ts=now,
                                 charges=charges["total"], position_id=int(pos["id"]), tag=tag, reason=reason,
                                 meta={**(meta or {}), "charges_breakdown": charges,
                                       "signal_id": pos.get("signal_id")})
        return {"ok": True, "status": "FILLED", "order_id": oid, "position_id": int(pos["id"]),
                "fill_price": fill, "qty": qty, "charges": charges, "realized_pnl": round(realized, 2),
                "slippage": round(bid - fill, 2)}

    def open_from_signal(self, signal: dict[str, Any], quote: dict[str, Any], now: str, meta_extra: dict[str, Any] | None = None) -> dict[str, Any]:
        contract = signal.get("contract") or {}
        qty = int(contract.get("quantity") or 0)
        if not qty:
            return {"ok": False, "error": "signal has no executable quantity"}
        return self.place_order(
            side="BUY", qty=qty, quote=quote, now=now,
            symbol=contract.get("symbol") or "NIFTY",
            strike=float(contract.get("strike") or 0),
            option_type=contract.get("option_type") or "CE",
            expiry=contract.get("expiry"),
            sl=float((contract.get("stop_loss") or {}).get("premium") or 0) or None,
            tp=float((contract.get("target") or {}).get("premium") or 0) or None,
            tag=(signal.get("setup") or {}).get("setup_id"),
            signal_id=signal.get("id"),
            meta={
                "contract": contract,
                "engine_mode": str(signal.get("engine_mode") or "sanyam"),
                "setup": (signal.get("setup") or {}).get("name"),
                "confidence": signal.get("confidence"),
                "entry_zone": signal.get("entry_zone"),
                "signal_ask": contract.get("ask"),
                "signal_premium": contract.get("premium"),
                "rationale": (signal.get("rationale") or [])[:3],
                **(meta_extra or {}),
            },
            reason="SIGNAL_ENTRY",
        )

    def close_position(self, position_id: int, quote: dict[str, Any], now: str,
                       reason: str = "MANUAL") -> dict[str, Any]:
        if not _quote_ok(quote):
            return {"ok": False, "error": "no executable two-sided quote"}
        pos = self.get_position(position_id)
        if not pos or pos["status"] != "OPEN":
            return {"ok": False, "error": "position is not open"}
        return self.place_order(
            side="SELL", qty=int(pos["qty"]), quote=quote, now=now, symbol=pos["symbol"],
            strike=float(pos["strike"]), option_type=pos["option_type"], expiry=pos["expiry"],
            order_type="MARKET", tag=pos.get("tag"), signal_id=pos.get("signal_id"),
            meta={"position_id": int(position_id), "exit_reason": reason},
            reason=reason,
        )

    # ------------------------------------------------------------------
    # Mark-to-market / protective exits
    # ------------------------------------------------------------------
    def mark_to_market(
        self,
        quotes: dict[int, dict[str, Any]],
        *,
        now: str,
        session: dict[str, Any] | None = None,
        bars: dict[int, dict[str, Any]] | None = None,
        square_off_minutes: int = 10,
        breakeven_trigger_pct: float = 0.0,
        breakeven_lock_pct: float = 0.0,
        trail_pct: float = 0.0,
        max_hold_minutes: int = 0,
        profit_lock_trigger_pct: float = 0.0,
        profit_lock_giveback_pct: float = 0.0,
        momentum_exit: bool = False,
        momentum_min_profit_pct: float = 0.0,
        momentum_score_min: float = 0.10,
        micro_direction: str | None = None,
        micro_score: float | None = None,
    ) -> dict[str, Any]:
        """Update MFE/MAE and enforce SL/TP/auto square-off.

        quotes: {position_id: quote}. bars: optional {position_id: 1m OHLC bar}
        used by replay to evaluate intrabar SL/TP conditions. Live mode omits
        bars and uses the latest LTP.

        Protective management is optional and causal:
        * break-even uses the MFE observed on *previous* marks,
        * trailing uses the prior MFE (never the current bar's high), so a bar
          cannot first move the stop and then be stopped by its own wick,
        * the profit ratchet arms only after a prior-close gain and gives back
          a share of the *peak gain*, so its floor never falls below entry,
        * the momentum exit needs an opposing completed-candle direction and a
          configurable score floor, plus a minimum open-profit buffer,
        * a time stop is evaluated from the recorded entry timestamp.
        """
        bars = bars or {}
        closed: list[dict[str, Any]] = []
        for pos in self.positions(open_only=True):
            pid = int(pos["id"])
            q = quotes.get(pid)
            if not _quote_ok(q):
                continue
            ltp = float(q.get("ltp") or 0)
            entry = float(pos["avg_price"])
            sl = float(pos["sl"]) if pos.get("sl") else None
            tp = float(pos["tp"]) if pos.get("tp") else None
            prior_mfe = float(pos.get("mfe_premium") or entry)
            prior_peak = float(pos.get("peak_close") or entry)
            # LuxAlgo SMC positions are managed by their own structural stop /
            # R:R target only. Sanyam's trailing/breakeven/profit-ratchet/
            # momentum/time exits stay isolated to Sanyam positions.
            is_lux = str((pos.get("meta") or {}).get("engine_mode") or "sanyam") == "luxalgo"
            breakeven_trigger_pct = 0.0 if is_lux else breakeven_trigger_pct
            breakeven_lock_pct = 0.0 if is_lux else breakeven_lock_pct
            trail_pct = 0.0 if is_lux else trail_pct
            max_hold_minutes = 0 if is_lux else max_hold_minutes
            profit_lock_trigger_pct = 0.0 if is_lux else profit_lock_trigger_pct
            profit_lock_giveback_pct = 0.0 if is_lux else profit_lock_giveback_pct
            momentum_exit = False if is_lux else momentum_exit
            trailing_sl = self._protective_stop(
                entry, prior_peak, sl,
                breakeven_trigger_pct=breakeven_trigger_pct,
                breakeven_lock_pct=breakeven_lock_pct,
                trail_pct=trail_pct,
            )
            if trailing_sl is not None and (sl is None or trailing_sl > sl + 1e-9):
                sl = trailing_sl
                with self._lock, self.conn:
                    self.conn.execute(
                        "UPDATE pb_positions SET sl=? WHERE book=? AND id=?",
                        (round(sl, 2), self.book, pid),
                    )
            # Track excursions at every mark, including the intrabar range.
            bar_early = bars.get(pid)
            mfe = max(prior_mfe, ltp,
                      float(bar_early.get("h") or ltp) if bar_early else ltp)
            mae = min(float(pos.get("mae_premium") or entry), ltp,
                      float(bar_early.get("l") or ltp) if bar_early else ltp)
            peak_close = max(prior_peak, ltp)
            with self._lock, self.conn:
                self.conn.execute(
                    "UPDATE pb_positions SET mfe_premium=?, mae_premium=?, peak_close=? "
                    "WHERE book=? AND id=?",
                    (mfe, mae, peak_close, self.book, pid),
                )
            exit_quote = None
            reason = None
            bar = bars.get(pid)
            if bar:
                low = float(bar.get("l") or 0)
                high = float(bar.get("h") or 0)
                open_px = float(bar.get("o") or 0)
                if sl is not None and low <= sl:
                    price = min(sl, open_px) if open_px and open_px < sl else sl
                    price = round_tick(price - self.slippage_ticks * TICK, "down")
                    exit_quote = {"bid": price, "ask": price + TICK, "ltp": price}
                    reason = "SL"
                elif tp is not None and high >= tp:
                    price = max(tp, open_px) if open_px and open_px > tp else tp
                    exit_quote = {"bid": price, "ask": price + TICK, "ltp": price}
                    reason = "TARGET"
            if exit_quote is None:
                if sl is not None and ltp <= sl:
                    exit_quote = q
                    reason = "SL"
                elif tp is not None and ltp >= tp:
                    exit_quote = q
                    reason = "TARGET"
            # Profit ratchet: after the trade has earned a real buffer, give
            # back at most `profit_lock_giveback_pct` of the *peak gain* — never
            # the peak price. The floor therefore always stays above entry.
            if exit_quote is None and profit_lock_trigger_pct > 0 and profit_lock_giveback_pct > 0:
                arm = entry * (1 + profit_lock_trigger_pct / 100)
                if prior_peak >= arm:
                    gain = prior_peak - entry
                    floor = prior_peak - gain * min(max(profit_lock_giveback_pct, 0), 100) / 100
                    floor = max(entry, floor)
                    if ltp <= floor:
                        exit_quote = q
                        reason = "PROFIT_LOCK"
            # Microstructure reversal: only when the trade already has a buffer
            # and the short-horizon move is strong enough to be signal, not noise.
            if exit_quote is None and momentum_exit and micro_direction:
                opposing = (
                    (pos["option_type"].upper() == "CE" and micro_direction == "bearish") or
                    (pos["option_type"].upper() == "PE" and micro_direction == "bullish")
                )
                strong = micro_score is None or abs(float(micro_score)) >= float(momentum_score_min or 0)
                if opposing and strong and ltp >= entry * (1 + max(momentum_min_profit_pct, 0) / 100):
                    exit_quote = q
                    reason = "MOMENTUM_EXIT"
            if exit_quote is None and max_hold_minutes:
                try:
                    held = (datetime.fromisoformat(now) - datetime.fromisoformat(pos["entry_ts"])).total_seconds() / 60
                except Exception:
                    held = 0
                if held >= float(max_hold_minutes):
                    exit_quote = q
                    reason = "TIME_STOP"
            if exit_quote is None and session:
                minutes_left = session.get("minutes_to_close")
                if minutes_left is not None and minutes_left <= square_off_minutes:
                    exit_quote = q
                    reason = "TIME"
            if exit_quote and reason:
                res = self.close_position(pid, exit_quote, now, reason)
                if res.get("ok"):
                    closed.append(res)
        return {"closed": closed}

    @staticmethod
    def _protective_stop(
        entry: float,
        prior_mfe: float,
        current_sl: float | None,
        *,
        breakeven_trigger_pct: float = 0.0,
        breakeven_lock_pct: float = 0.0,
        trail_pct: float = 0.0,
    ) -> float | None:
        """Return a tightened stop from prior excursions, or None."""
        best = current_sl
        if entry <= 0:
            return best
        if breakeven_trigger_pct > 0 and prior_mfe >= entry * (1 + breakeven_trigger_pct / 100):
            lock = entry * (1 + max(breakeven_lock_pct, 0.0) / 100)
            best = max(best or 0, lock)
        if trail_pct > 0 and prior_mfe > entry:
            trail = prior_mfe * (1 - trail_pct / 100)
            best = max(best or 0, trail)
        if best is not None:
            # A sell stop is rounded up so it is never looser than intended.
            best = round_tick(best, "up")
        return best

    def realized_today(self, d: str | None = None) -> float:
        d = d or datetime.now(IST).date().isoformat()
        with self._lock:
            row = self.conn.execute(
                "SELECT COALESCE(SUM(realized_pnl),0) AS pnl FROM pb_positions "
                "WHERE book=? AND status='CLOSED' AND substr(exit_ts,1,10)=?",
                (self.book, d),
            ).fetchone()
        return round(float(row["pnl"] or 0), 2)

    def trade_history(self, limit: int = 200, closed_only: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM pb_positions WHERE book=?"
        if closed_only:
            sql += " AND status='CLOSED'"
        sql += " ORDER BY id DESC LIMIT ?"
        with self._lock:
            rows = self.conn.execute(sql, (self.book, int(limit))).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            try:
                d["meta"] = json.loads(d["meta"]) if d.get("meta") else {}
            except Exception:
                d["meta"] = {}
            entry = float(d.get("avg_price") or 0)
            d["mfe_pct"] = round((float(d["mfe_premium"] or entry) - entry) / entry * 100, 2) if entry else None
            d["mae_pct"] = round((float(d["mae_premium"] or entry) - entry) / entry * 100, 2) if entry else None
            d["net_pct"] = round(float(d.get("realized_pnl") or 0) / (entry * int(d.get("qty") or 1)) * 100, 2) if entry else None
            out.append(d)
        return out


# ---------------------------------------------------------------------------
# Live broker singleton (separate DB from replay accounts)
# ---------------------------------------------------------------------------
_live: PaperBroker | None = None
_live_lock = threading.Lock()


def live_broker() -> PaperBroker:
    global _live
    with _live_lock:
        if _live is None:
            _live = PaperBroker(LIVE_DB, book="live", starting_cash=100_000)
        return _live


def quote_from_snapshot(snapshot: dict[str, Any], strike: float, option_type: str) -> dict[str, Any] | None:
    from backend.quant.optionchain import leg_for
    chain = snapshot.get("option_chain") or {}
    leg = leg_for(chain, float(strike), option_type)
    if not leg:
        return None
    ts = (snapshot.get("meta") or {}).get("now_ist")
    return {
        "bid": float(leg.get("bid") or 0),
        "ask": float(leg.get("ask") or 0),
        "ltp": float(leg.get("ltp") or 0),
        "mid": float(leg.get("mid") or 0),
        "spread_pct": float(leg.get("spread_pct") or 0),
        "ts": ts,
        "source": (snapshot.get("meta") or {}).get("source"),
        "strike": float(strike),
        "option_type": option_type.upper(),
    }


def quote_for_position(snapshot: dict[str, Any], position: dict[str, Any]) -> dict[str, Any] | None:
    return quote_from_snapshot(snapshot, float(position["strike"]), position["option_type"])
