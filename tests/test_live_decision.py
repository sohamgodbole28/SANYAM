"""Ephemeral latest decision for the live call panel."""

from __future__ import annotations

import unittest

from backend.services import live_decision


class LiveDecisionTest(unittest.TestCase):
    def test_wait_probe_is_published_with_context(self):
        live_decision.set_latest({
            "action": "NO_TRADE", "confidence": 61, "confidence_kind": "readiness",
            "context": {"checks": [{"name": "htf_trend", "ok": True, "detail": "ok"}]},
            "candidates": [{"huge": "payload"}],
            "snapshot_brief": {"huge": "payload"},
        }, origin="instant", persisted=False)
        latest = live_decision.get_latest(30)
        self.assertIsNotNone(latest)
        sig = latest["signal"]
        self.assertEqual(sig["confidence"], 61)
        self.assertEqual(sig["confidence_kind"], "readiness")
        self.assertNotIn("candidates", sig)
        self.assertNotIn("snapshot_brief", sig)
        self.assertEqual(len(sig["context"]["checks"]), 1)

    def test_unconfirmed_buy_probe_is_not_shown(self):
        live_decision.set_latest({"action": "NO_TRADE", "confidence": 50}, persisted=False)
        live_decision.set_latest({"action": "BUY_CE", "confidence": 70}, persisted=False)
        self.assertEqual(live_decision.get_latest(30)["signal"]["action"], "NO_TRADE")
        live_decision.set_latest({"action": "BUY_CE", "confidence": 70}, persisted=True)
        self.assertEqual(live_decision.get_latest(30)["signal"]["action"], "BUY_CE")


if __name__ == "__main__":
    unittest.main()
