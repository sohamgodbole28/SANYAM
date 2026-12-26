"""LuxAlgo SMC mode: standalone engine, isolation and settings."""

from __future__ import annotations

import copy
import math
import random
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from backend.market.calendar import IST
from backend.market.simulator import intraday_path, make_option_chain
from backend.quant.luxalgo import analyze_luxalgo, generate_luxalgo_signal
from backend.quant.optionchain import analyze_chain
from backend.quant.quality_policy import signal_auto_eligibility
from backend.quant.sizing import NIFTY_LOT_SIZE


def _make_bars(seed: int, n: int = 160, start: float = 25800.0,
               drift: float = 0.6, vol: float = 9.0) -> list[dict]:
    rng = random.Random(seed)
    px = start
    t0 = int(datetime(2026, 12, 23, 9, 15, tzinfo=IST).timestamp())
    bars = []
    for i in range(n):
        drift_i = drift + 0.8 * math.sin(i / 14.0 + seed)
        o = px
        c = px + rng.gauss(drift_i, vol)
        if i % 28 in range(14, 22):
            c -= abs(rng.gauss(16, 4))
        h = max(o, c) + abs(rng.gauss(3, 1.5))
        l = min(o, c) - abs(rng.gauss(3, 1.5))
        minute = 15 + i * 5
        bars.append({
            "t": t0 + i * 300,
            "time": f"{9 + minute // 60:02d}:{minute % 60:02d}",
            "o": round(o, 2), "h": round(h, 2), "l": round(l, 2),
            "c": round(c, 2), "v": 100000 + i,
        })
        px = c
    return bars


def _synthetic_snapshot(seed: int, end: int) -> dict:
    bars = _make_bars(seed)[:end]
    spot = bars[-1]["c"]
    day = intraday_path(date(2026, 12, 24), "trend")
    chain_raw = make_option_chain(spot, date(2026, 12, 24), "trend", day["vix"],
                                  day["open"], day["pivots"])
    chain = analyze_chain(chain_raw, spot)
    return {
        "meta": {
            "source": "simulated", "source_label": "Synthetic", "simulated": True,
            "now_ist": "2026-12-23T14:30:00+05:30", "trading_date": "2026-12-23",
            "feed_health": {"ok": True, "severity": "warn", "feed_label": "TEST", "reason": "test"},
        },
        "spot": {"price": spot, "change": 0.0, "change_pct": 0.0},
        "futures": {"price": spot + 20.0, "change_pct": 0.1, "basis": 20.0},
        "vix": {"level": 14.0, "change_pct": 0.0, "regime": {"label": "Low"}},
        "session": {
            "phase": "trend_window", "label": "Test", "is_trading_day": True,
            "is_expiry_day": False, "market_open": True, "ist_time": "14:30",
            "ist_date": "2026-12-23",
        },
        "candles": {"5m": bars[-75:], "15m": []},
        "scalp_candles": {"5m": bars},
        "pivots": {
            "day": {"source_ohlc": {"high": 25840.0, "low": 25580.0, "close": 25790.0}},
            "weekly": {"source_ohlc": {"high": 26020.0, "low": 25490.0, "close": 25700.0}},
        },
        "mtf_levels": {
            "daily": {"high": 25840.0, "low": 25580.0, "label": "Previous Day"},
            "weekly": {"high": 26020.0, "low": 25490.0, "label": "Previous Week"},
            "monthly": {"high": 26300.0, "low": 25120.0, "label": "Previous Month"},
        },
        "option_chain": chain,
        "expiry": {"date": "2026-12-29"},
        "event_risk": {"level": "GREEN", "size_multiplier": 1.0},
    }


def _risk() -> dict:
    return {
        "budget": 20000.0, "capital": 20000.0, "max_loss_per_trade": 3000.0,
        "daily_max_loss": 4000.0, "scalp_max_lots": 1, "max_lots": 20,
        "max_spread_pct": 1.5, "min_premium": 55.0, "max_open_positions": 2,
        "advisory_auto_min_quality": 55.0,
    }


