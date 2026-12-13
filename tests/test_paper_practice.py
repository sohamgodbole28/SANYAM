"""Tests for the paper broker and causal replay (no lookahead)."""

from __future__ import annotations

import unittest
from datetime import date, datetime

from backend.paper.broker import PaperBroker, leg_charges
from backend.replay.practice import run_practice
from backend.replay.session import ReplaySession
from backend.market.calendar import IST


class PaperBrokerTest(unittest.TestCase):
    def setUp(self):
        self.broker = PaperBroker(":memory:", book="test", starting_cash=100000, slippage_ticks=1)
        self.quote = {"bid": 99.95, "ask": 100.05, "ltp": 100.0, "mid": 100.0, "spread_pct": 0.1}
        self.now = "2026-12-11T10:00:00+05:30"

    def test_buy_fill_and_cash(self):
        res = self.broker.place_order(
            side="BUY", qty=65, quote=self.quote, now=self.now,
            strike=26000, option_type="CE", expiry="2026-12-15",
            sl=88.0, tp=120.0, tag="test",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "FILLED")
        self.assertEqual(res["fill_price"], 100.10)
        pos = self.broker.positions()[0]
        self.assertEqual(pos["qty"], 65)
        self.assertEqual(pos["lots"], 1)
        acct = self.broker.account()
        self.assertLess(acct["cash"], 100000)
        self.assertGreater(acct["deployed_premium"], 6500)

    def test_reject_bad_lot(self):
        res = self.broker.place_order(side="BUY", qty=10, quote=self.quote, now=self.now,
                                      strike=26000, option_type="CE")
        self.assertFalse(res["ok"])
        self.assertIn("multiple of the Nifty lot", res["error"])

    def test_no_naked_short(self):
        res = self.broker.place_order(side="SELL", qty=65, quote=self.quote, now=self.now,
                                      strike=26000, option_type="CE")
        self.assertFalse(res["ok"])
        self.assertIn("no open long position", res["error"])

    def test_close_realizes_net_of_both_legs(self):
        self.broker.place_order(side="BUY", qty=65, quote=self.quote, now=self.now,
                                strike=26000, option_type="CE", sl=88, tp=120)
        pos = self.broker.positions()[0]
        up = {"bid": 109.95, "ask": 110.05, "ltp": 110.0, "mid": 110.0, "spread_pct": 0.1}
        res = self.broker.close_position(int(pos["id"]), up, "2026-12-11T10:05:00+05:30", "TARGET")
        self.assertTrue(res["ok"])
        closed = self.broker.get_position(int(pos["id"]))
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["exit_reason"], "TARGET")
        expected = (109.90 - 100.10) * 65 - closed["entry_charges"] - closed["exit_charges"]
        self.assertAlmostEqual(closed["realized_pnl"], expected, places=1)
        self.assertGreater(closed["realized_pnl"], 0)

    def test_cash_cannot_go_negative(self):
        res = self.broker.place_order(side="BUY", qty=1755, quote={"bid": 999, "ask": 1000, "ltp": 999}, now=self.now,
                                      strike=26000, option_type="CE")
        self.assertFalse(res["ok"])
        self.assertIn("insufficient paper cash", res["error"])


class CausalReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = ReplaySession("2026-12-11", "simulator")

    def test_snapshot_has_only_past_candles(self):
        i = 120
        snap = self.session.snapshot(i)
        self.assertEqual(snap["meta"]["replay"]["bars_visible"], i + 1)
        self.assertEqual(len(snap["candles"]["1m"]), i + 1)
        cutoff = datetime.fromisoformat(snap["meta"]["replay"]["info_cutoff"])
        last = datetime.fromtimestamp(snap["candles"]["1m"][-1]["t"], IST)
        self.assertLessEqual(last, cutoff)

    def test_day_high_low_is_past_only(self):
        early = self.session.snapshot(60)
        later = self.session.snapshot(200)
        self.assertLessEqual(early["spot"]["high"], later["spot"]["high"])
        self.assertGreaterEqual(early["spot"]["low"], later["spot"]["low"])

    def test_chain_evolves_causally(self):
        a = self.session.raw_chain(60)
        b = self.session.raw_chain(200)
        self.assertEqual(a["expiry"], b["expiry"])
        self.assertNotEqual(a["strikes"][0]["ce"]["oi"], b["strikes"][0]["ce"]["oi"])

    def test_news_not_from_future(self):
        snap = self.session.snapshot(30)  # 09:44
        for item in snap["news"]["items"]:
            self.assertLessEqual(datetime.fromisoformat(item["published"]), datetime.fromisoformat(snap["meta"]["now_ist"]))

    def test_option_bar_is_an_option_premium_range(self):
        bar = self.session.option_bar(100, 26150, "CE")
        self.assertIsNotNone(bar)
        self.assertGreater(bar["h"], bar["l"])
        self.assertGreater(bar["h"], 1)


