"""Option-chain expiry resolution (Upstox sentinel-empty fallback)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from backend.market import upstox


def _leg(px: float) -> dict:
    return {
        "instrument_key": "NSE_FO|1",
        "market_data": {
            "oi": 1000, "prev_oi": 900, "ltp": px, "close_price": px - 1,
            "bid_price": px - 0.1, "ask_price": px + 0.1, "volume": 100,
            "bid_qty": 50, "ask_qty": 50,
        },
        "option_greeks": {"iv": 14.0, "delta": 0.5, "gamma": 0.001, "theta": -2.0},
    }


def _rows(expiry: str, spot: float = 25500.0) -> list[dict]:
    out = []
    for i in range(6):
        strike = 25400 + i * 50
        px = 120.0 + i
        out.append({
            "strike_price": strike,
            "underlying_spot_price": spot,
            "expiry": expiry,
            "call_options": _leg(px),
            "put_options": _leg(px + 5),
        })
    return out


class UpstoxOptionChainTest(unittest.TestCase):
    def setUp(self):
        upstox._EXPIRY_CACHE.update({"ts": 0.0, "date": "", "expiries": []})

    def tearDown(self):
        upstox._EXPIRY_CACHE.update({"ts": 0.0, "date": "", "expiries": []})

    def test_current_week_resolves_to_actual_contract_expiry(self):
        target = "2099-12-29"
        calls = []

        def fake_get(path, params=None):
            params = params or {}
            calls.append((path, params))
            if path == "/v2/option/contract":
                return {"data": [
                    {"expiry": target, "instrument_type": "CE", "strike_price": 25500},
                    {"expiry": target, "instrument_type": "PE", "strike_price": 25500},
                    {"expiry": "2099-12-22", "instrument_type": "CE", "strike_price": 25500},
                ]}
            if path == "/v2/option/chain":
                if params.get("expiry_date") == target:
                    return {"data": _rows(target)}
                return {"data": []}
            raise AssertionError(path)

        with patch.object(upstox, "_get", side_effect=fake_get):
            chain = upstox.fetch_option_chain("current_week")

        self.assertEqual(chain["expiry"], target)
        self.assertEqual(chain["source"], "upstox")
        self.assertEqual(len(chain["strikes"]), 6)
        self.assertAlmostEqual(chain["spot"], 25500.0)
        self.assertTrue(any(p == "/v2/option/chain" and q.get("expiry_date") == target for p, q in calls))

    def test_contract_endpoint_failure_falls_back_to_legacy_aliases(self):
        calls = []

        def fake_get(path, params=None):
            params = params or {}
            calls.append((path, params))
            if path == "/v2/option/contract":
                raise upstox.UpstoxError("contract endpoint unavailable")
            if path == "/v2/option/chain" and params.get("expiry_date") == "next_week":
                return {"data": _rows("2099-12-29")}
            if path == "/v2/option/chain":
                return {"data": []}
            raise AssertionError(path)

        with patch.object(upstox, "_get", side_effect=fake_get):
            chain = upstox.fetch_option_chain("current_week")

        self.assertEqual(chain["expiry"], "2099-12-29")
        queries = [q.get("expiry_date") for p, q in calls if p == "/v2/option/chain"]
        self.assertIn("next_week", queries)

    def test_empty_everywhere_raises_clear_error(self):
        def fake_get(path, params=None):
            if path == "/v2/option/contract":
                return {"data": [
                    {"expiry": "2099-12-29", "instrument_type": "CE", "strike_price": 25500},
                ]}
            return {"data": []}

        with patch.object(upstox, "_get", side_effect=fake_get):
            with self.assertRaises(upstox.UpstoxError) as ctx:
                upstox.fetch_option_chain("current_week")
        self.assertIn("empty option chain", str(ctx.exception))
        self.assertIn("2099-12-29", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
