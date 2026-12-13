"""Day-wise paper session logging (no database, no network)."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from backend.market.calendar import IST
from backend.services import paper_sessions as ps


def _day() -> str:
    return datetime.now(IST).date().isoformat()


class PaperSessionLoggingTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = ps.SESSIONS_DIR
        ps.SESSIONS_DIR = Path(self._tmp.name)

    def tearDown(self):
        ps.SESSIONS_DIR = self._old
        self._tmp.cleanup()

    def test_decision_log_round_trip(self):
        signal = {
            "id": 42,
            "action": "BUY_CALL",
            "confidence": 71,
            "setup": {"name": "Resistance Breakout Continuation", "setup_id": "rbc"},
            "contract": {
                "contract_label": "NIFTY 15 Dec 2026 26200 CE",
                "strike": 26200,
                "option_type": "CE",
                "premium": 142.5,
                "quantity": 130,
                "lots": 2,
                "stop_loss": {"premium": 126.15},
                "target": {"premium": 169.68},
            },
            "confluence": {"score": 92.0, "tier": "A", "passed": 11, "total": 12, "failed": ["momentum_ignition"]},
            "ai": {"verdict": "CONFIRM", "confidence_adjustment": 0, "key_risk": "event"},
            "warnings": ["one"],
            "no_trade_reasons": [],
            "rationale": ["LEVEL: holding above R1.", "TREND: EMA bullish."],
            "invalidation": "5m close below R1",
            "entry_zone": {"low": 140.2, "high": 144.1, "suggested": 142.4},
            "market": {"spot": 26050.2, "vix": 14.8, "pcr": 1.22, "session": "Live"},
        }
        ps.log_decision(signal, origin="autonomous")

        rows = ps.read_logs(_day(), "decisions", tail=10)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["action"], "BUY_CALL")
        self.assertEqual(row["confidence"], 71)
        self.assertEqual(row["setup_id"], "rbc")
        self.assertEqual(row["signal_id"], 42)
        self.assertEqual(row["contract"], "NIFTY 15 Dec 2026 26200 CE")
        self.assertEqual(row["confluence"]["tier"], "A")
        self.assertEqual(row["confluence"]["failed"], ["momentum_ignition"])
        self.assertEqual(row["rationale"], ["LEVEL: holding above R1.", "TREND: EMA bullish."])
        self.assertEqual(row["invalidation"], "5m close below R1")
        self.assertEqual(row["origin"], "autonomous")
        self.assertEqual(row["market"]["spot"], 26050.2)
        self.assertEqual(row["market"]["pcr"], 1.22)

    def test_order_and_event_logs(self):
        ps.log_order("BUY", "NIFTY 26200 CE", 130, 142.6, 38.2, "SIGNAL_ENTRY", 7, None, "manual")
        ps.log_order("SELL", "NIFTY 26200 CE", 130, 169.2, 61.4, "TARGET", 7, 3200.5, "auto_exit")
        ps.log_event("session_start", "Wallet ₹100,000", day=_day())

        orders = ps.read_logs(_day(), "orders", tail=10)
        self.assertEqual(len(orders), 2)
        self.assertEqual(orders[0]["side"], "BUY")
        self.assertEqual(orders[1]["reason"], "TARGET")
        self.assertEqual(orders[1]["pnl"], 3200.5)

        events = ps.read_logs(_day(), "events", tail=10)
        self.assertEqual(events[0]["event"], "session_start")

    def test_feed_log_keeps_market_context(self):
        snap = {
            "spot": {"price": 25921.8, "change_pct": 0.4},
            "vix": {"level": 14.85},
            "option_chain": {"pcr": 1.226, "max_pain": 25900.0},
            "session": {"label": "Live", "market_open": True},
            "meta": {"source": "upstox", "feed_health": {"ok": True}, "stale": False, "simulated": False},
        }
        ps.log_feed(snap, {"action": "WAIT", "confidence": 55}, "heartbeat")
        rows = ps.read_logs(_day(), "feed", tail=5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["market"]["spot"], 25921.8)
        self.assertEqual(rows[0]["market"]["session"], "Live")
        self.assertEqual(rows[0]["market"]["source"], "upstox")
        self.assertEqual(rows[0]["action"], "WAIT")

    def test_unknown_log_kind_rejected(self):
        with self.assertRaises(ValueError):
            ps.read_logs(_day(), "secrets", tail=5)


if __name__ == "__main__":
    unittest.main()
