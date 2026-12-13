#!/usr/bin/env python3
"""Reproducible strategy lab for NiftySignal.

Runs the deterministic engine + PaperBroker over either imported real sessions
or synthetic sessions, for a fixed set of profiles. No network calls, no AI
calls, no real orders.

Examples:
    NIFTY_SIM=1 python scripts/strategy_lab.py --real
    NIFTY_SIM=1 python scripts/strategy_lab.py --synthetic-days 60
    NIFTY_SIM=1 python scripts/strategy_lab.py --real --save-max-profit
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.datasets.store import list_datasets
from backend.replay.practice import run_practice

BASE = {
    "budget": 100_000,
    "max_loss_per_trade": 3_000,
    "daily_max_loss": 8_000,
    "target_pct": 20,
    "sl_pct": 12,
    "min_confidence": 62,
    "proximity_points": 20,
    "max_spread_pct": 1.5,
    "min_premium": 55,
    "max_lots": 20,
    "allow_opening_range": False,
    "mode": "paper",
}

PROFILES = {
    "baseline": {},
    "balanced": {"context_mode": True, "min_confluence": 8},
    "loss_control": {"context_mode": True, "min_confluence": 8, "sl_pct": 10, "target_pct": 22},
    "max_profit": {"context_mode": True, "min_confluence": 8, "sl_pct": 10, "target_pct": 25},
}


def _run(name: str, patch: dict, *, dataset_ids=None, days=10, save=False) -> dict:
    started = time.time()
    result = run_practice(
        days=days,
        source="dataset" if dataset_ids else "simulator",
        starting_cash=100_000,
        constraints={**BASE, **patch},
        save=save,
        dataset_ids=dataset_ids,
    )
    m = result["metrics"]
    print(
        f"{name:14} {time.time() - started:5.1f}s  "
        f"tr={m['trades']:2}  win={str(m['win_rate']):>6}  "
        f"pnl={m['net_pnl']:10.2f}  pf={str(m['profit_factor']):>5}  "
        f"dd={m['max_drawdown']['amount']:9.2f}  avgR={m['avg_r']}  "
        f"fees={m['charges_paid']}"
    )
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="use all imported datasets")
    ap.add_argument("--synthetic-days", type=int, default=0, help="also run N synthetic sessions")
    ap.add_argument("--save-max-profit", action="store_true", help="save the max-profit real run for the UI")
    ap.add_argument("--json-out", default="", help="write all result metrics to this JSON file")
    args = ap.parse_args()

    out: dict[str, dict] = {}
    if args.real:
        datasets = sorted(list_datasets(), key=lambda d: d["date"])
        ids = [d["id"] for d in datasets]
        print(f"REAL imported sessions: {len(ids)} ({datasets[0]['date']} → {datasets[-1]['date']})")
        for name, patch in PROFILES.items():
            r = _run(name, patch, dataset_ids=ids, save=args.save_max_profit and name == "max_profit")
            out[f"real:{name}"] = r["metrics"]
        mp = out.get("real:max_profit")
        if mp:
            print("\nmax-profit trades")
            detail = _run("max_profit", PROFILES["max_profit"], dataset_ids=ids, save=False)
            for t in detail["trades"]:
                tier = (t.get("confluence") or {}).get("tier")
                print(
                    f"  {t['date']} {t['decision_time']} → {t['entry_time']}  "
                    f"{t['setup_name']:32} tier {tier}  conf {t['confidence']:3}  "
                    f"net {t['net_pnl']:9.2f}  {t['reason']}"
                )

    if args.synthetic_days:
        print(f"\nSYNTHETIC sessions: {args.synthetic_days}")
        for name, patch in PROFILES.items():
            r = _run(name, patch, days=args.synthetic_days)
            out[f"sim:{name}"] = r["metrics"]

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, default=str)
        print(f"\nwrote {args.json_out}")


if __name__ == "__main__":
    main()