class PracticeSmokeTest(unittest.TestCase):
    def test_one_day_practice_uses_paper_broker(self):
        cons = {"budget": 100000, "max_loss_per_trade": 3000, "daily_max_loss": 8000,
                "target_pct": 20, "sl_pct": 12, "min_confidence": 62}
        result = run_practice(days=1, source="simulator", starting_cash=100000, constraints=cons, save=False)
        self.assertEqual(result["sessions"], 1)
        self.assertIn("execution_model", result)
        self.assertIn("equity_curve", result)
        self.assertIn("metrics", result)
        self.assertEqual(result["execution_model"]["decision_bar"], "completed 5m close")
        for trade in result["trades"]:
            self.assertGreater(trade["qty"], 0)
            self.assertEqual(trade["qty"] % 65, 0)


if __name__ == "__main__":
    unittest.main()


class DatasetImportTest(unittest.TestCase):
    @staticmethod
    def _csv() -> bytes:
        import csv
        import io
        from datetime import date
        from backend.market.simulator import intraday_path
        day = intraday_path(date(2026, 12, 11), "trend")
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["time", "open", "high", "low", "close", "volume"])
        for c in day["candles"]:
            w.writerow([c["time"], c["o"], c["h"], c["l"], c["c"], c["v"]])
        return buf.getvalue().encode(), day["prior"]

    def test_parse_and_quality(self):
        from datetime import date
        from backend.datasets.store import parse_dataset
        content, prior = self._csv()
        parsed = parse_dataset(
            d=date(2026, 12, 11), name="test", content=content, filename="nifty.csv",
            prior_high=prior["high"], prior_low=prior["low"], prior_close=prior["close"], vix=13.7,
        )
        self.assertEqual(len(parsed["candles"]), 375)
        self.assertGreaterEqual(parsed["quality"]["score"], 80)
        self.assertFalse(parsed["option_intraday"])

    def test_dataset_session_and_practice(self):
        from datetime import date
        from backend.datasets.store import parse_dataset, save_dataset, delete_dataset
        from backend.replay.dataset_session import DatasetSession
        from backend.replay.practice import run_practice
        content, prior = self._csv()
        parsed = parse_dataset(
            d=date(2026, 12, 11), name="session test", content=content, filename="nifty.csv",
            prior_high=prior["high"], prior_low=prior["low"], prior_close=prior["close"], vix=13.7,
        )
        meta = save_dataset(parsed)
        try:
            sess = DatasetSession(meta["id"])
            snap = sess.snapshot(120)
            self.assertEqual(snap["meta"]["source"], "dataset")
            self.assertEqual(snap["meta"]["replay"]["option_surface"], "causal_reconstructed")
            self.assertEqual(len(snap["candles"]["1m"]), 121)
            result = run_practice(dataset_ids=[meta["id"]], starting_cash=100000, save=False)
            self.assertEqual(result["sessions"], 1)
            self.assertEqual(result["sources"], {"dataset": 1})
        finally:
            delete_dataset(meta["id"])

    def test_reject_option_only_without_spot(self):
        from datetime import date
        from backend.datasets.store import parse_dataset
        content = b"timestamp,strike,option_type,oi,ltp,iv\n09:20,26000,CE,1000,100,12\n09:25,26000,PE,900,110,13\n"
        with self.assertRaises(ValueError):
            parse_dataset(d=date(2026, 12, 11), name="options only", content=content, filename="chain.csv",
                          prior_high=26100, prior_low=25900, prior_close=26000, vix=14)

    def test_json_spot_and_option_chain(self):
        import json
        from datetime import date, datetime
        from backend.datasets.store import parse_dataset
        from backend.market.simulator import intraday_path
        from backend.market.calendar import IST
        day = intraday_path(date(2026, 12, 11), "trend")
        prior = day["prior"]
        candles = []
        options = []
        for idx in range(0, 30):
            c = day["candles"][idx]
            candles.append({"time": c["time"], "open": c["o"], "high": c["h"], "low": c["l"], "close": c["c"], "volume": c["v"]})
            if idx % 5 == 0:
                ts = datetime.fromtimestamp(c["t"], IST).isoformat()
                for strike in (26000, 26050):
                    for opt in ("CE", "PE"):
                        options.append({"ts": ts, "strike": strike, "option_type": opt, "ltp": 120,
                                        "oi": 100000, "chg_oi": 5000, "iv": 13, "bid": 119.9, "ask": 120.1, "volume": 1000})
        content = json.dumps({"candles": candles, "option_chain": options}).encode()
        parsed = parse_dataset(d=date(2026, 12, 11), name="json both", content=content, filename="both.json",
                               prior_high=prior["high"], prior_low=prior["low"], prior_close=prior["close"], vix=14)
        self.assertTrue(parsed["option_intraday"])
        self.assertGreater(len(parsed["option_rows"]), 0)
        self.assertEqual(len(parsed["candles"]), 30)