class LuxAlgoAnalysisTest(unittest.TestCase):
    def test_analysis_covers_all_luxalgo_modules(self):
        snap = _synthetic_snapshot(seed=1, end=88)
        analysis = analyze_luxalgo(snap)
        self.assertEqual(analysis["engine_mode"], "luxalgo")
        self.assertIn(analysis["internal"]["trend"], {"bullish", "bearish", "neutral"})
        self.assertIn(analysis["swing"]["trend"], {"bullish", "bearish", "neutral"})
        self.assertTrue(analysis["internal"]["events"])
        self.assertTrue(analysis["order_blocks"]["internal"])
        self.assertIsInstance(analysis["fvgs"], list)
        self.assertIn("equal_highs", analysis)
        self.assertIn("equal_lows", analysis)
        self.assertTrue(analysis["premium_discount"]["range_high"] > analysis["premium_discount"]["range_low"])
        self.assertIn(analysis["premium_discount"]["zone"], {"premium", "discount", "equilibrium"})
        for key in ("daily", "weekly", "monthly"):
            self.assertTrue(analysis["mtf"][key]["available"])
            self.assertIsNotNone(analysis["mtf"][key]["high"])
        self.assertIn(analysis["colored_trend"], {"bullish", "bearish"})
        self.assertIsNotNone(analysis["atr"])

    def test_bearish_fvg_retest_produces_pe_contract_with_2r(self):
        snap = _synthetic_snapshot(seed=1, end=88)
        sig = generate_luxalgo_signal(snap, _risk())
        self.assertEqual(sig["engine_mode"], "luxalgo")
        self.assertEqual(sig["action"], "BUY_PE")
        self.assertTrue(sig["confirmed"])
        self.assertEqual(sig["call_tier"], "confirmed")
        self.assertGreaterEqual(sig["confidence"], 60)
        self.assertIn(sig["quality_tier"], {"A", "B"})
        self.assertTrue(sig["auto_eligible"])
        self.assertFalse(sig["ai"]["enabled"])
        c = sig["contract"]
        self.assertEqual(c["option_type"], "PE")
        self.assertEqual(c["quantity"], NIFTY_LOT_SIZE)
        self.assertIn(c["moneyness"], {"ATM", "ITM"})
        self.assertGreaterEqual(c["fair_rr"], 2.0)
        self.assertGreater(c["target"]["premium"], c["premium"])
        self.assertLess(c["stop_loss"]["premium"], c["premium"])
        self.assertEqual(sig["setup"]["setup_id"], "lux_fvg")
        self.assertIn("luxalgo", sig)

    def test_bullish_choch_retest_produces_ce_contract(self):
        snap = _synthetic_snapshot(seed=4, end=152)
        sig = generate_luxalgo_signal(snap, _risk())
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertTrue(sig["confirmed"])
        self.assertGreaterEqual(sig["confidence"], 60)
        self.assertEqual(sig["contract"]["option_type"], "CE")
        self.assertGreaterEqual(sig["contract"]["fair_rr"], 2.0)
        self.assertTrue(sig["setup"]["setup_id"].startswith("lux_"))

    def test_wait_signal_has_lux_analysis_and_no_sanyam_fields(self):
        snap = _synthetic_snapshot(seed=1, end=88)
        # Force the candidate below the threshold to exercise the setup_wait path.
        sig = generate_luxalgo_signal(snap, _risk(), config={"min_confidence": 99})
        self.assertEqual(sig["action"], "NO_TRADE")
        self.assertEqual(sig["engine_mode"], "luxalgo")
        self.assertIn("luxalgo", sig)
        self.assertIn("side_scores", sig["luxalgo"])
        self.assertTrue(sig["no_trade_reasons"])
        self.assertIsNone(sig.get("strategy_board", None) or None)
        # WAIT context must show the active/bias side, not always bullish.
        self.assertEqual(sig["context"]["bias"], "bearish")
        self.assertEqual(sig["context"]["score"], sig["luxalgo"]["side_scores"]["bearish"]["score"])

    def test_no_trigger_wait_context_uses_bias_side(self):
        snap = _synthetic_snapshot(seed=1, end=88)
        flat = copy.deepcopy(snap)
        for b in flat["scalp_candles"]["5m"]:
            b["o"] = b["c"] = b["h"] = b["l"] = 25800.0
        for b in flat["candles"]["5m"]:
            b["o"] = b["c"] = b["h"] = b["l"] = 25800.0
        flat["spot"]["price"] = 25800.0
        sig = generate_luxalgo_signal(flat, _risk())
        self.assertEqual(sig["action"], "NO_TRADE")
        self.assertIsNotNone(sig.get("luxalgo"))
        ctx = sig["context"]
        side_scores = sig["luxalgo"]["side_scores"]
        self.assertIn(ctx.get("bias"), {"bullish", "bearish"})
        self.assertEqual(ctx["score"], side_scores[ctx["bias"]]["score"])
        self.assertEqual(ctx.get("checks"), side_scores[ctx["bias"]].get("checks"))

    def test_premium_discount_uses_recent_leg_when_trend_extended(self):
        from backend.quant.luxalgo import _premium_discount
        # Down-trended session with a sharp recent rebound: major range discount,
        # but the most recent leg is in premium (favorable for a bearish retest).
        bars = []
        px = 25500.0
        for i in range(60):
            if i < 44:
                nxt = px - 5.0
            elif i < 52:
                nxt = px + 6.0
            else:
                nxt = px + 4.0
            o, c = px, nxt
            bars.append({"t": 1000 + i * 300, "o": o, "h": max(o, c) + 2, "l": min(o, c) - 2, "c": c})
            px = nxt
        swing = {"swing_high": {"price": 25620.0}, "swing_low": {"price": 25200.0}}
        spot = 25360.0
        pd = _premium_discount(spot, swing, bars)
        self.assertLess(pd["position_pct"], 0.45)
        self.assertGreater(pd["short_term_position_pct"], 0.55)
        self.assertTrue(pd["short_favorable"])

    def test_custom_weights_tiers_auto_floor_and_module_toggles(self):
        from backend.quant.luxalgo import analyze_luxalgo_full, _tier_for, _weight
        from backend.quant.quality_policy import signal_auto_eligibility
        snap = _synthetic_snapshot(seed=1, end=88)
        # Custom confluence weight changes the check weight used in scoring.
        a = analyze_luxalgo_full(snap, {"weights": {"order_block": 40}})
        bear_checks = a["side_scores"]["bearish"]["checks"]
        ob = next(c for c in bear_checks if c["name"] == "order_block")
        self.assertEqual(ob["weight"], 40)
        self.assertEqual(_weight({"weights": {"order_block": 40}}, "order_block", 18), 40)
        self.assertEqual(_tier_for(75, {"tier_a_min": 75}), "A")
        self.assertEqual(_tier_for(74.9, {"tier_a_min": 75}), "B")
        # Disabling a module makes its check neutral (not a failure).
        a2 = analyze_luxalgo_full(snap, {"premium_discount": False, "mtf_highs_lows": False})
        for side in ("bullish", "bearish"):
            by_name = {c["name"]: c for c in a2["side_scores"][side]["checks"]}
            self.assertTrue(by_name["premium_discount"]["ok"])
            self.assertIn("disabled", by_name["premium_discount"]["detail"])
            self.assertTrue(by_name["mtf_levels"]["ok"])
            self.assertIn("disabled", by_name["mtf_levels"]["detail"])
        # Custom tier cutoffs mark even a strong score as tier C (manual-only).
        sig = generate_luxalgo_signal(snap, _risk(), config={"tier_a_min": 99.5, "tier_b_min": 99})
        self.assertEqual(sig["action"], "BUY_PE")
        self.assertEqual(sig["quality_tier"], "C")
        self.assertFalse(sig["auto_eligible"])
        # Lux auto-entry floor is independent from Sanyam's advisory floor.
        base = {
            "engine_mode": "luxalgo", "action": "BUY_PE", "confirmed": True,
            "call_tier": "confirmed", "quality_score": 65, "quality_tier": "B",
            "constraints": {"luxalgo": {"auto_min_quality": 60}},
        }
        ok, _ = signal_auto_eligibility(base, {"advisory_auto_min_quality": 55})
        self.assertTrue(ok)
        raised = {**base, "constraints": {"luxalgo": {"auto_min_quality": 70}}}
        ok, _ = signal_auto_eligibility(raised, {"advisory_auto_min_quality": 55})
        self.assertFalse(ok)

    def test_daily_lock_and_closed_market_block_calls(self):
        snap = _synthetic_snapshot(seed=1, end=88)
        locked = generate_luxalgo_signal(snap, _risk(), daily_locked=True, daily_lock_reason="Daily max loss lock")
        self.assertEqual(locked["action"], "NO_TRADE")
        self.assertIn("Daily max loss", " ".join(locked["no_trade_reasons"]))
        closed = copy.deepcopy(snap)
        closed["session"]["market_open"] = False
        closed["session"]["is_trading_day"] = True
        closed["session"]["phase"] = "closed"
        closed_sig = generate_luxalgo_signal(closed, _risk())
        self.assertEqual(closed_sig["action"], "NO_TRADE")
        self.assertEqual(closed_sig["confidence_kind"], "preopen")

    def test_live_provider_preserves_prior_month_for_mtf(self):
        from backend.market.providers import MarketService
        now = datetime.now(IST)
        ts = int(now.timestamp())
        candle = {"t": ts, "o": 25500.0, "h": 25510.0, "l": 25490.0, "c": 25500.0, "v": 1000}
        prior_month = {"month": "2026-11", "high": 26200.0, "low": 25200.0, "close": 25500.0, "sessions": 20}
        fake = {
            "option_chain": {"expiry": "2026-12-29", "spot": 25500.0, "strikes": []},
            "candles": [candle], "history_1m": [], "futures_candles": [],
            "futures_history_1m": [], "futures_contract": None, "futures_price": None,
            "spot": 25500.0,
            "quote": {"last_price": 25500.0, "net_change": 10.0, "timestamp": now.isoformat(),
                      "ohlc": {"open": 25480.0, "high": 25520.0, "low": 25470.0, "close": 25500.0}},
            "quote_ts": ts, "prior": {"date": "2026-12-24", "high": 25600.0, "low": 25400.0, "close": 25490.0},
            "weekly": [], "prior_month": prior_month, "vix": 14.0, "vix_change_pct": 1.0,
            "data_date": now.date().isoformat(),
        }
        svc = MarketService()
        with patch("backend.market.upstox.configured", return_value=True), \
             patch("backend.market.upstox.live_snapshot", return_value=fake), \
             patch("backend.market.chain_archive.capture", return_value={"ok": True}), \
             patch("backend.market.feed_v3.feed_v3.status", return_value={}), \
             patch("backend.market.feed_v3.feed_v3.snapshot", return_value=None), \
             patch("backend.market.feed_v3.feed_v3.apply_chain"), \
             patch("backend.market.feed_v3.feed_v3.update_option_keys"):
            snap = svc._live_snapshot()
        self.assertEqual(snap["source"], "upstox")
        self.assertEqual(snap["prior_month"], prior_month)
        self.assertEqual(snap["prior_month"]["high"], 26200.0)


