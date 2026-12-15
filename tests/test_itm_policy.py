import unittest
from unittest.mock import patch

from backend.ai import persona as persona_mod
from backend.quant.scalping import choose_scalp_contract


def _chain_snap():
    rows = []
    for strike, ce, pe in [
        (25750, 210.0, 0.6), (25800, 163.65, 1.1), (25850, 116.4, 2.0),
        (25900, 69.5, 6.35), (25950, 33.2, 18.75), (26000, 13.1, 49.3),
        (26050, 4.8, 90.85), (26100, 1.95, 139.3), (26150, 0.8, 190.0),
    ]:
        rows.append({
            "strike": strike,
            "ce": {"ltp": ce, "bid": max(0.05, ce - 0.1), "ask": ce + 0.1, "spread_pct": 0.25, "iv": 26.0, "oi": 1000000},
            "pe": {"ltp": pe, "bid": max(0.05, pe - 0.1), "ask": pe + 0.1, "spread_pct": 0.25, "iv": 26.0, "oi": 1000000},
        })
    return {
        "spot": {"price": 25956.3},
        "session": {"is_expiry_day": True, "theta_warning": True, "ist_time": "13:56:00", "market_open": True},
        "meta": {"trading_date": "2026-12-15"},
        "option_chain": {"available": True, "expiry": "2026-12-15", "atm": 25950.0, "strikes": rows},
    }


