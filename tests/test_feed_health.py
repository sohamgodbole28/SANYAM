"""Feed-health labels must explain which side is actually stale."""

from __future__ import annotations

import unittest

from backend.quant.microstructure import staleness_gate


class StalenessGateTest(unittest.TestCase):
    def test_fresh(self):
        h = staleness_gate(2.0, 3.0)
        self.assertTrue(h["ok"])
        self.assertIn("fresh", h["reason"].lower())

    def test_stale_spot_only(self):
        h = staleness_gate(300.0, 1.0)
        self.assertFalse(h["ok"])
        self.assertEqual(h["feed_label"], "DELAYED (spot)")
        self.assertIn("spot price", h["reason"].lower())
        self.assertNotIn("option chain", h["reason"].lower())

    def test_stale_chain_only(self):
        h = staleness_gate(2.0, 300.0)
        self.assertFalse(h["ok"])
        self.assertEqual(h["feed_label"], "DELAYED")
        self.assertIn("option chain", h["reason"].lower())

    def test_both_stale(self):
        h = staleness_gate(300.0, 300.0)
        self.assertFalse(h["ok"])
        self.assertIn("spot and option-chain", h["reason"].lower())


if __name__ == "__main__":
    unittest.main()
