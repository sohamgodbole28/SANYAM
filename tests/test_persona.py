import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from backend.ai import persona as persona_mod
from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal
from backend.replay.session import ReplaySession


class PersonaTest(unittest.TestCase):
    def test_persona_prompt_is_detailed_and_isolated(self):
        prompt = persona_mod.system_prompt("Aarav")
        self.assertIn("Aarav", prompt)
        self.assertIn("VERIFIED-DATA RULES", prompt)
        self.assertIn("ADVISORY persona", prompt)
        self.assertIn("do not control the deterministic engine", prompt.lower())
        self.assertIn("BUY_CE|BUY_PE|WAIT", prompt)
        self.assertGreater(len(prompt), 1200)

    def test_payload_is_compact_and_has_market_status(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        sig = generate_signal(snap, DEFAULT_CONSTRAINTS, daily_locked=False)
        payload = persona_mod.build_persona_payload(snap, sig)
        encoded = json.dumps(payload, separators=(",", ":"))
        self.assertIn("spot", payload)
        self.assertIn("indicators", payload)
        self.assertIn("option_chain", payload)
        self.assertIn("engine", payload)
        self.assertIn("candle_context", payload)
        self.assertTrue(payload["candle_context"]["recent"])
        self.assertLessEqual(len(payload["option_chain"]["near_strikes"]), 5)
        self.assertNotIn("candles", payload)
        self.assertLess(len(encoded), 8000)

    def test_mock_persona_and_normalisation(self):
        payload = {"spot": {"ltp": 25000}, "feed": {"ok": True}, "engine": {"action": "WAIT"},
                   "indicators": {"5m": {"ema_alignment": "bullish"}}, "option_chain": {}}
        raw = persona_mod._mock_persona(payload)
        out = persona_mod._normalise_result(raw, payload)
        self.assertEqual(out["call"], "WAIT")
        self.assertEqual(out["option_type"], None)
        self.assertIsNone(out["strike"])
        self.assertIn("advice", out)
        bad = persona_mod._normalise_result({"call": "MOON", "conviction": 1000, "risks": ["a", "b", "c"]}, payload)
        self.assertEqual(bad["call"], "WAIT")
        self.assertEqual(bad["conviction"], 100)
        self.assertEqual(len(bad["risks"]), 2)

    def _validity_snap(self, *, ltp=41.0, spot=25900.0, expiry="2026-12-15"):
        return {
            "session": {"market_open": True},
            "meta": {"feed_health": {"ok": True, "reason": ""}, "stale": False, "simulated": False},
            "spot": {"price": spot},
            "option_chain": {
                "available": True, "expiry": expiry,
                "strikes": [{
                    "strike": 25900,
                    "ce": {"ltp": ltp, "bid": max(0.05, ltp - 0.5), "ask": ltp + 0.5},
                    "pe": {"ltp": 30.0, "bid": 29.5, "ask": 30.5},
                }],
            },
        }

    def test_persona_call_validity_statuses(self):
        from datetime import datetime
        from backend.market.calendar import IST
        now = datetime(2026, 12, 15, 12, 0, tzinfo=IST)
        ts = now.isoformat()
        call = {
            "call": "BUY_CE", "option_type": "CE", "strike": 25900,
            "entry": 40.0, "stop": 30.0, "target": 55.0,
            "watch_levels": {"support": 25885, "resistance": 25925},
        }
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        with patch.object(persona_mod, "get_settings", return_value=risk):
            ok = persona_mod.assess_call_validity(call, ts=ts, expiry="2026-12-15", snap=self._validity_snap(), now=now)
            self.assertEqual(ok["status"], "tradeable")
            self.assertTrue(ok["allow_trade"])
            self.assertEqual(ok["suggested_sl"], 30.0)
            self.assertEqual(ok["suggested_tp"], 55.0)

            ran = persona_mod.assess_call_validity(call, ts=ts, expiry="2026-12-15", snap=self._validity_snap(ltp=48.0), now=now)
            self.assertEqual(ran["status"], "ran_away")
            self.assertTrue(ran["allow_trade"])

            stopped = persona_mod.assess_call_validity(call, ts=ts, expiry="2026-12-15", snap=self._validity_snap(ltp=29.0), now=now)
            self.assertEqual(stopped["status"], "invalid")
            self.assertFalse(stopped["allow_trade"])

            hit = persona_mod.assess_call_validity(call, ts=ts, expiry="2026-12-15", snap=self._validity_snap(ltp=56.0), now=now)
            self.assertEqual(hit["status"], "target_hit")
            self.assertFalse(hit["allow_trade"])

            broke = persona_mod.assess_call_validity(call, ts=ts, expiry="2026-12-15", snap=self._validity_snap(spot=25880.0), now=now)
            self.assertEqual(broke["status"], "invalid")
            self.assertIn("support", broke["reason"].lower())

            old_ts = datetime(2026, 12, 14, 14, 0, tzinfo=IST).isoformat()
            old = persona_mod.assess_call_validity(call, ts=old_ts, expiry="2026-12-15", snap=self._validity_snap(), now=now)
            self.assertEqual(old["status"], "expired")

            wait = persona_mod.assess_call_validity({"call": "WAIT"}, ts=ts, snap=self._validity_snap(), now=now)
            self.assertEqual(wait["status"], "wait")
            self.assertFalse(wait["allow_trade"])

    def test_persona_enrich_attaches_validity_without_mutating(self):
        from datetime import datetime
        from backend.market.calendar import IST
        now = datetime(2026, 12, 15, 12, 0, tzinfo=IST)
        call = {"call": "BUY_CE", "option_type": "CE", "strike": 25900,
                "entry": 40.0, "stop": 30.0, "target": 55.0,
                "watch_levels": {"support": 25885, "resistance": 25925}}
        state = {"call": call, "last_updated": now.isoformat(),
                 "history": [{"id": "p-1", "ts": now.isoformat(), "call": dict(call)}]}
        risk = {"risk": {"scalp_sl_points": 8, "scalp_target_points": 10}}
        with patch.object(persona_mod, "get_settings", return_value=risk):
            out = persona_mod.enrich_persona_validity(state, self._validity_snap(), now=now)
        self.assertEqual(out["call"]["validity"]["status"], "tradeable")
        self.assertEqual(out["call_validity"]["status"], "tradeable")
        self.assertEqual(out["history"][0]["validity"]["status"], "tradeable")
        self.assertNotIn("validity", state["call"])
        self.assertNotIn("validity", state["history"][0])

    def test_persona_trend_guard_blocks_counter_trend_call(self):
        payload = {
            "spot": {"ltp": 25880.0},
            "indicators": {
                "5m": {"ema_alignment": "bearish", "vwap": 25920.0},
                "15m": {"ema_alignment": "bearish"},
            },
            "candle_context": {"recent": [
                {"dir": "bear"}, {"dir": "bear"}, {"dir": "bear"},
            ]},
        }
        call = {
            "call": "BUY_CE", "option_type": "CE", "strike": 25900.0,
            "conviction": 68, "setup": "hopeful long", "entry": 40.0, "stop": 30.0, "target": 55.0,
            "advice": "Buy.", "risks": [], "invalidation": "below 25850",
            "watch_levels": {"support": 25850, "resistance": 25950},
        }
        out = persona_mod._apply_trend_guard(call, payload)
        self.assertEqual(out["call"], "WAIT")
        self.assertIsNone(out["option_type"])
        self.assertIsNone(out["strike"])
        self.assertIsNone(out["entry"])
        self.assertIn("trend guard", out["advice"].lower())
        prompt = persona_mod.system_prompt("Aarav")
        self.assertIn("QUALITY OVER FREQUENCY", prompt)
        self.assertIn("Do NOT issue BUY_CE when", prompt)

    def test_persona_mock_run_caches_state_and_usage(self):
        tmp = Path(tempfile.mkdtemp()) / "persona_state.json"
        cfg = {"enabled": True, "name": "Aarav", "provider": "mock", "model": "mock-persona",
               "max_tokens": 420, "interval_seconds": 120, "max_calls_per_day": 120,
               "only_market_hours": False}
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        sig = generate_signal(snap, DEFAULT_CONSTRAINTS, daily_locked=False)

        async def fake_build():
            return snap, sig

        with patch.object(persona_mod, "STATE_FILE", tmp), \
             patch.object(persona_mod, "get_settings", return_value={"persona": cfg}), \
             patch.object(persona_mod, "_build_snapshot_and_signal", AsyncMock(side_effect=fake_build)), \
             patch.object(persona_mod, "_last_state", None), \
             patch.object(persona_mod, "_inflight", False):
            state = asyncio.run(persona_mod.run_persona(force=True, origin="test"))
        self.assertIn(state["state"], {"live", "watching"})
        self.assertIn(state["call"]["call"], {"BUY_CE", "BUY_PE", "WAIT"})
        self.assertGreaterEqual(state["usage"]["calls_today"], 1)
        self.assertGreater(state["usage"]["last_tokens"], 0)
        self.assertTrue(state["advisory_only"])
        self.assertTrue(tmp.exists())
        saved = json.loads(tmp.read_text())
        self.assertEqual(saved["call"]["call"], state["call"]["call"])


if __name__ == "__main__":
    unittest.main()
