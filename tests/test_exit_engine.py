"""Profit-protection and microstructure exit tests.

These lock the *causal* behaviour: the ratchet can only use the prior peak and
the momentum exit can only use completed candles supplied by the caller.
"""

from __future__ import annotations

import unittest

from backend.paper.broker import PaperBroker

ENTRY_TS = "2026-12-11T10:00:00+05:30"
NEXT_TS = "2026-12-11T10:05:00+05:30"
LATER_TS = "2026-12-11T10:06:00+05:30"
QUOTE = {"bid": 99.95, "ask": 100.05, "ltp": 100.0, "mid": 100.0, "spread_pct": 0.1}


def q(price: float) -> dict[str, float]:
    return {"bid": price - 0.05, "ask": price + 0.05, "ltp": price, "mid": price, "spread_pct": 0.1}


class ExitEngineTest(unittest.TestCase):
    def setUp(self):
        self.brokers: list[PaperBroker] = []

    def tearDown(self):
        for b in self.brokers:
            try:
                b.conn.close()
            except Exception:
                pass

    def _position(self, option_type: str = "CE") -> tuple[PaperBroker, int]:
        b = PaperBroker(":memory:", book=f"exit-{option_type}", starting_cash=100000)
        self.brokers.append(b)
        res = b.place_order(
            side="BUY", qty=65, quote=QUOTE, now=ENTRY_TS,
            strike=26000, option_type=option_type, sl=70.0, tp=300.0,
        )
        self.assertTrue(res["ok"])
        return b, int(res["position_id"])

    def test_profit_lock_uses_prior_peak_and_keeps_gain(self):
        b, pid = self._position()
        # First mark arms the ratchet (peak 120) but must not exit on its own.
        b.mark_to_market(
            {pid: q(120.0)}, now=NEXT_TS,
            profit_lock_trigger_pct=10, profit_lock_giveback_pct=30,
        )
        self.assertEqual(b.get_position(pid)["status"], "OPEN")

        # Peak gain = 120 - 100.10 = 19.90. Floor = 120 - 5.97 = 114.03.
        b.mark_to_market(
            {pid: q(113.50)}, now=LATER_TS,
            profit_lock_trigger_pct=10, profit_lock_giveback_pct=30,
        )
        pos = b.get_position(pid)
        self.assertEqual(pos["status"], "CLOSED")
        self.assertEqual(pos["exit_reason"], "PROFIT_LOCK")
        self.assertGreater(float(pos["realized_pnl"]), 0)

    def test_profit_lock_does_not_fire_before_arm(self):
        b, pid = self._position()
        b.mark_to_market({pid: q(108.0)}, now=NEXT_TS,
                         profit_lock_trigger_pct=10, profit_lock_giveback_pct=30)
        b.mark_to_market({pid: q(104.0)}, now=LATER_TS,
                         profit_lock_trigger_pct=10, profit_lock_giveback_pct=30)
        self.assertEqual(b.get_position(pid)["status"], "OPEN")

    def test_momentum_exit_on_strong_opposing_flip(self):
        b, pid = self._position("CE")
        b.mark_to_market({pid: q(108.0)}, now=NEXT_TS,
                         momentum_exit=True, momentum_min_profit_pct=5)
        # Bearish flip against a CALL with a +5% buffer.
        b.mark_to_market(
            {pid: q(107.0)}, now=LATER_TS,
            momentum_exit=True, momentum_min_profit_pct=5,
            momentum_score_min=0.10, micro_direction="bearish", micro_score=-0.22,
        )
        pos = b.get_position(pid)
        self.assertEqual(pos["status"], "CLOSED")
        self.assertEqual(pos["exit_reason"], "MOMENTUM_EXIT")

    def test_momentum_exit_ignores_weak_score(self):
        b, pid = self._position("CE")
        b.mark_to_market({pid: q(108.0)}, now=NEXT_TS,
                         momentum_exit=True, momentum_min_profit_pct=5)
        b.mark_to_market(
            {pid: q(107.0)}, now=LATER_TS,
            momentum_exit=True, momentum_min_profit_pct=5,
            momentum_score_min=0.10, micro_direction="bearish", micro_score=-0.04,
        )
        self.assertEqual(b.get_position(pid)["status"], "OPEN")

    def test_momentum_exit_requires_profit_buffer(self):
        b, pid = self._position("CE")
        b.mark_to_market(
            {pid: q(100.0)}, now=NEXT_TS,
            momentum_exit=True, momentum_min_profit_pct=5,
            momentum_score_min=0.10, micro_direction="bearish", micro_score=-0.30,
        )
        self.assertEqual(b.get_position(pid)["status"], "OPEN")


    def test_multiple_positions_are_monitored_independently(self):
        b = PaperBroker(":memory:", book="multi", starting_cash=100000, slippage_ticks=1)
        self.brokers.append(b)
        ce = b.place_order(
            side="BUY", qty=65, quote=QUOTE, now=ENTRY_TS,
            strike=26000, option_type="CE", sl=90.0, tp=140.0,
        )
        pe = b.place_order(
            side="BUY", qty=65, quote=QUOTE, now=ENTRY_TS,
            strike=26000, option_type="PE", sl=90.0, tp=140.0,
        )
        self.assertTrue(ce["ok"] and pe["ok"])
        ce_id, pe_id = int(ce["position_id"]), int(pe["position_id"])

        # CE stops out; PE is still healthy and must stay open.
        b.mark_to_market(
            {ce_id: q(85.0), pe_id: q(105.0)},
            now=NEXT_TS,
            square_off_minutes=0,
        )
        self.assertEqual(b.get_position(ce_id)["status"], "CLOSED")
        self.assertEqual(b.get_position(ce_id)["exit_reason"], "SL")
        self.assertEqual(b.get_position(pe_id)["status"], "OPEN")
        self.assertEqual(b.positions(open_only=True)[0]["id"], pe_id)

    def test_put_exits_on_bullish_flip(self):
        b, pid = self._position("PE")
        b.mark_to_market({pid: q(108.0)}, now=NEXT_TS,
                         momentum_exit=True, momentum_min_profit_pct=5)
        b.mark_to_market(
            {pid: q(107.0)}, now=LATER_TS,
            momentum_exit=True, momentum_min_profit_pct=5,
            momentum_score_min=0.10, micro_direction="bullish", micro_score=0.24,
        )
        self.assertEqual(b.get_position(pid)["exit_reason"], "MOMENTUM_EXIT")


if __name__ == "__main__":
    unittest.main()
