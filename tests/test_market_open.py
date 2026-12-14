"""Pre-open must not emit live entries, even when the quote is fresh."""

from __future__ import annotations

import unittest

from backend.quant.engine import generate_signal
from backend.quant.microstructure import time_of_day_gate


class PreOpenGateTest(unittest.TestCase):
    def test_engine_returns_no_trade_before_0915(self):
        snap = {
            "session": {
                "phase": "pre_open", "label": "Pre-Open", "is_trading_day": True,
                "market_open": False, "ist_time": "09:10:00",
            },
            "meta": {"simulated": False},
            "event_risk": {},
        }
        sig = generate_signal(snap, {})
        self.assertEqual(sig["action"], "NO_TRADE")
        self.assertIn("pre-open", " ".join(sig["no_trade_reasons"]).lower())

    def test_time_gate_marks_pre_open(self):
        gate = time_of_day_gate({"phase": "pre_open", "ist_time": "09:10:00"})
        self.assertFalse(gate["ok"])
        self.assertEqual(gate["label"], "Pre-Open")


if __name__ == "__main__":
    unittest.main()
