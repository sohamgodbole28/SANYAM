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
