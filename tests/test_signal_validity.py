import unittest
from datetime import datetime
from unittest.mock import patch

from backend.market.calendar import IST
from backend.services import signal_validity as sv


class SignalValidityTest(unittest.TestCase):
    def _snap(self, *, ltp=57.0, ask=None, spot=25966.0, expiry="2026-12-15"):
        ask = ltp + 0.5 if ask is None else ask
        return {
            "session": {"market_open": True},
            "meta": {"feed_health": {"ok": True, "reason": ""}, "stale": False, "simulated": False},
            "spot": {"price": spot},
            "option_chain": {
                "available": True, "expiry": expiry,
                "strikes": [{
                    "strike": 25950,
                    "ce": {"ltp": ltp, "bid": max(0.05, ltp - 0.5), "ask": ask},
                    "pe": {"ltp": 40.0, "bid": 39.5, "ask": 40.5},
                }],
            },
        }

    def _signal(self, **overrides):
        sig = {
            "action": "BUY_CE",
            "created_at": "2026-12-15T12:34:00.743650",
            "entry_zone": {"low": 56.24, "high": 57.79, "suggested": 57.1},
            "entry_window": {"start": "12:30", "end": "12:45"},
            "contract": {
                "strike": 25950.0, "option_type": "CE", "expiry": "2026-12-15",
                "premium": 57.1,
                "stop_loss": {"premium": 49.1, "points": 8.0},
                "target": {"premium": 67.1, "points": 10.0},
            },
            "setup": {"extra": {"spot_sl": 25888.11}},
        }
        sig.update(overrides)
        return sig

    def _now(self, hm=(12, 40)):
        return datetime(2026, 12, 15, hm[0], hm[1], tzinfo=IST)

    def test_tradeable_and_price_ran_away(self):
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        with patch.object(sv, "get_settings", return_value=risk):
            ok = sv.assess_signal_validity(self._signal(), self._snap(ltp=57.6, ask=58.0), now=self._now())
            self.assertEqual(ok["status"], "tradeable")
            self.assertTrue(ok["allow_trade"])
            self.assertEqual(ok["label"], "Valid now")

            # Ask above entry-zone high * 1.01 -> chase gate
            ran = sv.assess_signal_validity(self._signal(), self._snap(ltp=60.0, ask=61.0), now=self._now())
            self.assertEqual(ran["status"], "ran_away")
            self.assertFalse(ran["allow_trade"])
            self.assertIn("entry zone", ran["reason"].lower())

    def test_invalid_stop_target_and_spot_stop(self):
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        with patch.object(sv, "get_settings", return_value=risk):
            stopped = sv.assess_signal_validity(self._signal(), self._snap(ltp=48.0, ask=48.5), now=self._now())
            self.assertEqual(stopped["status"], "invalid")
            self.assertIn("stop", stopped["reason"].lower())

            hit = sv.assess_signal_validity(self._signal(), self._snap(ltp=68.0, ask=68.5), now=self._now())
            self.assertEqual(hit["status"], "target_hit")
            self.assertFalse(hit["allow_trade"])

            spot = sv.assess_signal_validity(self._signal(), self._snap(ltp=56.0, spot=25880.0), now=self._now())
            self.assertEqual(spot["status"], "invalid")
            self.assertIn("spot stop", spot["reason"].lower())

    def test_window_closed_expired_and_wait(self):
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        with patch.object(sv, "get_settings", return_value=risk):
            closed = sv.assess_signal_validity(self._signal(), self._snap(ltp=57.0), now=self._now((12, 50)))
            self.assertEqual(closed["status"], "window_closed")
            self.assertTrue(closed["allow_trade"])

            old = sv.assess_signal_validity(self._signal(), self._snap(ltp=57.0), now=self._now((13, 0)))
            # 12:34 -> 13:00 is >30m old and window already closed; window check comes first
            self.assertIn(old["status"], {"window_closed", "stale"})

            expired = sv.assess_signal_validity(
                self._signal(created_at="2026-12-14T12:34:00"),
                self._snap(ltp=57.0), now=self._now(),
            )
            self.assertEqual(expired["status"], "expired")

            wait = sv.assess_signal_validity({"action": "NO_TRADE"}, self._snap(), now=self._now())
            self.assertEqual(wait["status"], "wait")
            self.assertFalse(wait["allow_trade"])

    def test_enrich_signal_does_not_mutate_source(self):
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        sig = self._signal()
        with patch.object(sv, "get_settings", return_value=risk):
            out = sv.enrich_signal_validity(sig, self._snap(), now=self._now())
        self.assertEqual(out["validity"]["status"], "tradeable")
        self.assertNotIn("validity", sig)


if __name__ == "__main__":
    unittest.main()
