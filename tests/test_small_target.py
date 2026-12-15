"""Small-target mode: charge-aware net target/max-loss math and engine wiring."""

import unittest

from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal
from backend.quant.sizing import size_small_target_position


class SmallTargetSizingTest(unittest.TestCase):
    def test_target_hits_net_range_and_loss_cap_holds(self):
        res = size_small_target_position(
            entry_premium=100.0, desired_net_profit=350.0, max_net_loss=100.0,
            budget=20000.0, max_lots=1, qty_per_lot=65,
            max_spread_ratio=0.6, spread_points=0.2,
        )
        self.assertTrue(res.get("ok"), res)
        self.assertEqual(res["lots"], 1)
        self.assertEqual(res["quantity"], 65)
        self.assertGreater(res["target"]["exit_premium"], 100.0)
        self.assertLess(res["sl_premium"], 100.0)
        self.assertGreaterEqual(res["target"]["net_profit"], 350.0)
        self.assertLessEqual(res["target"]["net_profit"], 400.0)
        self.assertGreater(res["sl_loss_net"], 0.0)
        self.assertLessEqual(res["sl_loss_net"], 100.0)
        self.assertEqual(res["small_target"]["enabled"], True)
        self.assertEqual(res["small_target"]["requested_net_profit"], 350.0)
        self.assertEqual(res["small_target"]["requested_max_loss"], 100.0)
        self.assertGreater(res["sl_points"], 0.0)

    def test_wide_spread_rejected_for_small_stop(self):
        res = size_small_target_position(
            entry_premium=100.0, desired_net_profit=350.0, max_net_loss=100.0,
            budget=20000.0, max_lots=1, qty_per_lot=65,
            max_spread_ratio=0.6, spread_points=0.8,
        )
        self.assertFalse(res.get("ok"))
        self.assertIn("spread", res.get("reason", "").lower())

    def test_high_premium_where_charges_exceed_loss_budget_is_rejected(self):
        res = size_small_target_position(
            entry_premium=600.0, desired_net_profit=350.0, max_net_loss=100.0,
            budget=100000.0, max_lots=1, qty_per_lot=65,
            max_spread_ratio=0.6, spread_points=0.5,
        )
        self.assertFalse(res.get("ok"))
        self.assertIn("charges", res.get("reason", "").lower())

    def test_small_target_signal_contract_fields(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-12-15" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-12-15 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "12:50"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:20"]],
            "scalp_pullback_enabled": True, "scalp_breakout_enabled": False,
            "scalp_pullback_windows": [["10:00", "11:30"], ["13:45", "15:20"]],
            "scalp_min_adx": 14, "scalp_rsi_bull": 55, "scalp_rsi_bear": 45,
            "scalp_ema_sep_min": 1, "scalp_min_atr": 10, "scalp_htf_filter": False,
            "min_confidence": 50, "advisory_min_confidence": 25,
            "small_target_enabled": True,
            "small_target_net_profit": 350.0,
            "small_target_max_loss": 100.0,
            "small_target_max_spread_ratio": 0.6,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertTrue(sig.get("small_target_enabled"))
        c = sig.get("contract") or {}
        st = c.get("small_target") or {}
        self.assertTrue(st.get("enabled"))
        self.assertGreaterEqual(c["target"]["net_profit"], 300.0)
        self.assertLessEqual(c["target"]["net_profit"], 400.0)
        self.assertLessEqual(c["max_loss"], 100.0)
        self.assertGreater(c["max_loss"], 0.0)
        self.assertIn("Small-target", c["target"]["note"])
        self.assertIn("SMALL-TARGET", " ".join(sig.get("rationale") or []))


if __name__ == "__main__":
    unittest.main()
