import unittest
from unittest.mock import patch

from backend.quant.engine import DEFAULT_CONSTRAINTS, generate_signal
from backend.quant.scalping import evaluate_scalp_detailed
from backend.replay.session import ReplaySession


class AdaptiveStrategyBoardTest(unittest.TestCase):
    def test_defaults_enable_all_strategies_with_loose_quick_plan(self):
        for key in (
            "scalp_pullback_enabled", "scalp_breakout_enabled", "scalp_orb_enabled",
            "scalp_orb30_enabled", "scalp_h2_enabled", "scalp_dip_enabled",
            "scalp_drive_enabled", "scalp_pm_enabled", "scalp_vwap_enabled",
            "scalp_midday_box_enabled", "scalp_ignition_enabled",
        ):
            self.assertTrue(DEFAULT_CONSTRAINTS.get(key), key)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_target_points"), 10.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_sl_points"), 8.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("min_confidence"), 50.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("advisory_min_confidence"), 25.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_min_adx"), 14.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_rsi_bull"), 55.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_rsi_bear"), 45.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_ema_sep_min"), 1.0)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_min_atr"), 10.0)
        self.assertFalse(DEFAULT_CONSTRAINTS.get("scalp_htf_filter"))
        self.assertEqual(DEFAULT_CONSTRAINTS.get("scalp_windows"), [["09:25", "15:20"]])
        self.assertEqual(DEFAULT_CONSTRAINTS.get("max_open_positions"), 2)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("max_trades_per_day"), 50)
        self.assertEqual(DEFAULT_CONSTRAINTS.get("daily_max_loss"), 4000.0)
        self.assertFalse(DEFAULT_CONSTRAINTS.get("small_target_enabled"))

    def test_board_lists_every_enabled_strategy_with_valid_state(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "scalp_orb30_enabled": True,
            "scalp_h2_enabled": True,
            "scalp_dip_enabled": False,
            "scalp_drive_enabled": False,
            "scalp_pm_enabled": False,
            "scalp_vwap_enabled": False,
            "scalp_orb_enabled": False,
            "scalp_midday_box_enabled": False,
            "scalp_htf_filter": True,
            "scalp_windows": [["09:25", "15:00"]],
        }
        cands, board = evaluate_scalp_detailed(snap, constraints)
        ids = {b["strategy_id"] for b in board}
        self.assertEqual(ids, {"scalp_pullback", "scalp_breakout", "scalp_orb30", "scalp_h2", "scalp_ignition"})
        for b in board:
            self.assertIn(b["state"], {"ACTIVE", "BLOCKED", "IDLE", "FORMING"})
            self.assertIn("reason", b)
        # Every candidate must be represented on the board.
        for c in cands:
            self.assertIn(c["setup_id"], ids)

        sig = generate_signal(snap, constraints, daily_locked=False)
        self.assertIn("strategy_board", sig)
        self.assertIn("bar_complete", sig)
        self.assertEqual({b["strategy_id"] for b in sig["strategy_board"]}, ids)
        if str(sig.get("action", "")).startswith("BUY"):
            chosen = [b for b in sig["strategy_board"] if b.get("chosen")]
            self.assertEqual(len(chosen), 1)
            self.assertEqual(chosen[0]["strategy_id"], sig["setup"]["setup_id"])
            active = sig.get("active_strategy") or {}
            self.assertEqual(active.get("strategy_id"), sig["setup"]["setup_id"])

    def test_pullback_formation_exposes_progress_and_missing_stage(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        _, board = evaluate_scalp_detailed(snap, DEFAULT_CONSTRAINTS)
        pull = next(b for b in board if b["strategy_id"] == "scalp_pullback")
        fm = pull.get("formation")
        self.assertIsNotNone(fm)
        self.assertEqual(fm["setup_id"], "scalp_pullback")
        self.assertEqual(fm["total"], len(fm["stages"]))
        self.assertEqual(fm["formed"], sum(1 for st in fm["stages"] if st["ok"]))
        self.assertTrue(0 <= fm["progress"] <= 100)
        self.assertTrue(fm["missing_stage"])
        self.assertTrue(fm["missing"])
        self.assertTrue(all({"key", "label", "ok", "detail"} <= set(st) for st in fm["stages"]))
        if pull["state"] == "FORMING":
            self.assertGreater(fm["formed"], 0)
            self.assertLess(fm["formed"], fm["total"])

    def test_forming_bar_marker_is_present(self):
        snap = ReplaySession("2026-12-11", "simulator").snapshot(180)
        sig = generate_signal(snap, DEFAULT_CONSTRAINTS, daily_locked=False)
        self.assertIn("bar_complete", sig)
        self.assertIn("bar_complete", (sig.get("context") or {}).get("scalp") or {})


    def test_strategy_switch_is_detected_only_when_setup_changes(self):
        from backend.services.signals import annotate_strategy_switch

        calls = []

        class Events:
            @staticmethod
            def log_event(kind, detail):
                calls.append((kind, detail))

        from datetime import datetime
        from backend.market.calendar import IST
        today = datetime.now(IST).date().isoformat()
        prev = [{
            "id": 10, "action": "BUY_PE", "status": "ACTIVE",
            "created_at": f"{today}T10:05:00",
            "setup": {"setup_id": "scalp_breakout", "name": "9/21 Breakout"},
        }]
        same = {"action": "BUY_PE", "id": 11,
                "setup": {"setup_id": "scalp_breakout", "name": "9/21 Breakout"}}
        changed = {"action": "BUY_PE", "id": 12,
                   "setup": {"setup_id": "scalp_pullback", "name": "9/21 EMA Pullback"},
                   "warnings": []}
        with patch("backend.services.signals.list_signals", return_value=prev):
            self.assertFalse(annotate_strategy_switch(same, Events))
            self.assertTrue(annotate_strategy_switch(changed, Events))
        self.assertEqual(changed["strategy_switch_from"]["setup_id"], "scalp_breakout")
        self.assertEqual(changed["strategy_switch_from"]["name"], "9/21 Breakout")
        self.assertEqual(changed["warnings"][0], "Adaptive switch: 9/21 Breakout -> 9/21 EMA Pullback.")
        self.assertEqual(calls, [("strategy_switch", "scalp_breakout -> scalp_pullback")])

    def test_pending_confirmation_key_includes_setup_and_contract(self):
        from backend.services.autonomous import _signal_key
        a = {"action": "BUY_PE", "setup": {"setup_id": "scalp_breakout"},
             "contract": {"strike": 25900, "option_type": "PE"}}
        b = {"action": "BUY_PE", "setup": {"setup_id": "scalp_pullback"},
             "contract": {"strike": 25900, "option_type": "PE"}}
        c = {"action": "BUY_PE", "setup": {"setup_id": "scalp_breakout"},
             "contract": {"strike": 25900, "option_type": "PE"}}
        self.assertNotEqual(_signal_key(a), _signal_key(b))
        self.assertEqual(_signal_key(a), _signal_key(c))


    def test_decision_log_preserves_strategy_board_and_switch(self):
        from unittest.mock import patch
        from backend.services import paper_sessions

        captured = {}
        def fake_append(name, row):
            captured[name] = row
        sig = {
            "id": 5, "action": "BUY_PE", "confidence": 88,
            "setup": {"setup_id": "scalp_pullback", "name": "9/21 EMA Pullback",
                      "timeframe": "5m"},
            "contract": {"strike": 25850, "option_type": "PE"},
            "strategy_board": [{"strategy_id": "scalp_pullback", "state": "ACTIVE",
                                "chosen": True, "score": 88}],
            "active_strategy": {"strategy_id": "scalp_pullback"},
            "strategy_switch_from": {"setup_id": "scalp_breakout", "name": "9/21 Breakout"},
            "bar_complete": False,
        }
        with patch.object(paper_sessions, "_append", side_effect=fake_append):
            paper_sessions.log_decision(sig, "instant")
        row = captured["decisions"]
        self.assertEqual(row["strategy_board"], sig["strategy_board"])
        self.assertEqual(row["active_strategy"], sig["active_strategy"])
        self.assertEqual(row["strategy_switch_from"]["setup_id"], "scalp_breakout")
        self.assertFalse(row["bar_complete"])


    def test_sanyam_dip_reversal_uses_warmed_morning_bar(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-10-05" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-10-05 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "10:25"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_pullback_enabled": False, "scalp_breakout_enabled": False,
            "scalp_dip_enabled": True, "scalp_dip_min_drop_pct": 0.3,
            "scalp_dip_sl_points": 40, "scalp_dip_target_points": 80,
            "max_hold_minutes": 120, "max_loss_per_trade": 3000, "min_confidence": 62,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertEqual(sig["setup"]["setup_id"], "scalp_dip")
        self.assertGreaterEqual(sig["confidence"], 62)
        self.assertAlmostEqual(sig["contract"]["stop_loss"]["points"], 40, delta=3)
        self.assertEqual(sig["contract"]["target"]["points"], 80)
        board = {b["strategy_id"]: b for b in sig["strategy_board"]}
        self.assertEqual(board["scalp_dip"]["state"], "ACTIVE")
        self.assertTrue(board["scalp_dip"].get("chosen"))

    def test_sanyam_afternoon_drive_fires_after_1340(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-10-23" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-10-23 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "13:40"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_pullback_enabled": False, "scalp_breakout_enabled": False,
            "scalp_orb30_enabled": False, "scalp_h2_enabled": False,
            "scalp_dip_enabled": False, "scalp_pm_enabled": False,
            "scalp_vwap_enabled": False, "scalp_orb_enabled": False,
            "scalp_midday_box_enabled": False,
            "scalp_drive_enabled": True, "scalp_drive_min_rise_pct": 0.4,
            "scalp_drive_sl_points": 40, "scalp_drive_target_points": 80,
            "max_hold_minutes": 120, "max_loss_per_trade": 3000, "min_confidence": 62,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertEqual(sig["setup"]["setup_id"], "scalp_drive")
        self.assertGreaterEqual(sig["confidence"], 62)

    def test_readiness_is_not_blocked_by_session_bar_count_after_warmup(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-10-05" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-10-05 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "10:20"), None)
        constraints = {**DEFAULT_CONSTRAINTS, "scalp_dip_enabled": True,
                       "scalp_pullback_enabled": False, "scalp_breakout_enabled": False}
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        board = {b["strategy_id"]: b for b in sig["strategy_board"]}
        self.assertNotIn("warming up", str(board["scalp_dip"].get("reason", "")).lower())


    def test_advisory_call_is_honest_and_not_confirmed(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-10-05" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-10-05 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "10:25"), None)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_pullback_enabled": False, "scalp_breakout_enabled": False,
            "scalp_dip_enabled": True, "scalp_dip_min_drop_pct": 0.3,
            "scalp_dip_sl_points": 40, "scalp_dip_target_points": 80,
            "max_hold_minutes": 120, "max_loss_per_trade": 3000,
            "min_confidence": 99, "advisory_min_confidence": 35, "show_advisory_calls": True,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertIs(sig["confirmed"], False)
        self.assertEqual(sig["call_tier"], "advisory")
        self.assertIn(sig["confidence_level"], {"LOW", "SPECULATIVE"})
        self.assertTrue(sig["advisory_reasons"])
        self.assertTrue(sig.get("contract"))
        self.assertIn("quality_score", sig)
        self.assertIn("quality_tier", sig)
        self.assertIn("high_quality_advisory", sig)
        self.assertIn("auto_eligible", sig)
        self.assertIn("advisory_auto_eligible", sig)
        self.assertIn("auto_eligibility_reason", sig)
        self.assertGreaterEqual(sig["quality_score"], sig["confidence"])

    def test_blocked_candidate_keeps_raw_quality_and_hq_flag(self):
        from backend.quant.scalping import _make_candidate
        view = {
            "tf": "5m", "adx": 22.0, "adx_rising": True, "volume_ratio": 1.0, "atr": 24.0,
            "spot": 25987.0, "vwap": 25900.0, "vwap_source": "futures",
            "ema_gap": 23.0, "e9": 25954.0, "e21": 25931.0, "rsi": 67.0,
            "last": {"time": "13:15"}, "window": {"ok": True, "label": "All-day"},
        }
        ctx = {"checks": [{"name": "oi_bias", "ok": True, "detail": "ok"}],
               "score": 100.0, "tier": "A", "passed": 8, "total": 8, "failed": []}
        pattern = {"name": "Morning Star", "strength": 3}
        cons = {"scalp_target_points": 10, "scalp_delta_target": 0.55}
        c = _make_candidate(
            view, "bullish", "scalp_pullback", "9/21 EMA Pullback", "PULLBACK", "logic",
            "REJECTION HIGH", 25981.0, 25943.0, cons, ctx, ["RSI hook missing"], pattern, {},
        )
        self.assertEqual(c["score"], 45)
        self.assertEqual(c["raw_score"], c["quality_score"])
        self.assertGreater(c["quality_score"], 45)
        self.assertEqual(c["quality_tier"], "A")
        self.assertEqual(c["quality_passed"], 8)
        self.assertEqual(c["quality_total"], 8)
        self.assertTrue(c["high_quality"])

        ctx_low = {**ctx, "score": 70.0, "tier": "B", "passed": 6, "failed": ["adx_trend", "oi_bias"]}
        c2 = _make_candidate(
            view, "bullish", "scalp_pullback", "9/21 EMA Pullback", "PULLBACK", "logic",
            "REJECTION HIGH", 25981.0, 25943.0, cons, ctx_low, ["ADX < 14"], None, {},
        )
        self.assertEqual(c2["score"], 45)
        self.assertLess(c2["quality_score"], c["quality_score"])
        self.assertLess(c2["raw_score"], c["raw_score"])
        self.assertFalse(c2["high_quality"])

    def test_second_half_setup_finder_finds_pm_drive(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-10-23" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-10-23 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "13:40"), None)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_pullback_enabled": False, "scalp_breakout_enabled": False,
            "scalp_orb30_enabled": False, "scalp_h2_enabled": False,
            "scalp_dip_enabled": False, "scalp_drive_enabled": False,
            "scalp_vwap_enabled": False, "scalp_orb_enabled": False,
            "scalp_midday_box_enabled": False,
            "scalp_pm_enabled": True, "scalp_pm_min_move_pct": 0.4,
            "scalp_pm_sl_points": 40, "scalp_pm_target_points": 60,
            "max_hold_minutes": 90, "max_loss_per_trade": 3000, "min_confidence": 62,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertEqual(sig["setup"]["setup_id"], "scalp_pm")
        self.assertEqual(sig["setup"]["extra"]["technique"], "pm_drive")
        self.assertIs(sig["confirmed"], True)
        self.assertEqual(sig["call_tier"], "confirmed")


    def test_auto_policy_requires_quality_above_55_and_tier_a_or_b(self):
        from backend.quant.quality_policy import signal_auto_eligibility
        base = {
            "action": "BUY_CE", "confirmed": False, "call_tier": "advisory",
            "quality_score": 65, "quality_tier": "B",
            "setup": {"setup_id": "scalp_pullback"},
        }
        self.assertTrue(signal_auto_eligibility(base)[0])
        # Strictly greater than 55, not >=.
        self.assertFalse(signal_auto_eligibility({**base, "quality_score": 55})[0])
        self.assertFalse(signal_auto_eligibility({**base, "quality_score": 54})[0])
        # Only A/B tiers auto-trade: C and D are fully manual.
        for tier in ("C", "D"):
            self.assertFalse(signal_auto_eligibility({**base, "quality_score": 80, "quality_tier": tier})[0])
        for tier in ("A", "B"):
            self.assertTrue(signal_auto_eligibility({**base, "quality_tier": tier})[0])
        # Early ignition stays manual-only even above the quality floor.
        ignition = {**base, "quality_score": 90, "quality_tier": "A",
                    "setup": {"setup_id": "scalp_ignition"}}
        self.assertFalse(signal_auto_eligibility(ignition)[0])
        # Threshold is configurable via risk/constraints.
        self.assertFalse(signal_auto_eligibility(
            {**base, "quality_score": 60, "constraints": {"advisory_auto_min_quality": 60}}
        )[0])
        self.assertTrue(signal_auto_eligibility(
            {**base, "quality_score": 61, "constraints": {"advisory_auto_min_quality": 60}}
        )[0])
        # Confirmed setups also need A/B tier; D/C confirmed stay manual-only.
        confirmed = {"action": "BUY_CE", "confirmed": True, "call_tier": "confirmed",
                     "quality_score": 87, "quality_tier": "D",
                     "setup": {"setup_id": "scalp_dip"}}
        self.assertFalse(signal_auto_eligibility(confirmed)[0])
        self.assertFalse(signal_auto_eligibility({**confirmed, "quality_tier": "C"})[0])
        self.assertTrue(signal_auto_eligibility({**confirmed, "quality_score": 83, "quality_tier": "A"})[0])
        self.assertTrue(signal_auto_eligibility({**confirmed, "quality_score": 70, "quality_tier": "B"})[0])

    def test_non_qualifying_advisory_is_rejected_by_auto_entry(self):
        import asyncio
        from backend.services.autonomous import _try_entry
        res = asyncio.run(_try_entry(
            {"action": "BUY_CE", "confirmed": False, "call_tier": "advisory",
             "quality_score": 54, "quality_tier": "C",
             "setup": {"setup_id": "scalp_pullback"}}, "autonomous"
        ))
        self.assertFalse(res.get("ok"))
        self.assertIn("advisory", str(res.get("error") or "").lower())

    def test_qualifying_advisory_reaches_autonomous_paper_entry_path(self):
        import asyncio
        from unittest.mock import patch
        from backend.services.autonomous import _try_entry
        sig = {
            "action": "BUY_CE", "confirmed": False, "call_tier": "advisory",
            "quality_score": 65, "quality_tier": "B",
            "setup": {"setup_id": "scalp_pullback"},
            "constraints": {"advisory_auto_min_quality": 55},
        }
        latest = {"paper": {"mode": "autonomous"},
                  "risk": {"advisory_auto_min_quality": 55, "daily_max_loss": 4000}}
        with patch("backend.services.autonomous.get_settings", return_value=latest), \
             patch("backend.services.autonomous.daily_lock_state", return_value={"locked": False}), \
             patch("backend.services.autonomous.current_snapshot",
                   return_value={"session": {"market_open": True}}), \
             patch("backend.services.autonomous.open_signal",
                   return_value={"ok": True, "position_id": 9}) as opened:
            res = asyncio.run(_try_entry(sig, "autonomous"))
        self.assertTrue(res.get("ok"), res)
        self.assertTrue(opened.called)

    def test_live_decision_publishes_advisory_probe_but_not_unconfirmed_confirmed_probe(self):
        from backend.services import live_decision
        live_decision.set_latest(
            {"action": "BUY_CE", "confirmed": False, "call_tier": "advisory",
             "confidence": 41, "confidence_level": "SPECULATIVE"},
            "instant", persisted=False,
        )
        got = live_decision.get_latest(60)
        self.assertIsNotNone(got)
        self.assertEqual(got["signal"]["call_tier"], "advisory")
        live_decision.set_latest(
            {"action": "BUY_CE", "confirmed": True, "call_tier": "confirmed",
             "confidence": 80, "confidence_level": "HIGH"},
            "instant", persisted=False,
        )
        got2 = live_decision.get_latest(60)
        self.assertEqual(got2["signal"]["call_tier"], "advisory")


    def test_profile_change_discards_inflight_signal(self):
        from unittest.mock import patch
        from backend.services.autonomous import _profile_changed
        sig = {"constraints": {"scalp_pm_enabled": False, "scalp_pullback_enabled": True,
                               "min_confidence": 62, "show_advisory_calls": True,
                               "advisory_min_confidence": 35}}
        latest = {"scalp_pm_enabled": True, "scalp_pullback_enabled": False,
                  "min_confidence": 62, "show_advisory_calls": True,
                  "advisory_min_confidence": 35}
        with patch("backend.services.autonomous.get_settings",
                   return_value={"risk": latest}):
            self.assertTrue(_profile_changed(sig))
        with patch("backend.services.autonomous.get_settings",
                   return_value={"risk": sig["constraints"]}):
            self.assertFalse(_profile_changed(sig))


    def test_early_ignition_is_advisory_ce_and_never_confirmed(self):
        from backend.datasets.store import list_datasets
        from backend.replay.dataset_session import DatasetSession

        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-09-11" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-09-11 dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "14:06"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_pullback_enabled": False, "scalp_breakout_enabled": False,
            "scalp_pm_enabled": False, "scalp_ignition_enabled": True,
            "scalp_ignition_min_move_pct": 0.35,
            "min_confidence": 62, "show_advisory_calls": True, "advisory_min_confidence": 35,
        }
        sig = generate_signal(sess.snapshot(idx), constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_CE")
        self.assertEqual(sig["setup"]["setup_id"], "scalp_ignition")
        self.assertIs(sig["confirmed"], False)
        self.assertEqual(sig["call_tier"], "advisory")
        self.assertIn("Advisory-only early ignition", " ".join(sig["advisory_reasons"]))


    def test_auto_profile_schedule_windows(self):
        from datetime import datetime
        from backend.services.auto_profile import current_schedule
        self.assertEqual(current_schedule(datetime(2026, 12, 15, 10, 0)), "lab_best")
        self.assertEqual(current_schedule(datetime(2026, 12, 15, 12, 29)), "lab_best")
        self.assertEqual(current_schedule(datetime(2026, 12, 15, 12, 30)), "pm_finder")
        self.assertEqual(current_schedule(datetime(2026, 12, 15, 14, 0)), "pm_finder")
        self.assertIsNone(current_schedule(datetime(2026, 12, 13, 12, 30)))  # Sunday

    def test_pullback_formation_blocks_before_seven_session_bars(self):
        try:
            from backend.datasets.store import list_datasets
            from backend.replay.dataset_session import DatasetSession
        except Exception:
            self.skipTest("dataset store unavailable")
        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-12-14" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-12-14 Upstox dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "09:25"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_target_points": 20, "scalp_sl_points": 12,
            "scalp_htf_filter": True, "min_confidence": 62,
        }
        _, board = evaluate_scalp_detailed(sess.snapshot(idx), constraints)
        pull = next(b for b in board if b["strategy_id"] == "scalp_pullback")
        fm = pull.get("formation") or {}
        stage = next(st for st in fm.get("stages") or [] if st.get("key") == "session_bars")
        self.assertFalse(stage["ok"])
        self.assertIn("3/7 five-minute bars today", stage["detail"])
        self.assertLess(fm["formed"], fm["total"])

    def test_pullback_requires_cci_20_confirmation(self):
        try:
            from backend.datasets.store import list_datasets
            from backend.replay.dataset_session import DatasetSession
        except Exception:
            self.skipTest("dataset store unavailable")
        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-12-14" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-12-14 Upstox dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "12:05"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp", "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_target_points": 20, "scalp_sl_points": 12,
            "scalp_htf_filter": True, "min_confidence": 62,
        }
        snap = sess.snapshot(idx)
        sig = generate_signal(snap, constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_PE")
        self.assertIsNotNone((sig.get("context") or {}).get("scalp", {}).get("cci"))
        blocked = generate_signal(snap, {**constraints, "scalp_cci_bear_max": -9999}, daily_locked=False)
        self.assertEqual(blocked["action"], "NO_TRADE")
        pull = next(b for b in blocked["strategy_board"] if b["strategy_id"] == "scalp_pullback")
        self.assertNotIn(pull["state"], {"ACTIVE", "ADVISORY"})
        fm = pull.get("formation") or {}
        self.assertTrue(any(st.get("key") == "cci" for st in fm.get("stages") or []))

    def test_today_replay_takes_the_midday_pullback(self):
        """Regression: 14 Dec 2026 must arm the 12:05 PE pullback when the
        full Upstox session is present (the old pullback window + strict HTF
        filter blocked it). Skipped if the dataset is not imported."""
        try:
            from backend.datasets.store import list_datasets
            from backend.replay.dataset_session import DatasetSession
        except Exception:
            self.skipTest("dataset store unavailable")
        ds = next((x for x in list_datasets()
                   if str(x.get("date")) == "2026-12-14" and x.get("source") == "upstox_1m"), None)
        if not ds:
            self.skipTest("2026-12-14 Upstox dataset not imported")
        sess = DatasetSession(ds["id"])
        idx = next((i for i, b in enumerate(sess.candles) if b["time"] == "12:05"), None)
        self.assertIsNotNone(idx)
        constraints = {
            **DEFAULT_CONSTRAINTS,
            "strategy_mode": "scalp",
            "scalp_timeframe": "5m",
            "scalp_windows": [["09:25", "15:00"]],
            "scalp_target_points": 20,
            "scalp_sl_points": 12,
            "scalp_htf_filter": True,
            "min_confidence": 62,
        }
        snap = sess.snapshot(idx)
        sig = generate_signal(snap, constraints, daily_locked=False)
        self.assertEqual(sig["action"], "BUY_PE")
        self.assertEqual(sig["setup"]["setup_id"], "scalp_pullback")


if __name__ == "__main__":
    unittest.main()
