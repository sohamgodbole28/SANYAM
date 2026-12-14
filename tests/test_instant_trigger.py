"""Instant-trigger setting and signal dedupe key."""

from __future__ import annotations

import unittest

from backend.services.autonomous import _signal_key
from backend.store import DEFAULT_SETTINGS


class InstantTriggerTest(unittest.TestCase):
    def test_default_is_instant(self):
        risk = DEFAULT_SETTINGS["risk"]
        self.assertEqual(risk["decision_trigger"], "instant")
        self.assertEqual(risk["decision_scan_seconds"], 5)

    def test_signal_key_identifies_the_same_contract_and_setup(self):
        sig = {
            "action": "BUY_CE",
            "setup": {"setup_id": "bullish_retest"},
            "contract": {"strike": 26000, "option_type": "CE"},
        }
        self.assertEqual(_signal_key(sig), _signal_key(dict(sig)))
        other = {**sig, "contract": {"strike": 26100, "option_type": "CE"}}
        self.assertNotEqual(_signal_key(sig), _signal_key(other))


if __name__ == "__main__":
    unittest.main()
