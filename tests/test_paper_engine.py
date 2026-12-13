"""Paper-engine entry path: gates, fills, duplicate/position limits and logs."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from backend.market.calendar import IST
from backend.paper.broker import PaperBroker
from backend.services import paper_service, paper_sessions as ps


def _snapshot(strikes=(26000, 26100)):
    legs = {}
    for i, strike in enumerate(strikes):
        legs[strike] = {
            "strike": strike,
            "ce": {"bid": 100.0 + i * 10, "ask": 100.5 + i * 10, "ltp": 100.2 + i * 10,
                   "mid": 100.25 + i * 10, "spread_pct": 0.5},
            "pe": {"bid": 90.0 + i * 10, "ask": 90.5 + i * 10, "ltp": 90.2 + i * 10,
                   "mid": 90.25 + i * 10, "spread_pct": 0.5},
        }
    return {
        "spot": {"price": 26040.0},
        "option_chain": {"strikes": list(legs.values()), "pcr": 1.2, "max_pain": 26000},
        "session": {"label": "Live", "market_open": True},
        "meta": {"source": "test", "feed_health": {"ok": True}, "now_ist": "2026-12-14T10:00:00+05:30"},
    }


def _signal(strike=26000, side="CE", qty=65):
    return {
        "action": "BUY_CALL" if side == "CE" else "BUY_PUT",
        "confidence": 70,
        "id": 11,
        "contract": {
            "contract_label": f"NIFTY 15 Dec 2026 {strike} {side}",
            "symbol": "NIFTY",
            "strike": strike,
            "option_type": side,
            "expiry": "2026-12-15",
            "quantity": qty,
            "lots": 1,
            "premium": 100.5,
            "stop_loss": {"premium": 88.0},
            "target": {"premium": 122.0},
        },
        "setup": {"name": "Test setup", "setup_id": "test"},
        "entry_zone": {"low": 98.0, "high": 104.0},
    }


class AutonomousEntryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.broker = PaperBroker(root / "paper.db", book="test")
        self._old_sessions = ps.SESSIONS_DIR
        ps.SESSIONS_DIR = root / "sessions"
        self._patches = [
            patch.object(paper_service, "live_broker", return_value=self.broker),
            patch.object(ps, "ensure_session", return_value={"date": datetime.now(IST).date().isoformat()}),
            patch("backend.store.get_settings", return_value={"risk": {"max_open_positions": 2}}),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        ps.SESSIONS_DIR = self._old_sessions
        self.broker.conn.close()
        self._tmp.cleanup()

    def test_entry_fills_and_writes_order_log(self):
        res = paper_service.open_signal(_signal(), _snapshot(), "autonomous")
        self.assertTrue(res.get("ok"), res)
        self.assertEqual(res["position"]["status"], "OPEN")
        stored = self.broker.get_position(int(res["position_id"]))
        self.assertEqual(stored["meta"]["origin"], "autonomous")
        order = self.broker.orders(1)[0]
        self.assertEqual(order["meta"]["signal_id"], 11)
        orders = ps.read_logs(datetime.now(IST).date().isoformat(), "orders", 10)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["side"], "BUY")
        self.assertEqual(orders[0]["origin"], "autonomous")
        self.assertEqual(orders[0]["signal_id"], 11)
        events = ps.read_logs(datetime.now(IST).date().isoformat(), "events", 10)
        self.assertEqual(events[0]["event"], "paper_entry")

    def test_same_contract_is_not_doubled(self):
        self.assertTrue(paper_service.open_signal(_signal(), _snapshot(), "autonomous").get("ok"))
        second = paper_service.open_signal(_signal(), _snapshot(), "autonomous")
        self.assertFalse(second.get("ok"))
        self.assertIn("already open", second.get("error", ""))

    def test_position_limit_is_enforced(self):
        with patch("backend.store.get_settings", return_value={"risk": {"max_open_positions": 1}}):
            self.assertTrue(paper_service.open_signal(_signal(26000), _snapshot(), "autonomous").get("ok"))
            second = paper_service.open_signal(_signal(26100), _snapshot(), "autonomous")
        self.assertFalse(second.get("ok"))
        self.assertIn("Maximum open", second.get("error", ""))

    def test_closed_market_is_rejected(self):
        snap = _snapshot()
        snap["session"]["market_open"] = False
        res = paper_service.open_signal(_signal(), snap, "manual")
        self.assertFalse(res.get("ok"))
        self.assertIn("closed", res.get("error", "").lower())

    def test_stale_feed_is_rejected(self):
        snap = _snapshot()
        snap["meta"]["feed_health"] = {"ok": False, "reason": "Chain stale"}
        res = paper_service.open_signal(_signal(), snap, "manual")
        self.assertFalse(res.get("ok"))
        self.assertIn("stale", res.get("error", "").lower())


if __name__ == "__main__":
    unittest.main()


class WalletRolloverTest(unittest.TestCase):
    """Continue uses yesterday's ending equity; new fund starts clean."""

    def setUp(self):
        import backend.store as store

        self.store = store
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.broker = PaperBroker(root / "paper.db", book="test")
        self._old_sessions = ps.SESSIONS_DIR
        ps.SESSIONS_DIR = root / "sessions"
        self._patches = [
            patch.object(store, "DB_PATH", root / "nifty.db"),
            patch.object(ps, "live_broker", return_value=self.broker),
            patch.object(ps, "is_trading_day", return_value=True),
            patch.object(ps, "_today", return_value="2026-12-14"),
            patch.object(ps, "get_settings", return_value={
                "paper": {"mode": "manual", "wallet_mode": "continue", "starting_cash": 100000.0},
            }),
        ]
        for p in self._patches:
            p.start()
        store.ensure_db()
        with store.get_db() as conn:
            conn.execute(
                "INSERT INTO paper_sessions(date, mode, wallet_mode, starting_cash, ending_cash, "
                "ending_equity, realized_pnl, trades, status, created_at) "
                "VALUES('2026-12-11','manual','continue',100000,112345,112345,12345,4,'closed','2026-12-11T15:30:00')"
            )

    def tearDown(self):
        for p in self._patches:
            p.stop()
        ps.SESSIONS_DIR = self._old_sessions
        self.broker.conn.close()
        self._tmp.cleanup()

    def test_continue_uses_previous_ending_equity(self):
        row = ps.ensure_session()
        self.assertEqual(row["date"], "2026-12-14")
        self.assertEqual(row["wallet_mode"], "continue")
        self.assertEqual(row["starting_cash"], 112345.0)
        self.assertEqual(self.broker.account()["cash"], 112345.0)

    def test_new_fund_resets_wallet_and_realized(self):
        ps.ensure_session()
        row = ps.start_session("new", 50000.0)
        self.assertEqual(row["wallet_mode"], "new")
        self.assertEqual(row["starting_cash"], 50000.0)
        acct = self.broker.account()
        self.assertEqual(acct["cash"], 50000.0)
        self.assertEqual(acct["realized_pnl"], 0.0)

    def test_continue_ignores_todays_new_fund_selection(self):
        ps.ensure_session()
        ps.start_session("new", 50000.0)
        row = ps.start_session("continue", 50000.0)
        self.assertEqual(row["starting_cash"], 112345.0)
        self.assertEqual(self.broker.account()["cash"], 112345.0)


class SessionStartRouteTest(unittest.TestCase):
    def test_holiday_saves_rule_for_next_session(self):
        from fastapi.testclient import TestClient
        import backend.app as appmod

        with patch.object(appmod, "start_session", side_effect=ValueError("Today is not a trading day.")), \
             patch.object(appmod, "set_paper_settings", return_value={"wallet_mode": "new"}), \
             patch.object(appmod, "session_summary", return_value={"date": "2026-12-14"}):
            client = TestClient(appmod.app)
            res = client.post("/api/paper/session/start",
                              json={"wallet_mode": "new", "starting_cash": 50000})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("pending"))
        self.assertIn("next trading session", body.get("note", "").lower())

    def test_invalid_wallet_amount_is_400(self):
        from fastapi.testclient import TestClient
        import backend.app as appmod

        client = TestClient(appmod.app)
        res = client.post("/api/paper/session/start",
                          json={"wallet_mode": "new", "starting_cash": "not-a-number"})
        self.assertEqual(res.status_code, 400, res.text)
