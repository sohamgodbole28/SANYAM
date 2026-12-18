"""Replay session backed by an imported past-day dataset."""

from __future__ import annotations

import math
import zlib
from datetime import date, datetime
from typing import Any

from backend.datasets.store import load_dataset
from backend.market.calendar import IST, MARKET_CLOSE, nearest_expiry
from backend.quant.pivots import aggregate_week, build_pivot_set
from backend.replay.session import CausalOptionSurface, ReplaySession, _bs, _tick, _time_to_expiry


def reprice_archived_leg(
    leg: dict[str, Any],
    snapshot_spot: float,
    spot: float,
    bar_dt: datetime,
    expiry_date: date,
    strike: float,
    option_type: str,
) -> dict[str, Any]:
    """Causally reprice an archived chain leg to the current minute's spot.

    Chain archive snapshots are captured every few minutes. Reusing the
    snapshot's premium later would be stale; repricing with the snapshot's
    delta/gamma from its captured spot preserves the observed premium level
    while making the quote point-in-time at the current bar close.
    """
    out = dict(leg or {})
    ltp = float(out.get("ltp") or 0)
    if not out or ltp <= 0:
        return out
    snap_spot = float(snapshot_spot or 0)
    spot = float(spot or 0)
    move = spot - snap_spot if snap_spot > 0 and spot > 0 else 0.0
    delta = float(out.get("delta") or 0)
    gamma = float(out.get("gamma") or 0)
    shift = delta * move + 0.5 * gamma * move * move
    new_ltp = max(0.05, round(ltp + shift, 2))
    bid = float(out.get("bid") or max(ltp - 0.05, 0.05))
    ask = float(out.get("ask") or ltp + 0.05)
    new_bid = max(0.05, round(bid + shift, 2))
    new_ask = max(new_bid + 0.05, round(ask + shift, 2))
    out["ltp"] = new_ltp
    out["bid"] = new_bid
    out["ask"] = new_ask
    out["mid"] = round((new_bid + new_ask) / 2, 2)
    out["spread_pct"] = round((new_ask - new_bid) / out["mid"] * 100, 3) if out["mid"] else 999.0
    iv = float(out.get("iv") or 0)
    if iv > 0 and spot > 0 and strike > 0:
        try:
            days = _time_to_expiry(bar_dt, expiry_date)
            _, greeks = _bs(spot, strike, iv, days, option_type)
            out["delta"] = greeks.get("delta", out.get("delta"))
            out["gamma"] = greeks.get("gamma", out.get("gamma"))
            out["theta"] = greeks.get("theta", out.get("theta"))
        except Exception:
            pass
    return out


