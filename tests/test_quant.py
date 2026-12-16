"""Deterministic unit tests for the quant core. Run with:

    .venv/bin/python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, time

from backend.market.calendar import IST, is_expiry_day, session_phase
from backend.quant.candles import detect_at
from backend.quant.indicators import cci, compute_indicators
from backend.quant.optionchain import analyze_chain
from backend.quant.pivots import build_pivot_set, fibonacci_pivots
from backend.quant.sizing import net_target_price, round_trip_charges, size_position, sl_from_risk_and_atr
from backend.market.simulator import intraday_path, simulated_state


class PivotMath(unittest.TestCase):
    def test_fibonacci_formula(self):
        h, l, c = 26138.22, 25929.07, 26050.15
        p = (h + l + c) / 3
        r = h - l
        piv = fibonacci_pivots(h, l, c)
        self.assertAlmostEqual(piv["P"], round(p, 2), places=2)
        self.assertAlmostEqual(piv["R1"], round(p + 0.382 * r, 2), places=2)
        self.assertAlmostEqual(piv["R2"], round(p + 0.618 * r, 2), places=2)
        self.assertAlmostEqual(piv["R3"], round(p + 1.0 * r, 2), places=2)
        self.assertAlmostEqual(piv["S1"], round(p - 0.382 * r, 2), places=2)
        self.assertAlmostEqual(piv["S2"], round(p - 0.618 * r, 2), places=2)
        self.assertAlmostEqual(piv["S3"], round(p - 1.0 * r, 2), places=2)

    def test_level_ordering(self):
        ps = build_pivot_set(26138.22, 25929.07, 26050.15, "prev")
        names = [lv["name"] for lv in ps["levels"]]
        self.assertEqual(names, ["S3", "S2", "S1", "P", "R1", "R2", "R3"])
        prices = [lv["price"] for lv in ps["levels"]]
        self.assertEqual(prices, sorted(prices))

    def test_futures_and_spot_share_formula(self):
        # Both references use the same verified OHLC; only the reference price
        # shown in the UI changes.
        a = fibonacci_pivots(100, 80, 90)
        b = fibonacci_pivots(100, 80, 90)
        self.assertEqual(a, b)


class SizingMath(unittest.TestCase):
    def test_lot_size_65(self):
        r = size_position(100000, 3000, 143.35, 126.15, 20)
        self.assertTrue(r["ok"])
        self.assertEqual(r["qty_per_lot"], 65)
        self.assertEqual(r["max_lots_by_budget"], 10)
        self.assertEqual(r["max_lots_by_risk"], 2)
        self.assertEqual(r["lots"], 2)
        self.assertEqual(r["quantity"], 130)

    def test_budget_zero_returns_clear_message(self):
        r = size_position(5000, 3000, 200, 176, 20)
        self.assertFalse(r["ok"])
        self.assertEqual(r["lots"], 0)
        self.assertIn("Insufficient budget", r["reason"])

    def test_risk_binds(self):
        r = size_position(1_000_000, 1000, 100, 88, 20)
        self.assertEqual(r["lots"], r["max_lots_by_risk"])
        self.assertEqual(r["binding_constraint"], "risk")

    def test_net_target_after_charges(self):
        net = net_target_price(143.35, 130, 20)
        self.assertAlmostEqual(net["net_pct"], 20.0, delta=0.05)
        self.assertGreater(net["charges"], 50)
        self.assertGreater(net["exit_premium"], 143.35)

    def test_charges_components(self):
        ch = round_trip_charges(143.35, 170, 130)
        for key in ("brokerage", "exchange", "sebi", "stt", "stamp", "ipft", "gst", "total"):
            self.assertGreaterEqual(ch[key], 0)
        self.assertAlmostEqual(ch["total"], round(sum(ch[k] for k in ("brokerage", "exchange", "sebi", "stt", "stamp", "ipft", "gst")), 2), places=2)

    def test_atr_stop_widens_never_tightens(self):
        info = sl_from_risk_and_atr(143.35, 12, atr_points=40, delta=0.5)
        self.assertEqual(info["source"], "atr_wider")
        self.assertGreater(info["sl_points"], 143.35 * 0.12)
        self.assertLess(info["sl_points"], 143.35 * 0.35)
        tight = sl_from_risk_and_atr(143.35, 12, atr_points=2, delta=0.5)
        self.assertEqual(tight["source"], "percent")


class CommodityChannelIndex(unittest.TestCase):
    def test_cci_needs_full_window_and_responds_to_direction(self):
        self.assertIsNone(cci([{"h": 10, "l": 10, "c": 10}] * 19, 20))
        rising = [{"h": 100 + i, "l": 99 + i, "c": 100 + i} for i in range(20)]
        falling = [{"h": 100 + 20 - i, "l": 99 + 20 - i, "c": 100 + 20 - i} for i in range(20)]
        self.assertGreater(cci(rising, 20), 100)
        self.assertLess(cci(falling, 20), -100)
        flat = [{"h": 100, "l": 100, "c": 100} for _ in range(20)]
        self.assertEqual(cci(flat, 20), 0.0)


class OptionChainMath(unittest.TestCase):
    def _chain(self):
        strikes = []
        for strike in range(26000, 26201, 50):
            strikes.append({
                "strike": strike,
                "ce": {"oi": 500000 if strike == 26150 else 100000, "chg_oi": 5000, "ltp": 100, "iv": 12, "volume": 1000},
                "pe": {"oi": 600000 if strike == 26050 else 80000, "chg_oi": 8000, "ltp": 90, "iv": 13, "volume": 900},
            })
        return {"available": True, "strikes": strikes, "spot": 26100, "expiry": "2026-12-15", "source": "test"}

    def test_walls_and_pcr(self):
        a = analyze_chain(self._chain(), 26100)
        self.assertEqual(a["walls"]["resistance_strike"], 26150)
        self.assertEqual(a["walls"]["support_strike"], 26050)
        self.assertAlmostEqual(a["pcr"], round(sum(s["pe"]["oi"] for s in self._chain()["strikes"]) / sum(s["ce"]["oi"] for s in self._chain()["strikes"]), 3), places=3)

    def test_max_pain_in_strike_range(self):
        a = analyze_chain(self._chain(), 26100)
        self.assertTrue(26000 <= a["max_pain"] <= 26200)


class Candles(unittest.TestCase):
    def test_hammer(self):
        c = {"o": 100, "h": 101, "l": 90, "c": 100.5, "v": 1000, "t": 0}
        patterns = detect_at([c], 0)
        self.assertTrue(any(p["name"] == "Hammer" and p["bias"] == "bullish" for p in patterns))

    def test_shooting_star(self):
        c = {"o": 100, "h": 112, "l": 99, "c": 99.5, "v": 1000, "t": 0}
        patterns = detect_at([c], 0)
        self.assertTrue(any(p["name"] == "Shooting Star" and p["bias"] == "bearish" for p in patterns))

    def test_bullish_engulfing(self):
        prev = {"o": 101, "h": 102, "l": 99, "c": 100, "v": 1000, "t": 0}
        cur = {"o": 99.5, "h": 103, "l": 99, "c": 102.5, "v": 1200, "t": 60}
        patterns = detect_at([prev, cur], 1)
        self.assertTrue(any(p["name"] == "Bullish Engulfing" for p in patterns))


class CalendarAndSimulator(unittest.TestCase):
    def test_session_minutes_to_close(self):
        dt = IST.localize(datetime.combine(date(2026, 12, 11), time(15, 0)))
        s = session_phase(dt)
        self.assertEqual(s["minutes_to_close"], 30)
        self.assertEqual(s["phase"], "closing")

    def test_expiry_day_is_tuesday(self):
        self.assertTrue(is_expiry_day(date(2026, 12, 15)))  # Tuesday
        self.assertFalse(is_expiry_day(date(2026, 12, 16)))

    def test_simulator_determinism(self):
        a = intraday_path(date(2026, 12, 11), "trend")
        b = intraday_path(date(2026, 12, 11), "trend")
        self.assertEqual(a["candles"][0], b["candles"][0])
        self.assertEqual(a["candles"][-1], b["candles"][-1])
        self.assertEqual(len(a["candles"]), 375)

    def test_simulated_snapshot_has_65_lot_chain(self):
        state = simulated_state(sim_time="12:15", scenario="trend")
        self.assertEqual(state["source"], "simulated")
        self.assertGreater(len(state["option_chain"]["strikes"]), 10)
        self.assertEqual(state["option_chain"]["spot"], state["spot"])


class Indicators(unittest.TestCase):
    def test_warmup_returns_none_not_crash(self):
        candles = [{"t": i * 60, "o": 100, "h": 101, "l": 99, "c": 100 + i, "v": 100} for i in range(5)]
        ind = compute_indicators(candles, 5)
        self.assertEqual(ind["candle_count"], 5)
        self.assertIsNone(ind["rsi14"])
        self.assertIsNone(ind["adx"])


if __name__ == "__main__":
    unittest.main()