class ITMPolicyTest(unittest.TestCase):
    def _setup(self, score=62):
        return {
            "option_type": "CE", "score": score,
            "extra": {"target_points": 15.0, "sl_points": 10.0, "spot_sl": 25890.0},
        }

    def test_engine_confidence_60_requires_itm_and_allows_itm_delta(self):
        cons = {
            "budget": 20000.0, "max_loss_per_trade": 3000.0, "scalp_max_lots": 1,
            "scalp_target_points": 15.0, "scalp_sl_points": 10.0,
            "scalp_min_delta": 0.50, "scalp_max_delta": 0.55,
            "scalp_itm_min_confidence": 60.0, "scalp_itm_max_delta": 0.85,
            "min_premium": 55.0, "max_spread_pct": 1.5,
            "scalp_expiry_itm_after": "13:00",
        }
        c = choose_scalp_contract(_chain_snap(), self._setup(62), cons)
        self.assertIsInstance(c, dict)
        self.assertNotIn("error", c)
        self.assertEqual(c["moneyness"], "ITM")
        self.assertEqual(c["strike"], 25900.0)
        self.assertGreater(c["delta"], 0.55)  # allowed via ITM delta ceiling
        self.assertLessEqual(c["delta"], 0.86)

    def test_engine_high_confidence_pe_uses_deeper_itm_when_one_strike_premium_too_low(self):
        cons = {
            "budget": 20000.0, "max_loss_per_trade": 3000.0, "scalp_max_lots": 1,
            "scalp_target_points": 15.0, "scalp_sl_points": 10.0,
            "scalp_min_delta": 0.50, "scalp_max_delta": 0.65,
            "scalp_itm_min_confidence": 60.0, "scalp_itm_max_delta": 0.85,
            "min_premium": 55.0, "max_spread_pct": 1.5,
            "scalp_expiry_itm_after": "13:00",
        }
        setup = {"option_type": "PE", "score": 62, "extra": {"target_points": 15.0, "sl_points": 10.0, "spot_sl": 26000.0}}
        c = choose_scalp_contract(_chain_snap(), setup, cons)
        self.assertIsInstance(c, dict)
        self.assertNotIn("error", c)
        self.assertEqual(c["moneyness"], "ITM")
        self.assertEqual(c["strike"], 26050.0)  # 26000 PE at 49.3 fails min-premium; deeper ITM used
        self.assertGreaterEqual(c["premium"], 55.0)

    def test_engine_below_60_can_still_use_atm(self):
        cons = {
            "budget": 20000.0, "max_loss_per_trade": 3000.0, "scalp_max_lots": 1,
            "scalp_target_points": 15.0, "scalp_sl_points": 10.0,
            "scalp_min_delta": 0.50, "scalp_max_delta": 0.65,
            "scalp_itm_min_confidence": 60.0, "scalp_itm_max_delta": 0.85,
            "min_premium": 25.0, "max_spread_pct": 1.5,
            "scalp_expiry_itm_after": "13:00",
        }
        snap = _chain_snap()
        snap["session"]["is_expiry_day"] = False
        snap["session"]["theta_warning"] = False
        snap["session"]["ist_time"] = "11:30:00"
        for row in snap["option_chain"]["strikes"]:
            if row["strike"] == 25950:
                row["ce"] = {"ltp": 60.0, "bid": 59.9, "ask": 60.1, "spread_pct": 0.25, "iv": 26.0, "oi": 1000000}
        c = choose_scalp_contract(snap, self._setup(55), cons)
        self.assertIsInstance(c, dict)
        self.assertNotIn("error", c)
        self.assertIn(c["moneyness"], {"ATM", "ITM"})
        atm = next(e for e in c.get("evaluated_strikes") or [] if e["strike"] == 25950.0)
        self.assertIsNone(atm.get("reject"))  # ATM is still allowed below 60

    def test_persona_60_plus_switches_atm_to_one_strike_itm(self):
        payload = {
            "spot": {"ltp": 25956.3},
            "option_chain": {
                "atm": 25950.0,
                "near_strikes": [
                    {"strike": 25900.0, "ce": {"ltp": 69.5}, "pe": {"ltp": 6.35}},
                    {"strike": 25950.0, "ce": {"ltp": 33.2}, "pe": {"ltp": 18.75}},
                    {"strike": 26000.0, "ce": {"ltp": 13.1}, "pe": {"ltp": 49.3}},
                ],
            },
        }
        raw = {
            "call": "BUY_CE", "option_type": "CE", "strike": 25950.0, "bias": "bullish",
            "conviction": 66, "setup": "trend pullback", "entry": 33.2, "stop": 25.0,
            "target": 45.0, "advice": "Buy 25950 CE.", "risks": [], "invalidation": "below 25900",
            "watch_levels": {"support": 25900, "resistance": 26000},
        }
        call = persona_mod._normalise_result(raw, payload)
        self.assertEqual(call["moneyness"], "ATM")
        out = persona_mod._apply_itm_policy(call, payload)
        self.assertEqual(out["call"], "BUY_CE")
        self.assertEqual(out["moneyness"], "ITM")
        self.assertEqual(out["strike"], 25900.0)
        self.assertEqual(out["entry"], 69.5)
        self.assertLess(out["stop"], out["entry"])
        self.assertGreater(out["target"], out["entry"])
        self.assertIn("ITM", out["setup"].upper())
        self.assertIn("25900", out["advice"])

    def test_persona_below_60_can_remain_atm(self):
        payload = {
            "spot": {"ltp": 25956.3},
            "option_chain": {"atm": 25950.0, "near_strikes": [{"strike": 25950.0, "ce": {"ltp": 33.2}}]},
        }
        raw = {
            "call": "BUY_CE", "option_type": "CE", "strike": 25950.0, "bias": "bullish",
            "conviction": 55, "setup": "pullback", "entry": 33.2, "stop": 25.0,
            "target": 45.0, "advice": "Buy.", "risks": [], "invalidation": "below 25900",
        }
        call = persona_mod._normalise_result(raw, payload)
        self.assertEqual(call["moneyness"], "ATM")
        out = persona_mod._apply_itm_policy(call, payload)
        self.assertEqual(out["call"], "BUY_CE")
        self.assertEqual(out["moneyness"], "ATM")
        self.assertEqual(out["strike"], 25950.0)


if __name__ == "__main__":
    unittest.main()