class DatasetSession(ReplaySession):
    """A ReplaySession whose candles and (optionally) chain come from a file.

    If the file contains intraday option-chain snapshots, those real premiums
    and OI are used. If it only contains spot candles, the causal reconstructed
    option surface is used and the result is labelled as such.
    """

    def __init__(self, dataset_id: str):
        self.dataset = load_dataset(dataset_id)
        self.dataset_id = dataset_id
        self.d = date.fromisoformat(self.dataset["date"])
        self.candles = sorted(self.dataset.get("candles") or [], key=lambda c: c["t"])
        if len(self.candles) < 30:
            raise ValueError("Dataset has fewer than 30 one-minute candles.")
        prior = self.dataset.get("prior")
        if not prior:
            raise ValueError("Dataset has no prior-session H/L/C; pivot levels cannot be built. Re-import with prior high/low/close.")
        self.prior = prior
        self.pivots = build_pivot_set(prior["high"], prior["low"], prior["close"], "Previous Day")
        week = aggregate_week(self.dataset.get("prior_week") or [])
        self.week = week
        self.weekly_pivots = build_pivot_set(week["high"], week["low"], week["close"], "Previous Week") if week else None
        self.expiry_meta = self.dataset.get("expiry") or nearest_expiry(self.d)
        self.expiry_date = date.fromisoformat(str(self.expiry_meta["date"] if isinstance(self.expiry_meta, dict) else self.expiry_meta)[:10])
        self.data = {
            "date": self.dataset["date"],
            "source": "dataset",
            "source_label": f"Imported dataset · {self.dataset.get('name')}",
            "candles": self.candles,
            "prior": prior,
            "prior_week": self.dataset.get("prior_week") or [],
            "vix": self.dataset.get("vix") or 14.0,
            "vix_change_pct": self.dataset.get("vix_change_pct"),
            "scenario": "imported",
            "open": self.candles[0]["o"],
            "news": [],
            "expiry": self.expiry_meta,
            "data_note": self.dataset.get("notes") or self.dataset.get("quality", {}).get("warnings"),
        }
        self.chains: dict[int, dict[float, dict[str, Any]]] = {}
        self.surface = None
        self._archive_chain = False
        self._archive_rows: list[dict[str, Any]] = []
        # Prior-session warm-up so EMA9/21, ADX and RSI are live at 09:15.
        self.warm_candles: list[dict[str, Any]] = []
        try:
            from backend.datasets.store import list_datasets as _list_datasets
            from backend.datasets.store import load_dataset as _load_dataset
            prior = [x for x in _list_datasets() if str(x.get("date")) < self.d.isoformat()]
            if prior:
                prior.sort(key=lambda x: str(x.get("date")))
                prev = _load_dataset(prior[-1]["id"])
                self.warm_candles = sorted(prev.get("candles") or [], key=lambda c: c["t"])[-800:]
        except Exception:
            self.warm_candles = []
        self._intraday = bool(self.dataset.get("option_intraday"))
        self._snapshot_meta: dict[str, Any] = {}
        if not self._intraday:
            try:
                from backend.market.chain_archive import load_day
                rows = load_day(self.d)
                if len(rows) >= 2:
                    self._archive_rows = rows
                    self._archive_chain = True
                    exp = rows[-1].get("expiry")
                    if exp:
                        if isinstance(self.expiry_meta, dict):
                            self.expiry_meta = {**self.expiry_meta, "date": str(exp)[:10]}
                        else:
                            self.expiry_meta = str(exp)[:10]
                        try:
                            self.expiry_date = date.fromisoformat(str(exp)[:10])
                        except Exception:
                            pass
            except Exception:
                self._archive_rows = []
        if self._intraday:
            self._build_intraday_chains(self.dataset.get("option_rows") or [])
        elif self._archive_chain:
            self._build_archive_chains()
            self._intraday = True
        if not self._intraday and not self._archive_chain:
            self.surface = CausalOptionSurface(
                self.d, self.expiry_date, self.data["vix"],
                (self.pivots or {}).get("fib") or {"P": self.candles[0]["o"]},
                seed=self.d.toordinal() + (zlib.crc32(dataset_id.encode("utf-8")) % 10_000),
            )
            for i, bar in enumerate(self.candles):
                self.chains[i] = self.surface.evolve(i, bar, self.candles)

    # ------------------------------------------------------------------
    # archived chain
    # ------------------------------------------------------------------
    def _build_archive_chains(self) -> None:
        points: list[tuple[int, dict[str, Any]]] = []
        for row in self._archive_rows:
            try:
                dt = datetime.fromisoformat(str(row["ts"]))
                if dt.tzinfo is None:
                    dt = IST.localize(dt)
                points.append((int(dt.timestamp()), row))
            except Exception:
                continue
        points.sort(key=lambda x: x[0])
        state: dict[float, dict[str, Any]] = {}
        snapshot_spot = 0.0
        ptr = 0
        for i, bar in enumerate(self.candles):
            while ptr < len(points) and points[ptr][0] <= int(bar["t"]):
                record = points[ptr][1]
                snapshot_spot = float(record.get("spot") or 0)
                state = {}
                for row in record.get("strikes") or []:
                    strike = float(row.get("strike") or 0)
                    if strike <= 0:
                        continue
                    state[strike] = {
                        "strike": strike,
                        "ce": dict(row.get("ce") or {}),
                        "pe": dict(row.get("pe") or {}),
                    }
                ptr += 1
            if not state:
                self.chains[i] = {}
                continue
            spot = float(bar["c"])
            bar_dt = datetime.fromtimestamp(bar["t"], IST)
            repriced: dict[float, dict[str, Any]] = {}
            for strike, row in state.items():
                repriced[strike] = {
                    "strike": strike,
                    "ce": reprice_archived_leg(
                        row.get("ce") or {}, snapshot_spot, spot, bar_dt,
                        self.expiry_date, strike, "CE",
                    ),
                    "pe": reprice_archived_leg(
                        row.get("pe") or {}, snapshot_spot, spot, bar_dt,
                        self.expiry_date, strike, "PE",
                    ),
                }
            self.chains[i] = repriced
        self._snapshot_meta = {
            "snapshots": len(points),
            "first": datetime.fromtimestamp(points[0][0], IST).isoformat() if points else None,
            "last": datetime.fromtimestamp(points[-1][0], IST).isoformat() if points else None,
            "source": "chain_archive",
        }

    # ------------------------------------------------------------------
    # intraday chain
    # ------------------------------------------------------------------
    def _build_intraday_chains(self, rows: list[dict[str, Any]]) -> None:
        snaps: dict[int, dict[float, dict[str, dict[str, Any]]]] = {}
        for row in rows:
            if not row.get("ts"):
                continue
            try:
                ts = datetime.fromisoformat(row["ts"])
                if ts.tzinfo is None:
                    ts = IST.localize(ts)
                ts = ts.astimezone(IST).replace(second=0, microsecond=0)
                key = int(ts.timestamp())
                strike = float(row["strike"])
                opt = row["option_type"].lower()
                snaps.setdefault(key, {}).setdefault(strike, {})[opt] = row
            except Exception:
                continue
        if len(snaps) < 2:
            self._intraday = False
            return
        sorted_times = sorted(snaps)
        start_oi: dict[tuple[float, str], int] = {}
        start_px: dict[tuple[float, str], float] = {}
        state: dict[float, dict[str, dict[str, Any]]] = {}
        # Walk candles and advance to the latest snapshot at or before each minute.
        ptr = 0
        for i, bar in enumerate(self.candles):
            while ptr < len(sorted_times) and sorted_times[ptr] <= int(bar["t"]):
                ts_key = sorted_times[ptr]
                for strike, legs in snaps[ts_key].items():
                    target = state.setdefault(strike, {"strike": strike})
                    target["strike"] = strike
                    for opt, row in legs.items():
                        key = (strike, opt)
                        if key not in start_oi:
                            start_oi[key] = int(row.get("oi") or 0)
                            start_px[key] = float(row.get("ltp") or 0)
                        prev = target.get(opt)
                        oi = int(row.get("oi") or 0)
                        start = start_oi[key]
                        chg = int(row.get("chg_oi") or 0)
                        if not chg:
                            chg = oi - start
                        else:
                            # A supplied day-change still gives a day-start OI.
                            start = max(oi - chg, 0)
                            start_oi[key] = start
                        ltp = float(row.get("ltp") or (prev or {}).get("ltp") or 0)
                        if ltp <= 0:
                            ltp = float((prev or {}).get("ltp") or 0)
                        bid = float(row.get("bid") or max(ltp - 0.05, 0.05))
                        ask = float(row.get("ask") or ltp + 0.05)
                        mid = (bid + ask) / 2 if bid and ask else ltp
                        spread_pct = (ask - bid) / mid * 100 if mid else 999
                        iv = float(row.get("iv") or (prev or {}).get("iv") or 0)
                        dpx = start_px.get(key) or ltp
                        try:
                            delta, gamma, theta = _greeks(bar["c"], strike, iv, self.expiry_date, opt, datetime.fromtimestamp(bar["t"], IST))
                        except Exception:
                            delta = gamma = theta = 0.0
                        target[opt] = {
                            "oi": oi,
                            "chg_oi": chg,
                            "prev_oi": int(max(start, 0)),
                            "ltp": round(ltp, 2),
                            "iv": round(iv, 2),
                            "volume": int(row.get("volume") or 0),
                            "bid": round(bid, 2),
                            "ask": round(ask, 2),
                            "mid": round(mid, 2),
                            "spread_pct": round(spread_pct, 3),
                            "bid_qty": int((prev or {}).get("bid_qty") or 1000),
                            "ask_qty": int((prev or {}).get("ask_qty") or 1000),
                            "change_pct": round((ltp - dpx) / dpx * 100, 2) if dpx else 0.0,
                            "delta": delta, "gamma": gamma, "theta": theta,
                        }
                ptr += 1
            # If no snapshot has occurred yet, leave the chain empty (no lookahead).
            if state:
                self.chains[i] = {
                    strike: {"strike": strike, **{k: dict(v) for k, v in legs.items() if isinstance(v, dict)}}
                    for strike, legs in state.items()
                }
            else:
                self.chains[i] = {}
        self._snapshot_meta = {
            "snapshots": len(sorted_times),
            "first": datetime.fromtimestamp(sorted_times[0], IST).isoformat(),
            "last": datetime.fromtimestamp(sorted_times[-1], IST).isoformat(),
        }

    def raw_chain(self, i: int) -> dict[str, Any]:
        if not self._intraday:
            return super().raw_chain(i)
        i = max(0, min(i, len(self.candles) - 1))
        spot = float(self.candles[i]["c"])
        return {
            "expiry": str(self.expiry_meta.get("date") if isinstance(self.expiry_meta, dict) else self.expiry_meta),
            "expiries": [str(self.expiry_meta.get("date") if isinstance(self.expiry_meta, dict) else self.expiry_meta)],
            "spot": spot,
            "strikes": [self.chains[i][s] for s in sorted(self.chains[i])],
            "source": "dataset",
            "dataset_id": self.dataset_id,
        }

    def option_bar(self, i: int, strike: float, option_type: str) -> dict[str, Any] | None:
        if not self._intraday:
            return super().option_bar(i, strike, option_type)
        i = max(0, min(i, len(self.candles) - 1))
        row = self.chains[i].get(float(strike)) or {}
        leg = row.get(option_type.lower())
        if not leg:
            return None
        bar = self.candles[i]
        close_px = float(bar["c"])
        ltp = float(leg["ltp"])
        delta = float(leg.get("delta") or 0)
        gamma = float(leg.get("gamma") or 0)
        def px(spot: float) -> float:
            move = spot - close_px
            return max(0.05, ltp + delta * move + 0.5 * gamma * move * move)
        prices = {k: px(float(bar[k])) for k in ("o", "h", "l", "c")}
        return {
            "t": bar["t"],
            "o": round(prices["o"], 2),
            "h": round(max(prices.values()), 2),
            "l": round(min(prices.values()), 2),
            "c": round(prices["c"], 2),
        }

    def snapshot(self, i: int) -> dict[str, Any]:
        snap = super().snapshot(i)
        meta = snap.setdefault("meta", {})
        meta["source"] = "dataset"
        meta["source_label"] = f"Imported dataset · {self.dataset.get('name')}"
        meta["simulated"] = True
        meta["dataset_id"] = self.dataset_id
        meta["data_note"] = self.data.get("data_note")
        meta["replay"]["option_surface"] = (
            "archived_chain" if self._archive_chain else
            "real_intraday_chain" if self._intraday else "causal_reconstructed"
        )
        meta["replay"]["dataset_snapshots"] = self._snapshot_meta
        feed = meta.setdefault("feed_health", {})
        feed.update({
            "feed_label": "DATASET · PIT",
            "reason": "Imported past-day data; only rows at/before this minute are used.",
        })
        snap["warnings"] = list(snap.get("warnings") or []) + [
            {"level": "warn", "text": f"Imported dataset: {self.dataset.get('name')} ({'archived real option chain' if self._archive_chain else 'real intraday option chain' if self._intraday else 'reconstructed options'})."}
        ]
        return snap


def _greeks(spot: float, strike: float, iv: float, expiry: date, opt: str, bar_dt: datetime) -> tuple[float, float, float]:
    if iv <= 0:
        iv = 14.0
    _, g = _bs(spot, strike, iv, _time_to_expiry(bar_dt, expiry), opt)
    return float(g.get("delta") or 0), float(g.get("gamma") or 0), float(g.get("theta") or 0)
