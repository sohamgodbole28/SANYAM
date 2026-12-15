"""Behavioural tail guards: daily trade cap, loss streak and manual stop.

These guards do not change entries until a cap is hit. They exist to prevent the
failure mode shown in the four-trader live challenge: giving back a good day by
overtrading, revenge trading or "winning the competition".
"""

from __future__ import annotations

import unittest

from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal
from backend.replay.practice import _daily_guard, _guard_label, run_practice
from backend.replay.session import ReplaySession


class DailyGuardTest(unittest.TestCase):
    def test_no_lock_when_clear(self):
        locked, reason = _daily_guard(
            [{"net_pnl": 500.0}], daily_realized=500.0, daily_max_loss=8000,
            max_trades=6, max_losses=3,
        )
        self.assertFalse(locked)
        self.assertIsNone(reason)

    def test_daily_loss_cap_wins(self):
        locked, reason = _daily_guard(
            [{"net_pnl": -9000.0}], daily_realized=-9000.0, daily_max_loss=8000,
            max_trades=6, max_losses=3,
        )
        self.assertTrue(locked)
        self.assertEqual(reason, "daily_loss")

    def test_max_trades_cap(self):
        trades = [{"net_pnl": 100.0}, {"net_pnl": 100.0}, {"net_pnl": 100.0}]
        locked, reason = _daily_guard(
            trades, daily_realized=300.0, daily_max_loss=8000,
            max_trades=3, max_losses=3,
        )
        self.assertTrue(locked)
        self.assertEqual(reason, "max_trades")

    def test_max_trades_counts_open_entries(self):
        # Three positions are open, but none has closed yet.
        locked, reason = _daily_guard(
            [], daily_realized=0.0, daily_max_loss=8000,
            max_trades=3, max_losses=3, entries_today=3,
        )
        self.assertTrue(locked)
        self.assertEqual(reason, "max_trades")

    def test_loss_streak_after_win_resets(self):
        trades = [{"net_pnl": -100.0}, {"net_pnl": 50.0}, {"net_pnl": -100.0}]
        locked, reason = _daily_guard(
            trades, daily_realized=-150.0, daily_max_loss=8000,
            max_trades=6, max_losses=2,
        )
        self.assertFalse(locked)
        self.assertIsNone(reason)

    def test_loss_streak_triggers(self):
        trades = [{"net_pnl": 400.0}, {"net_pnl": -100.0}, {"net_pnl": -100.0}]
        locked, reason = _daily_guard(
            trades, daily_realized=200.0, daily_max_loss=8000,
            max_trades=6, max_losses=2,
        )
        self.assertTrue(locked)
        self.assertEqual(reason, "loss_streak")

    def test_guard_labels_are_actionable(self):
        self.assertIn("trade limit", _guard_label("max_trades"))
        self.assertIn("loss cap", _guard_label("daily_loss"))
        self.assertIn("Consecutive-loss", _guard_label("loss_streak"))

    def test_defaults_are_tail_guards(self):
        self.assertEqual(DEFAULT_CONSTRAINTS["max_trades_per_day"], 15)
        self.assertEqual(DEFAULT_CONSTRAINTS["max_consecutive_losses"], 3)
        self.assertEqual(DEFAULT_CONSTRAINTS["max_open_positions"], 3)


class LockedSignalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = ReplaySession("2026-12-11", "simulator").snapshot(120)

    def test_locked_signal_is_no_trade_with_reason(self):
        reason = "Daily trade limit reached (6/6)."
        sig = generate_signal(
            self.snap, {"context_mode": False},
            daily_locked=True, daily_lock_reason=reason,
        )
        self.assertEqual(sig["action"], "NO_TRADE")
        self.assertIn(reason, sig["no_trade_reasons"])


class PracticeGuardSmokeTest(unittest.TestCase):
    def test_trade_cap_is_enforced_each_day(self):
        cons = {
            "budget": 100000, "max_loss_per_trade": 3000, "daily_max_loss": 8000,
            "target_pct": 20, "sl_pct": 12, "min_confidence": 62,
            "max_trades_per_day": 1, "max_consecutive_losses": 0,
        }
        result = run_practice(
            days=1, source="simulator", starting_cash=100000,
            constraints=cons, save=False,
        )
        self.assertEqual(result["sessions"], 1)
        for day in result["daily"]:
            self.assertLessEqual(int(day.get("trades") or 0), 1)


if __name__ == "__main__":
    unittest.main()