class LuxAlgoIsolationTest(unittest.TestCase):
    def test_quality_policy_has_independent_lux_rule(self):
        lux = {
            "engine_mode": "luxalgo", "action": "BUY_CE", "confirmed": True,
            "call_tier": "confirmed", "quality_score": 72, "quality_tier": "B",
            "constraints": {"advisory_auto_min_quality": 55},
        }
        ok, reason = signal_auto_eligibility(lux, {"advisory_auto_min_quality": 55})
        self.assertTrue(ok, reason)
        lux_adv = {**lux, "confirmed": False, "call_tier": "advisory"}
        ok, _ = signal_auto_eligibility(lux_adv, {"advisory_auto_min_quality": 55})
        self.assertFalse(ok)
        lux_c = {**lux, "quality_tier": "C"}
        ok, _ = signal_auto_eligibility(lux_c, {"advisory_auto_min_quality": 55})
        self.assertFalse(ok)

    def test_signal_streams_persist_separately_by_engine_mode(self):
        import backend.store as store
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(store, "DB_PATH", Path(tmp) / "test.db"):
                store.ensure_db()
                sanyam = {"engine_mode": "sanyam", "action": "BUY_CE", "confidence": 80,
                          "setup": {"setup_id": "scalp_pullback", "name": "Pullback"},
                          "contract": {"strike": 25000, "option_type": "CE", "expiry": "2026-12-29"}}
                lux = {"engine_mode": "luxalgo", "action": "BUY_PE", "confidence": 74,
                       "setup": {"setup_id": "lux_fvg", "name": "Lux FVG"},
                       "contract": {"strike": 25100, "option_type": "PE", "expiry": "2026-12-29"}}
                id1 = store.save_signal(sanyam)
                id2 = store.save_signal(lux)
                self.assertNotEqual(id1, id2)
                lux_rows = store.list_signals(10, engine_mode="luxalgo")
                sanyam_rows = store.list_signals(10, engine_mode="sanyam")
                self.assertEqual([r["id"] for r in lux_rows], [id2])
                self.assertEqual([r["id"] for r in sanyam_rows], [id1])
                self.assertEqual(store.get_signal(id2)["engine_mode"], "luxalgo")
                # Settings keep the mode switch separate from Sanyam risk/risk history.
                store.save_settings({"engine": {"mode": "luxalgo"}})
                s = store.get_settings(redact=False)
                self.assertEqual(s["engine"]["mode"], "luxalgo")
                self.assertEqual(s["engine"]["luxalgo"]["ob_filter"], "atr")
                self.assertEqual(s["risk"]["scalp_pullback_enabled"], True)
                self.assertEqual(s["paper"]["mode"], "autonomous")
                store.save_settings({"engine": {"mode": "sanyam"}})
                self.assertEqual(store.get_settings(redact=False)["engine"]["mode"], "sanyam")

    def test_live_decision_cache_is_per_engine(self):
        from backend.services import live_decision
        live_decision.clear_latest()
        sanyam = {"engine_mode": "sanyam", "action": "NO_TRADE", "confidence": 40}
        lux = {"engine_mode": "luxalgo", "action": "NO_TRADE", "confidence": 66}
        live_decision.set_latest(sanyam, persisted=True)
        live_decision.set_latest(lux, persisted=True)
        self.assertEqual(live_decision.get_latest(30, "sanyam")["signal"]["confidence"], 40)
        self.assertEqual(live_decision.get_latest(30, "luxalgo")["signal"]["confidence"], 66)
        live_decision.clear_latest()

    def test_execute_scan_routes_to_luxalgo_without_sanyam_or_ai(self):
        import asyncio
        import backend.store as store
        from backend.services import signals as signal_service
        snap = _synthetic_snapshot(seed=1, end=88)
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(store, "DB_PATH", Path(tmp) / "test.db"), \
                 patch.object(signal_service, "build_snapshot", return_value=snap), \
                 patch.object(signal_service, "generate_signal", side_effect=AssertionError("Sanyam engine must not run in Lux mode")), \
                 patch.object(signal_service, "run_pipeline", side_effect=AssertionError("AI pipeline must not run in Lux mode")), \
                 patch("backend.services.paper_sessions.ensure_session"), \
                 patch("backend.services.paper_sessions.log_feed"), \
                 patch("backend.services.paper_sessions.log_decision"), \
                 patch("backend.services.paper_sessions.log_event"), \
                 patch.object(signal_service, "log_scan_event"):
                store.ensure_db()
                store.save_settings({"engine": {"mode": "luxalgo"}})
                sig = asyncio.run(signal_service.execute_scan(use_ai=True, persist=True, origin="test"))
                self.assertEqual(sig["engine_mode"], "luxalgo")
                self.assertEqual(sig["action"], "BUY_PE")
                self.assertFalse(sig["ai"]["enabled"])
                self.assertEqual(sig["scan_meta"]["engine_mode"], "luxalgo")
                self.assertTrue(sig.get("id"))
                lux_rows = store.list_signals(10, engine_mode="luxalgo")
                sanyam_rows = store.list_signals(10, engine_mode="sanyam")
                self.assertEqual([r["id"] for r in lux_rows], [sig["id"]])
                self.assertEqual(sanyam_rows, [])

    def test_replay_practice_uses_lux_engine_not_sanyam_and_disables_ai(self):
        from backend.replay.practice import run_practice
        with patch("backend.replay.practice.generate_signal", side_effect=AssertionError("Sanyam engine must not run in Lux replay")):
            res = run_practice(
                days=1, source="simulator", starting_cash=50000,
                constraints=_risk(), save=False,
                engine_mode="luxalgo", lux_config={},
            )
        self.assertEqual(res["engine_mode"], "luxalgo")
        self.assertEqual(res["engine_label"], "LuxAlgo SMC")
        self.assertGreater(len(res["decisions"]), 0)
        self.assertTrue(all(d.get("engine_mode") == "luxalgo" for d in res["decisions"]))
        self.assertFalse(res["ai"]["requested"])
        self.assertIn("LuxAlgo SMC", res["label"])
        first = res["decisions"][0]
        self.assertIn("confluence", first)
        self.assertIn("quality_tier", first)

    def test_run_replay_routes_to_lux_engine(self):
        from backend.services.backtest import run_replay
        with patch("backend.services.backtest.generate_signal", side_effect=AssertionError("Sanyam engine must not run in Lux replay")):
            res = run_replay(day_iso="2026-12-11", tf="5m", source="simulator",
                             engine_mode="luxalgo", lux_config={})
        self.assertEqual(res["engine_mode"], "luxalgo")
        self.assertEqual(res["engine_label"], "LuxAlgo SMC")
        self.assertIn("LuxAlgo SMC", res["label"])
        self.assertIsInstance(res.get("signals"), list)

    def test_lux_paper_position_ignores_sanyam_trailing_ratchet(self):
        from backend.paper.broker import PaperBroker
        b = PaperBroker(":memory:", book="lux-exit", starting_cash=100000)
        try:
            quote = {"bid": 99.95, "ask": 100.05, "ltp": 100.0, "mid": 100.0, "spread_pct": 0.1}
            res = b.place_order(
                side="BUY", qty=NIFTY_LOT_SIZE, quote=quote,
                now="2026-12-23T10:00:00+05:30",
                strike=25800, option_type="PE", sl=70.0, tp=300.0,
                meta={"engine_mode": "luxalgo"},
            )
            self.assertTrue(res["ok"])
            pid = int(res["position_id"])
            # Sanyam's profit ratchet would normally exit at 113.5 after a 120 peak.
            b.mark_to_market(
                {pid: {"bid": 119.95, "ask": 120.05, "ltp": 120.0}},
                now="2026-12-23T10:05:00+05:30",
                profit_lock_trigger_pct=10, profit_lock_giveback_pct=30,
                trail_pct=15, breakeven_trigger_pct=12, breakeven_lock_pct=2,
            )
            b.mark_to_market(
                {pid: {"bid": 113.45, "ask": 113.55, "ltp": 113.5}},
                now="2026-12-23T10:06:00+05:30",
                profit_lock_trigger_pct=10, profit_lock_giveback_pct=30,
                trail_pct=15, breakeven_trigger_pct=12, breakeven_lock_pct=2,
            )
            pos = b.get_position(pid)
            self.assertEqual(pos["status"], "OPEN")
            self.assertEqual(float(pos["sl"]), 70.0)
            # Lux structural target still closes the position.
            b.mark_to_market(
                {pid: {"bid": 299.95, "ask": 300.05, "ltp": 300.0}},
                now="2026-12-23T10:10:00+05:30",
            )
            pos = b.get_position(pid)
            self.assertEqual(pos["status"], "CLOSED")
            self.assertEqual(pos["exit_reason"], "TARGET")
        finally:
            b.conn.close()


if __name__ == "__main__":
    unittest.main()
