"""V3 feed aggregation and option-overlay logic (no network)."""

from __future__ import annotations

import time
import unittest

from backend.market.feed_v3 import FeedV3


class FeedV3CandleTest(unittest.TestCase):
    def test_current_candle_updates_and_aggregates(self):
        feed = FeedV3()
        base = 1_797_220_500  # seconds
        feed._update_current(100.0, base * 1000 + 5_000)
        feed._update_current(101.5, base * 1000 + 15_000)
        feed._update_current(99.0, base * 1000 + 25_000)
        self.assertEqual(len(feed._candles_1m), 1)
        bar = feed._candles_1m[0]
        self.assertEqual(bar["o"], 100.0)
        self.assertEqual(bar["h"], 101.5)
        self.assertEqual(bar["l"], 99.0)
        self.assertEqual(bar["c"], 99.0)
        # Next minute creates a new bar.
        feed._update_current(102.0, (base + 60) * 1000 + 1_000)
        self.assertEqual(len(feed._candles_1m), 2)
        agg = feed._aggregate(300)
        self.assertEqual(len(agg), 1)
        self.assertEqual(agg[0]["o"], 100.0)
        self.assertEqual(agg[0]["c"], 102.0)

    def test_overlay_snapshot_refreshes_price_and_candles(self):
        feed = FeedV3()
        base = 1_797_220_500
        feed._update_current(100.0, base * 1000 + 5_000)
        feed._index = {"ltp": 100.0, "cp": 98.0, "ts": base, "day": {"open": 99.0, "high": 101.0, "low": 98.5, "close": 100.0}}
        feed._last_tick_mono = time.monotonic()
        raw = {
            "spot": 90.0, "spot_change": 0.0, "spot_change_pct": 0.0,
            "prev_close": 89.0, "day_open": 90.0, "day_high": 90.0, "day_low": 90.0,
            "candles_1m": [{"t": base, "time": "09:15", "o": 90, "h": 90, "l": 90, "c": 90, "v": 0}],
            "timestamps": {"spot": base - 100},
            "option_chain": None,
            "source": "upstox",
        }
        out = feed.overlay_snapshot(raw)
        self.assertEqual(out["spot"], 100.0)
        self.assertEqual(out["prev_close"], 98.0)
        self.assertEqual(out["day_high"], 101.0)
        self.assertEqual(out["timestamps"]["spot"], base)
        self.assertTrue(out["feed_v3"]["connected"] is False)  # unit instance, not connected

    def test_feed_payload(self):
        feed = FeedV3()
        base = 1_797_220_500
        feed._update_current(100.0, base * 1000 + 5_000)
        feed._index = {"ltp": 100.0, "cp": 98.0, "ts": base, "day": {"open": 99.0, "high": 101.0, "low": 98.5, "close": 100.0}}
        feed._last_tick_mono = time.monotonic()
        payload = feed.live_payload()
        self.assertEqual(payload["event"], "tick")
        self.assertEqual(payload["spot"]["price"], 100.0)
        self.assertEqual(payload["spot"]["prev_close"], 98.0)
        self.assertGreaterEqual(payload["spot"]["change"], 2.0)
        self.assertTrue(payload["candles"]["1m"])
        self.assertTrue(payload["feed_health"]["ok"])


class FeedV3OptionTest(unittest.TestCase):
    def test_option_keys_are_picked_around_spot(self):
        feed = FeedV3()
        feed.update_option_keys({
            "spot": 26000,
            "strikes": [
                {"strike": 25000, "ce": {"instrument_key": "FAR_CE"}, "pe": {"instrument_key": "FAR_PE"}},
                {"strike": 25950, "ce": {"instrument_key": "CE1"}, "pe": {"instrument_key": "PE1"}},
                {"strike": 26050, "ce": {"instrument_key": "CE2"}, "pe": {"instrument_key": "PE2"}},
            ],
        })
        self.assertIn("CE1", feed._option_keys)
        self.assertIn("PE2", feed._option_keys)
        self.assertIn("FAR_CE", feed._option_keys)  # only 3 rows; all are kept

    def test_chain_overlay_uses_feed_quote(self):
        feed = FeedV3()
        now = time.time()
        feed._option_ticks["CE1"] = {
            "ltp": 101.5, "cp": 95.0, "bid": 101.3, "ask": 101.7,
            "bid_qty": 500, "ask_qty": 600, "oi": 1200, "iv": 0.18,
            "delta": 0.5, "gamma": 0.001, "theta": -4.2, "volume": 900,
            "ts": now,
        }
        chain = {"spot": 26000, "strikes": [{
            "strike": 26000,
            "ce": {"instrument_key": "CE1", "prev_oi": 1000, "ltp": 90.0},
            "pe": {"instrument_key": "PE1", "prev_oi": 800, "ltp": 80.0},
        }]}
        feed.apply_chain(chain)
        leg = chain["strikes"][0]["ce"]
        self.assertEqual(leg["ltp"], 101.5)
        self.assertEqual(leg["bid"], 101.3)
        self.assertEqual(leg["ask"], 101.7)
        self.assertEqual(leg["oi"], 1200)
        self.assertEqual(leg["chg_oi"], 200)
        self.assertEqual(leg["iv"], 18.0)
        self.assertEqual(leg["feed"], "v3")
        # The untouched leg keeps the REST quote.
        self.assertEqual(chain["strikes"][0]["pe"]["ltp"], 80.0)


if __name__ == "__main__":
    unittest.main()
