"""Deterministic Nifty market simulator.

Purpose: the terminal must be fully testable and demonstrable outside market
hours, and every calculation must be reproducible against a known path. The
simulator builds a coherent prior session (for pivots), an intraday 1-minute
path, India VIX, and a matching option chain with OI walls.

It is ALWAYS labelled ``simulated`` in the UI. It is never mixed with live
prices: each snapshot carries a single ``source`` field.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta
from typing import Any

import pytz

from backend.market.calendar import IST, MARKET_CLOSE, MARKET_OPEN, is_trading_day, nearest_expiry, previous_trading_day
from backend.quant.optionchain import bs_greeks
from backend.quant.pivots import fibonacci_pivots

STRIKE_STEP = 50


def _ordinal(d: date) -> int:
    return d.toordinal()


def base_level(d: date) -> float:
    o = _ordinal(d)
    # Smooth multi-week wave around ~25,700 with small deterministic texture.
    return round(25_700 + 380 * math.sin(o / 23.0) + 90 * math.sin(o / 3.7), 2)


def prior_session(d: date) -> dict[str, float]:
    prev = previous_trading_day(d)
    o = _ordinal(prev)
    base = base_level(prev)
    close = round(base * (1 + 0.0012 * math.sin(o * 1.9)), 2)
    rng = 175 + (o % 85)
    high = round(close + rng * (0.52 + 0.12 * math.sin(o / 5)), 2)
    low = round(close - rng * (0.48 + 0.10 * math.cos(o / 7)), 2)
    return {"date": prev.isoformat(), "high": high, "low": low, "close": close}


def prior_week(d: date) -> list[dict[str, float]]:
    days: list[dict[str, float]] = []
    cur = d - timedelta(days=1)
    for _ in range(7):
        if is_trading_day(cur):
            p = prior_session(cur)
            days.append({"date": p["date"], "high": p["high"], "low": p["low"], "close": p["close"]})
        cur -= timedelta(days=1)
    return list(reversed(days))


def prior_month(d: date) -> dict[str, float]:
    """Deterministic previous-calendar-month OHLC proxy for the simulator."""
    first = d.replace(day=1)
    rows = []
    cur = first - timedelta(days=1)
    for _ in range(35):
        if is_trading_day(cur):
            rows.append(prior_session(cur))
        cur -= timedelta(days=1)
    if not rows:
        return {}
    return {
        "high": max(r["high"] for r in rows),
        "low": min(r["low"] for r in rows),
        "close": rows[0]["close"],
        "sessions": len(rows),
    }


def _anchor_curve(anchors: list[tuple[float, float]], n: int) -> list[float]:
    """Smooth piecewise interpolation of (progress, price) anchors."""
    out = []
    for i in range(n):
        p = i / max(n - 1, 1)
        a = anchors[0]
        b = anchors[-1]
        for j in range(len(anchors) - 1):
            if anchors[j][0] <= p <= anchors[j + 1][0]:
                a, b = anchors[j], anchors[j + 1]
                break
        span = max(b[0] - a[0], 1e-9)
        x = (p - a[0]) / span
        x = x * x * (3 - 2 * x)  # smoothstep
        out.append(a[1] + (b[1] - a[1]) * x)
    return out


def pick_scenario(d: date, requested: str = "auto") -> str:
    if requested in {"trend", "range", "rejection"}:
        return requested
    o = _ordinal(d)
    mod = o % 10
    if mod <= 4:
        return "trend"
    if mod <= 7:
        return "range"
    return "rejection"


def intraday_path(d: date, scenario: str) -> dict[str, Any]:
    prior = prior_session(d)
    piv = fibonacci_pivots(prior["high"], prior["low"], prior["close"])
    base = base_level(d)
    gap = base * (0.0011 * math.sin(_ordinal(d) / 4.3))
    open_px = round(prior["close"] + gap, 2)

    if scenario == "trend":
        anchors = [
            (0.0, open_px), (0.05, open_px - 18), (0.24, piv["P"]),
            (0.38, piv["R1"] - 8), (0.52, piv["R1"] + 12),
            (0.66, piv["R1"] - 6), (0.84, piv["R2"] - 10), (1.0, piv["R2"] + 22),
        ]
        vix_base, vix_chg = 13.4, -2.5
    elif scenario == "range":
        band = max((piv["R1"] - piv["P"]) * 0.85, 35)
        anchors = [
            (0.0, open_px), (0.10, piv["P"] + band * 0.55), (0.24, piv["P"] - band * 0.4),
            (0.38, piv["P"] + band * 0.75), (0.52, piv["P"] - band * 0.65),
            (0.66, piv["P"] + band * 0.35), (0.80, piv["P"] - band * 0.2),
            (0.92, piv["P"] + 12), (1.0, piv["P"] - 8),
        ]
        vix_base, vix_chg = 16.8, 1.2
    else:  # rejection
        anchors = [
            (0.0, open_px), (0.06, open_px + 25), (0.22, piv["P"] + 20),
            (0.40, piv["R1"] - 5), (0.56, piv["R2"] + 8), (0.63, piv["R2"] - 25),
            (0.74, piv["R1"] + 5), (0.86, piv["P"] - 15), (1.0, piv["S1"] + 30),
        ]
        vix_base, vix_chg = 15.6, 3.4

    n = 375  # 09:15 -> 15:30 inclusive of the first bar
    curve = _anchor_curve(anchors, n)
    rng = random.Random(_ordinal(d) * 97 + {"trend": 3, "range": 11, "rejection": 19}[scenario])

    prev = open_px
    noise = 0.0
    candles = []
    start_dt = IST.localize(datetime.combine(d, MARKET_OPEN))
    for i in range(n):
        # AR(1) noise, larger around the opening and the last hour
        shock = rng.gauss(0, 2.1)
        noise = noise * 0.72 + shock
        target = curve[i] + noise
        close = round(target, 2)
        o = round(prev, 2)
        wick = abs(rng.gauss(0, 2.6)) + 0.8
        high = round(max(o, close) + wick, 2)
        low = round(min(o, close) - abs(rng.gauss(0, 2.4)) - 0.7, 2)

        # U-shaped intraday volume plus event spikes.
        p = i / n
        u_shape = 1.7 - 1.15 * math.sin(math.pi * min(max(p, 0), 1))
        spike = 1.0
        if scenario == "trend" and 0.22 < p < 0.32:
            spike = 1.9
        if scenario == "rejection" and 0.53 < p < 0.64:
            spike = 2.3
        vol = int(rng.uniform(42_000, 96_000) * max(u_shape, 0.45) * spike)

        t = int((start_dt + timedelta(minutes=i)).timestamp())
        candles.append({
            "t": t,
            "time": (start_dt + timedelta(minutes=i)).strftime("%H:%M"),
            "o": o, "h": high, "l": low, "c": close, "v": vol,
        })
        prev = close

    vix = round(vix_base + rng.uniform(-0.5, 0.5), 2)
    return {
        "scenario": scenario,
        "open": open_px,
        "candles": candles,
        "prior": prior,
        "pivots": piv,
        "vix": vix,
        "vix_change_pct": vix_chg,
        "day_high": max(c["h"] for c in candles),
        "day_low": min(c["l"] for c in candles),
        "close": candles[-1]["c"],
    }


def _mins(dt: datetime) -> int:
    return dt.hour * 60 + dt.minute


def candles_until(day: dict[str, Any], now: datetime) -> list[dict]:
    """Slice the deterministic path at the current IST minute (or full day)."""
    candles = day["candles"]
    start = MARKET_OPEN.hour * 60 + MARKET_OPEN.minute
    end = MARKET_CLOSE.hour * 60 + MARKET_CLOSE.minute
    m = _mins(now)
    if m <= start:
        return candles[:1]
    if m >= end:
        return candles
    idx = min(len(candles), m - start + 1)
    return candles[:idx]


def make_option_chain(
    spot: float,
    d: date,
    scenario: str,
    vix: float,
    day_open: float,
    pivots: dict[str, float],
    atm: float | None = None,
) -> dict[str, Any]:
    atm = atm or round(spot / STRIKE_STEP) * STRIKE_STEP
    exp = nearest_expiry(d)
    exp_date = datetime.fromisoformat(exp["date"]).date()
    days = max((exp_date - d).days + 1, 1)
    rng = random.Random(_ordinal(d) * 131 + {"trend": 5, "range": 13, "rejection": 23}[scenario])
    spot_move = spot - day_open

    # Defence strikes are anchored to the pivot map and rounded to the grid.
    r2_strike = round(pivots["R2"] / STRIKE_STEP) * STRIKE_STEP
    r1_strike = round(pivots["R1"] / STRIKE_STEP) * STRIKE_STEP
    s1_strike = round(pivots["S1"] / STRIKE_STEP) * STRIKE_STEP
    s2_strike = round(pivots["S2"] / STRIKE_STEP) * STRIKE_STEP
    p_strike = round(pivots["P"] / STRIKE_STEP) * STRIKE_STEP

    strikes = []
    iv_base = max(10.5, vix * 0.82)
    for offset in range(-10, 11):
        strike = atm + offset * STRIKE_STEP
        moneyness = (strike - spot) / spot

        # Volatility smile + fear skew.
        smile = (abs(moneyness) ** 0.7) * 95
        put_skew = max(-moneyness, 0) * 220
        call_skew = max(moneyness, 0) * 80
        iv_ce = round(iv_base + smile + call_skew + rng.uniform(-0.25, 0.25), 2)
        iv_pe = round(iv_base + smile + put_skew + rng.uniform(-0.25, 0.25), 2)

        def oi_profile(is_call: bool) -> tuple[int, int]:
            base_oi = 110_000 + int(rng.uniform(-25_000, 35_000))
            wall = 0.0
            chg = 0.0
            if is_call:
                is_wall_strike = strike in (r2_strike, r1_strike, p_strike + STRIKE_STEP)
                wall = 640_000 if strike == r2_strike else 380_000 if strike == r1_strike else 120_000
                if scenario == "trend":
                    # Call writers unwinding above spot as price grinds up.
                    chg = -int(90_000 * max(0, (spot - strike) / 250 + 0.4)) if strike >= p_strike else -25_000
                elif scenario == "rejection":
                    chg = int(210_000 if strike == r2_strike else 55_000) if strike >= r1_strike - STRIKE_STEP else -20_000
                else:
                    chg = int(rng.uniform(-30_000, 70_000)) if strike >= p_strike else int(rng.uniform(-50_000, 25_000))
            else:
                is_wall_strike = strike in (s1_strike, s2_strike, p_strike - STRIKE_STEP)
                wall = 620_000 if strike == s1_strike else 360_000 if strike == s2_strike else 110_000
                if scenario == "trend":
                    chg = int(190_000 if strike <= p_strike else 70_000) if strike <= p_strike + STRIKE_STEP else -int(60_000 * max(0, (strike - spot) / 250))
                elif scenario == "rejection":
                    chg = int(rng.uniform(20_000, 90_000)) if strike <= p_strike else -int(rng.uniform(30_000, 80_000))
                else:
                    chg = int(rng.uniform(-40_000, 60_000)) if strike <= p_strike else int(rng.uniform(-40_000, 30_000))
            oi = base_oi + int(wall * (0.35 if not is_wall_strike else 1.0))
            return oi, chg

        ce_oi, ce_chg = oi_profile(True)
        pe_oi, pe_chg = oi_profile(False)

        def leg(option_type: str, iv: float, oi: int, chg_oi: int) -> dict[str, Any]:
            g = bs_greeks(spot, strike, iv, days, option_type)
            intrinsic = max(spot - strike, 0) if option_type == "CE" else max(strike - spot, 0)
            time_value = spot * iv / 100 * math.sqrt(days / 365) * 0.42
            ltp = max(intrinsic + time_value * math.exp(-abs(spot - strike) / 380), 2.5)
            # Liquidity: tighter ATM, wider wings.
            spread_pct = 0.16 + abs(offset) * 0.055 + rng.uniform(0.02, 0.12)
            spread = max(0.05, ltp * spread_pct / 100)
            bid = round(max(ltp - spread / 2, 0.05), 2)
            ask = round(ltp + spread / 2, 2)
            mid = round((bid + ask) / 2, 2)
            price_chg_pct = g["delta"] * spot_move / max(ltp, 1) * 100
            price_chg_pct += rng.uniform(-3, 3)
            return {
                "oi": int(oi), "chg_oi": int(chg_oi), "prev_oi": int(max(oi - chg_oi, 0)),
                "ltp": round(ltp, 2), "iv": iv, "volume": int(rng.uniform(90_000, 1_900_000) / (1 + abs(offset) * 0.25)),
                "bid": bid, "ask": ask, "mid": mid,
                "spread_pct": round((ask - bid) / mid * 100, 3) if mid else 999,
                "bid_qty": int(rng.uniform(1_200, 24_000)), "ask_qty": int(rng.uniform(1_200, 24_000)),
                "change_pct": round(price_chg_pct, 2),
                "delta": g["delta"], "gamma": g["gamma"], "theta": g["theta"],
            }

        strikes.append({
            "strike": strike,
            "ce": leg("CE", iv_ce, ce_oi, ce_chg),
            "pe": leg("PE", iv_pe, pe_oi, pe_chg),
        })

    return {
        "expiry": exp["date"],
        "expiries": [e["date"] for e in __import__("backend.market.calendar", fromlist=["nifty_expiries"]).nifty_expiries(d, 5)],
        "spot": round(spot, 2),
        "strikes": strikes,
        "source": "simulated",
    }


def sim_news(d: date, scenario: str, spot: float, prev_close: float) -> list[dict[str, Any]]:
    chg = (spot - prev_close) / prev_close * 100
    tone = "positive" if chg > 0.2 else "negative" if chg < -0.2 else "neutral"
    rng = random.Random(_ordinal(d) * 7 + 1)
    items = [
        {
            "title": f"Nifty trades {'higher' if chg >= 0 else 'lower'} at {spot:,.2f}; India VIX {'cools' if scenario != 'rejection' else 'ticks up'}",
            "source": "Market Wire (sim)", "sentiment": tone, "category": "index",
            "published": f"{d.isoformat()}T10:05:00+05:30", "impact": "medium",
        },
        {
            "title": f"FIIs net {'buyers' if tone != 'negative' else 'sellers'} in index futures; DII flows steady",
            "source": "Exchange Data (sim)", "sentiment": tone, "category": "flows",
            "published": f"{d.isoformat()}T09:50:00+05:30", "impact": "medium",
        },
        {
            "title": "HDFC Bank, Reliance, ICICI Bank lead index contribution; IT pack mixed",
            "source": "Sector Desk (sim)", "sentiment": "neutral", "category": "constituents",
            "published": f"{d.isoformat()}T10:20:00+05:30", "impact": "low",
        },
        {
            "title": "RBI liquidity operations on watch; no policy announcement scheduled today",
            "source": "Macro Desk (sim)", "sentiment": "neutral", "category": "macro",
            "published": f"{d.isoformat()}T08:30:00+05:30", "impact": "low",
        },
        {
            "title": f"Options desk: {'put writers active below pivot' if scenario == 'trend' else 'call wall defended at R2' if scenario == 'rejection' else 'premium sellers dominate range'}",
            "source": "Derivatives Desk (sim)", "sentiment": tone, "category": "derivatives",
            "published": f"{d.isoformat()}T10:35:00+05:30", "impact": "medium",
        },
        {
            "title": "Global cues: GIFT Nifty indicates a mildly positive open; US futures flat",
            "source": "Global Desk (sim)", "sentiment": "positive", "category": "global",
            "published": f"{d.isoformat()}T08:05:00+05:30", "impact": "low",
        },
    ]
    rng.shuffle(items[2:5])
    return items


def simulated_state(now: datetime | None = None, scenario: str = "auto", sim_time: str | None = None) -> dict[str, Any]:
    now = now or datetime.now(IST)
    d = now.date()
    if not is_trading_day(d):
        # Show the most recent completed session rather than an empty weekend.
        d = previous_trading_day(d)
        now = IST.localize(datetime.combine(d, time(15, 30)))
    if sim_time:
        try:
            hh, mm = [int(x) for x in str(sim_time).split(":")[:2]]
            hh = min(max(hh, 9), 15)
            mm = min(max(mm, 15 if hh == 9 else 0), 59 if hh < 15 else 30)
            now = IST.localize(datetime.combine(d, time(hh, mm)))
        except Exception:
            pass
    chosen = pick_scenario(d, scenario)
    day = intraday_path(d, chosen)
    candles = candles_until(day, now)
    spot = candles[-1]["c"]
    # deterministic sub-minute jitter so the demo terminal visibly ticks
    jitter = math.sin(datetime.now(IST).second / 9.0) * 0.6
    if now.time() < time(15, 30):
        spot = round(spot + jitter, 2)
        candles = [dict(c) for c in candles]
        candles[-1]["c"] = spot
        candles[-1]["h"] = max(candles[-1]["h"], spot)
        candles[-1]["l"] = min(candles[-1]["l"], spot)
    chain = make_option_chain(spot, d, chosen, day["vix"], day["open"], day["pivots"])
    expiry = nearest_expiry(d)
    bias_days = 30 + (d.toordinal() % 20)
    fut = round(spot + max(4, (bias_days - 5) * 0.55), 2)

    return {
        "source": "simulated",
        "source_label": f"Simulated ({chosen})",
        "scenario": chosen,
        "trading_date": d.isoformat(),
        "now_ist": now.isoformat(),
        "spot": spot,
        "spot_change": round(spot - day["open"], 2),
        "spot_change_pct": round((spot - day["open"]) / day["open"] * 100, 2),
        "prev_close": day["prior"]["close"],
        "futures": fut,
        "futures_change_pct": round((fut - day["prior"]["close"]) / day["prior"]["close"] * 100, 2),
        "vix": day["vix"],
        "vix_change_pct": day["vix_change_pct"],
        "day_open": day["open"],
        "day_high": day["day_high"],
        "day_low": day["day_low"],
        "candles_1m": candles,
        "prior_session": day["prior"],
        "prior_week": prior_week(d),
        "prior_month": prior_month(d),
        "option_chain": chain,
        "expiry": expiry,
        "news": sim_news(d, chosen, spot, day["prior"]["close"]),
        "timestamps": {
            "spot": now.timestamp(),
            "option_chain": now.timestamp(),
            "news": now.timestamp(),
        },
    }
