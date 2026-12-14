"""Tests for multi-timeframe context, adaptive exits and the offline AI path."""

from __future__ import annotations

import asyncio
import unittest
from datetime import datetime

from backend.ai.pipeline import run_pipeline
from backend.ai.providers import chat_completion, extract_json
from backend.market.sentiment import market_sentiment, score_news
from backend.paper.broker import PaperBroker
from backend.quant.context import (
    build_context,
    momentum_ignition,
    opening_range,
    volatility_state,
    volume_profile,
)
from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal, market_readiness
from backend.quant.indicators import compute_indicators
from backend.replay.session import ReplaySession


class ContextMathTest(unittest.TestCase):
    def _bars(self, n=60):
        out = []
        price = 26000.0
        for i in range(n):
            drift = 2.0 if i % 7 else -3.0
            o = price
            c = price + drift
            out.append({
                "t": 1765000000 + i * 60,
                "o": o, "h": max(o, c) + 2.0, "l": min(o, c) - 2.0, "c": c,
                "v": 0 if i % 2 else 1000 + i,
            })
            price = c
        return out

    def test_volume_profile_ordering(self):
        vp = volume_profile(self._bars())
        self.assertTrue(vp["available"])
        self.assertLessEqual(vp["val"], vp["poc"])
        self.assertLessEqual(vp["poc"], vp["vah"])
        self.assertIn(vp["position"], {"above_value", "inside_value", "below_value"})

    def test_opening_range(self):
        orb = opening_range(self._bars(30), minutes=15)
        self.assertTrue(orb["available"])
        self.assertGreaterEqual(orb["high"], orb["low"])
        self.assertIn(orb["state"], {"above", "inside", "below"})
        self.assertEqual(orb["bars_after"], 15)

    def test_volatility_state(self):
        vol = volatility_state(self._bars(), atr=20)
        self.assertTrue(vol["available"])
        self.assertIn(vol["state"], {"compressed", "normal", "expanded"})
        self.assertGreaterEqual(vol["ratio"], 0)

    def test_momentum_ignition_direction(self):
        bars = self._bars()
        ign = momentum_ignition(bars, vol_z=1.5)
        self.assertTrue(ign["available"])
        self.assertIn(ign["direction"], {"bullish", "bearish", "neutral"})

    def test_context_is_deterministic_and_bounded(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        bars = (snap["candles"]["5m"] or [])[:-1]
        ind = snap["indicators"]["5m"]
        a = build_context(snap, bars, ind, side="bullish", setup_id="support_bounce",
                          trigger_level=snap["pivots"]["day"]["fib"]["S1"], atr=20,
                          vol_z=1.0, oi_ok=True, target_distance=40)
        b = build_context(snap, bars, ind, side="bullish", setup_id="support_bounce",
                          trigger_level=snap["pivots"]["day"]["fib"]["S1"], atr=20,
                          vol_z=1.0, oi_ok=True, target_distance=40)
        self.assertEqual(a, b)
        self.assertGreaterEqual(a["score"], 0)
        self.assertLessEqual(a["score"], 100)
        self.assertIn(a["tier"], {"A", "B", "C", "D"})
        self.assertLessEqual(a["passed"], a["total"])
        self.assertTrue(a["checks"])


class HtfWarmupTest(unittest.TestCase):
    def test_ema_alignment_falls_back_to_ema9_21_while_ema50_warms(self):
        bars = [
            {"t": 1765000000 + i * 900, "o": 100 + i, "h": 101 + i, "l": 99 + i,
             "c": 100.5 + i, "v": 0}
            for i in range(15)
        ]
        ind = compute_indicators(bars, 15)
        self.assertIsNone(ind["ema50"])
        self.assertEqual(ind["ema_alignment"], "bullish")
        self.assertIn("warming", ind["ema_alignment_basis"])

    def test_htf_check_passes_when_ema50_is_warming(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        snap["indicators"]["15m"] = {
            "ema_alignment": "bullish",
            "ema_alignment_basis": "ema9/21 (ema50 warming)",
            "rsi14": None,
            "macd": None,
        }
        bars = (snap["candles"]["5m"] or [])[:-1]
        ind = snap["indicators"]["5m"]
        ctx = build_context(
            snap, bars, ind, side="bullish", setup_id="market_scan",
            trigger_level=None, atr=20, vol_z=1.0, oi_ok=True, target_distance=40,
        )
        htf = next(c for c in ctx["checks"] if c["name"] == "htf_trend")
        self.assertTrue(htf["ok"])
        self.assertIn("warming", htf["detail"])


class HypothesisTest(unittest.TestCase):
    def test_decisions_carry_a_trigger_hypothesis(self):
        session = ReplaySession("2026-12-11", "simulator")
        states = set()
        for i in range(20, len(session.candles), 10):
            sig = generate_signal(session.snapshot(i), DEFAULT_CONSTRAINTS)
            h = sig.get("hypothesis")
            self.assertIsInstance(h, dict)
            self.assertIn(h.get("state"), {"waiting", "blocked", "actionable", "preopen"})
            self.assertTrue(h.get("headline"))
            self.assertTrue(h.get("needs"))
            self.assertTrue(h.get("success_path"))
            states.add(h["state"])
        self.assertTrue(states)


class MarketReadinessTest(unittest.TestCase):
    def test_wait_has_only_the_scored_checks(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        ctx = market_readiness(snap)
        self.assertEqual(len(ctx["checks"]), 3)
        self.assertEqual({c["name"] for c in ctx["checks"]},
                         {"htf_trend", "oi_confirmation", "sweep_reclaim"})
        self.assertGreaterEqual(ctx["score"], 0)
        self.assertLessEqual(ctx["score"], 100)
        self.assertIn(ctx["tier"], {"A", "B", "C", "D"})
        self.assertLessEqual(ctx["passed"], ctx["total"])
        self.assertIn(ctx["bias"], {"bullish", "bearish"})
        self.assertTrue(ctx.get("market_scan"))


class SentimentTest(unittest.TestCase):
    def test_positive_and_negative_news(self):
        pos = score_news([{"title": "Nifty surges to record high on strong inflows", "impact": "high"}])
        neg = score_news([{"title": "Nifty crashes as war fears and tariffs hit markets", "impact": "high"}])
        self.assertGreater(pos["score"], 0)
        self.assertLess(neg["score"], 0)

    def test_no_news_is_neutral_but_uses_options_context(self):
        snap = {
            "news": {"items": []},
            "vix": {"level": 12.0, "regime": {"label": "Low Volatility Compression"}},
            "option_chain": {"pcr": 1.20, "max_pain": 26000},
            "spot": {"price": 25900},
            "event_risk": {"level": "GREEN"},
        }
        s = market_sentiment(snap, [])
        self.assertEqual(s["news"]["items"], 0)
        self.assertEqual(s["source"], "pcr+vix")
        self.assertGreater(s["score"], 0)


class AdaptiveExitTest(unittest.TestCase):
    def setUp(self):
        self.broker = PaperBroker(":memory:", book="exit", starting_cash=100000)
        self.q = {"bid": 99.95, "ask": 100.05, "ltp": 100.0, "mid": 100.0, "spread_pct": 0.1}
        self.now = "2026-12-11T10:00:00+05:30"
        self.pos = self.broker.place_order(
            side="BUY", qty=65, quote=self.q, now=self.now,
            strike=26000, option_type="CE", sl=88.0, tp=140.0,
        )
        self.pid = self.pos["position_id"]

    def test_initial_sl_is_recorded(self):
        p = self.broker.get_position(self.pid)
        self.assertEqual(p["initial_sl"], 88.0)

    def test_breakeven_only_uses_prior_close(self):
        # First mark sets the close peak but must not tighten the stop yet.
        self.broker.mark_to_market(
            {self.pid: {"bid": 111.95, "ask": 112.05, "ltp": 112.0}},
            now="2026-12-11T10:05:00+05:30",
            bars={self.pid: {"o": 100, "h": 113, "l": 99, "c": 112}},
            breakeven_trigger_pct=10, breakeven_lock_pct=2,
        )
        p = self.broker.get_position(self.pid)
        self.assertEqual(p["sl"], 88.0)
        # Next mark can use the prior close peak: 2% above entry.
        self.broker.mark_to_market(
            {self.pid: {"bid": 110.95, "ask": 111.05, "ltp": 111.0}},
            now="2026-12-11T10:06:00+05:30",
            bars={self.pid: {"o": 112, "h": 112, "l": 109, "c": 111}},
            breakeven_trigger_pct=10, breakeven_lock_pct=2,
        )
        p = self.broker.get_position(self.pid)
        self.assertGreaterEqual(p["sl"], 102.0)
        self.assertEqual(p["status"], "OPEN")

    def test_time_stop_closes(self):
        self.broker.mark_to_market(
            {self.pid: {"bid": 99.95, "ask": 100.05, "ltp": 100.0}},
            now="2026-12-11T11:31:00+05:30",
            max_hold_minutes=90,
        )
        p = self.broker.get_position(self.pid)
        self.assertEqual(p["status"], "CLOSED")
        self.assertEqual(p["exit_reason"], "TIME_STOP")


class UpstoxParserTest(unittest.TestCase):
    def test_candle_and_leg_parsing(self):
        from backend.market.upstox import _candles, _leg
        candles = _candles([
            ["2026-12-11T09:15:00+05:30", 25500, 25510, 25490, 25505, 1200, 0],
            ["2026-12-11T09:16:00+05:30", 25505, 25520, 25500, 25515, 900, 0],
        ])
        self.assertEqual(len(candles), 2)
        self.assertLess(candles[0]["t"], candles[1]["t"])
        self.assertEqual(candles[0]["time"], "09:15")
        leg = _leg({
            "market_data": {"ltp": 150, "oi": 1000, "prev_oi": 800, "bid_price": 149.9,
                            "ask_price": 150.1, "bid_qty": 50, "ask_qty": 60,
                            "volume": 5000, "close_price": 140},
            "option_greeks": {"iv": 13.5, "delta": 0.5, "gamma": 0.001, "theta": -10},
        })
        self.assertEqual(leg["oi"], 1000)
        self.assertEqual(leg["chg_oi"], 200)
        self.assertEqual(leg["prev_oi"], 800)
        self.assertEqual(leg["iv"], 13.5)
        self.assertEqual(leg["delta"], 0.5)
        self.assertGreater(leg["spread_pct"], 0)

    def test_token_expiry_is_iso(self):
        from datetime import datetime
        from backend.market.upstox import token_expiry
        self.assertIsInstance(datetime.fromisoformat(token_expiry()), datetime)


class TraderReadinessTest(unittest.TestCase):
    def test_stale_snapshot_remains_real(self):
        from backend.market.providers import MarketService
        svc = MarketService()
        svc._last_real = {"source": "upstox", "source_label": "Upstox Live", "spot": 25921.8}
        snap = svc._stale_snapshot()
        self.assertIsNotNone(snap)
        self.assertTrue(snap["stale"])
        self.assertIn("STALE", snap["source_label"])
        self.assertEqual(snap["source"], "upstox")

    def test_chain_archive_roundtrip(self):
        import tempfile
        from pathlib import Path
        from backend.market import chain_archive
        old = chain_archive.ARCHIVE_DIR
        try:
            with tempfile.TemporaryDirectory() as tmp:
                chain_archive.ARCHIVE_DIR = Path(tmp)
                chain_archive._last_capture.clear()
                chain = {
                    "expiry": "2026-12-15", "spot": 25900,
                    "strikes": [{
                        "strike": 25900,
                        "ce": {"oi": 1000, "ltp": 100, "bid": 99.9, "ask": 100.1},
                        "pe": {"oi": 1200, "ltp": 110, "bid": 109.9, "ask": 110.1},
                    }],
                }
                res = chain_archive.capture(chain, 25900, "upstox", force=True)
                self.assertTrue(res["ok"])
                st = chain_archive.status()
                self.assertEqual(st["days"], 1)
                self.assertEqual(st["snapshots"], 1)
        finally:
            chain_archive.ARCHIVE_DIR = old
            chain_archive._last_capture.clear()


class ArchiveReplayTest(unittest.TestCase):
    def test_dataset_session_uses_archive_chain(self):
        import json, tempfile
        from pathlib import Path
        from backend.datasets.store import list_datasets
        from backend.market import chain_archive
        from backend.replay.dataset_session import DatasetSession
        ds = next((x for x in list_datasets() if x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("No Upstox dataset")
        old = chain_archive.ARCHIVE_DIR
        try:
            with tempfile.TemporaryDirectory() as tmp:
                chain_archive.ARCHIVE_DIR = Path(tmp)
                day = ds["date"]
                path = Path(tmp) / f"{day}.jsonl"
                rec = {
                    "ts": f"{day}T09:20:00+05:30", "spot": 25900, "expiry": "2026-12-15",
                    "source": "upstox",
                    "strikes": [{
                        "strike": 25900,
                        "ce": {"oi": 1000, "ltp": 100, "bid": 99.9, "ask": 100.1, "iv": 14, "delta": 0.5, "gamma": 0.001, "theta": -10, "chg_oi": 10, "prev_oi": 990, "volume": 100, "mid": 100, "spread_pct": 0.2, "bid_qty": 10, "ask_qty": 10, "change_pct": 1},
                        "pe": {"oi": 1200, "ltp": 110, "bid": 109.9, "ask": 110.1, "iv": 15, "delta": -0.5, "gamma": 0.001, "theta": -11, "chg_oi": 20, "prev_oi": 1180, "volume": 120, "mid": 110, "spread_pct": 0.2, "bid_qty": 10, "ask_qty": 10, "change_pct": 1},
                    }],
                }
                path.write_text(json.dumps(rec) + "\n" + json.dumps({**rec, "ts": f"{day}T09:21:00+05:30"}) + "\n")
                sess = DatasetSession(ds["id"])
                self.assertTrue(sess._archive_chain)
                snap = sess.snapshot(100)
                self.assertEqual(snap["meta"]["replay"]["option_surface"], "archived_chain")
                chain = sess.raw_chain(100)
                self.assertGreater(len(chain["strikes"]), 0)
        finally:
            chain_archive.ARCHIVE_DIR = old


class GatewayHeaderTest(unittest.TestCase):
    def test_opencode_session_header(self):
        from backend.ai.providers import _extra_headers
        h = _extra_headers("https://opencode.ai/inference/go/openai/v1")
        self.assertIn("x-opencode-session", h)
        self.assertTrue(h["x-opencode-session"])
        self.assertIn("User-Agent", h)

    def test_other_providers_do_not_get_session_header(self):
        from backend.ai.providers import _extra_headers
        h = _extra_headers("https://api.openai.com/v1")
        self.assertNotIn("x-opencode-session", h)
        self.assertIn("User-Agent", h)


class MockAIPipelineTest(unittest.TestCase):
    @staticmethod
    def _snapshot_and_signal():
        session = ReplaySession("2026-12-11", "simulator")
        for i in range(20, len(session.candles), 5):
            snap = session.snapshot(i)
            sig = generate_signal(snap, {**DEFAULT_CONSTRAINTS, "context_mode": True, "min_confluence": 2})
            if sig.get("action", "").startswith("BUY"):
                return snap, sig
        return None, None

    def test_mock_provider_returns_json(self):
        result = asyncio.run(chat_completion(
            {"provider": "mock", "model": "mock-auditor"},
            "You are the Quant & Open-Interest Auditor.", '{"signal":{"action":"BUY_CE","confidence":70}}',
        ))
        data = extract_json(result["text"])
        self.assertIsNotNone(data)
        self.assertEqual(result["provider"], "mock")

    def test_pipeline_confirms_or_downgrades_without_inventing(self):
        snap, sig = self._snapshot_and_signal()
        if not sig:
            self.skipTest("No BUY signal in fixture")
        cfg = {
            "enabled": True,
            "deep": {"provider": "mock", "model": "mock-auditor"},
            "fast": {"provider": "mock", "model": "mock-auditor"},
            "fallback_to_fast": True,
        }
        out = asyncio.run(run_pipeline(snap, sig, cfg))
        self.assertTrue(out["ai"]["enabled"])
        self.assertIn(out["ai"]["verdict"], {"CONFIRM", "DOWNGRADE", "WAIT"})
        self.assertTrue(out["ai"]["grounded"])
        self.assertIsNone(out["ai"].get("ungrounded_values"))
        self.assertIn(out["action"], {"BUY_CE", "BUY_PE", "NO_TRADE"})
        self.assertGreaterEqual(out["confidence"], 0)
        self.assertLessEqual(out["confidence"], 100)

    def test_red_event_risk_vetoes(self):
        snap, sig = self._snapshot_and_signal()
        if not sig:
            self.skipTest("No BUY signal in fixture")
        snap["event_risk"] = {"level": "RED", "label": "No New Trades", "size_multiplier": 0.0, "reasons": ["test"]}
        cfg = {"enabled": False, "deep": {}, "fast": {}, "fallback_to_fast": False}
        out = asyncio.run(run_pipeline(snap, sig, cfg))
        self.assertEqual(out["action"], "NO_TRADE")
        self.assertTrue(out.get("no_trade_reasons"))


class DatasetDeterminismTest(unittest.TestCase):
    def test_same_dataset_same_surface(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession
        datasets = list_datasets()
        if not datasets:
            self.skipTest("No imported datasets")
        ds = sorted(datasets, key=lambda d: d["date"])[0]
        a = DatasetSession(ds["id"]).raw_chain(100)
        b = DatasetSession(ds["id"]).raw_chain(100)
        self.assertEqual(a["strikes"][0]["ce"]["oi"], b["strikes"][0]["ce"]["oi"])
        self.assertEqual(a["strikes"][0]["ce"]["ltp"], b["strikes"][0]["ce"]["ltp"])


if __name__ == "__main__":
    unittest.main()
