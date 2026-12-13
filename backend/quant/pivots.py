"""Fibonacci pivot, classic pivot, CPR and Camarilla level math.

Formula (as specified for the signal engine):

    P  = (H + L + C) / 3
    R  = H - L
    R1 = P + 0.382R      S1 = P - 0.382R
    R2 = P + 0.618R      S2 = P - 0.618R
    R3 = P + 1.000R      S3 = P - 1.000R

Weekly levels use the same formula on the prior week's aggregated high/low/
close. Camarilla and CPR are provided as overlay comparisons for the UI.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def _r(x: float) -> float:
    return round(float(x), 2)


def fibonacci_pivots(high: float, low: float, close: float) -> dict[str, float]:
    p = (high + low + close) / 3.0
    rng = high - low
    return {
        "P": _r(p),
        "R1": _r(p + 0.382 * rng),
        "R2": _r(p + 0.618 * rng),
        "R3": _r(p + 1.000 * rng),
        "S1": _r(p - 0.382 * rng),
        "S2": _r(p - 0.618 * rng),
        "S3": _r(p - 1.000 * rng),
        "range": _r(rng),
    }


def classic_pivots(high: float, low: float, close: float) -> dict[str, float]:
    p = (high + low + close) / 3.0
    rng = high - low
    return {
        "P": _r(p),
        "R1": _r(2 * p - low),
        "R2": _r(p + rng),
        "R3": _r(high + 2 * (p - low)),
        "S1": _r(2 * p - high),
        "S2": _r(p - rng),
        "S3": _r(low - 2 * (high - p)),
    }


def camarilla(high: float, low: float, close: float) -> dict[str, float]:
    rng = high - low
    return {
        "H4": _r(close + rng * 1.1 / 2),
        "H3": _r(close + rng * 1.1 / 4),
        "H2": _r(close + rng * 1.1 / 6),
        "H1": _r(close + rng * 1.1 / 12),
        "L1": _r(close - rng * 1.1 / 12),
        "L2": _r(close - rng * 1.1 / 6),
        "L3": _r(close - rng * 1.1 / 4),
        "L4": _r(close - rng * 1.1 / 2),
    }


def cpr(high: float, low: float, close: float) -> dict[str, float]:
    pivot = (high + low + close) / 3.0
    bc = (high + low) / 2.0
    tc = 2 * pivot - bc
    width = abs(tc - bc)
    return {
        "pivot": _r(pivot),
        "bc": _r(min(bc, tc)),
        "tc": _r(max(bc, tc)),
        "width": _r(width),
        "narrow": bool(width <= (high - low) * 0.25),
    }


def build_pivot_set(high: float, low: float, close: float, label: str) -> dict[str, Any]:
    h, l, c = float(high), float(low), float(close)
    return {
        "label": label,
        "source_ohlc": {"high": _r(h), "low": _r(l), "close": _r(c)},
        "fib": fibonacci_pivots(h, l, c),
        "classic": classic_pivots(h, l, c),
        "camarilla": camarilla(h, l, c),
        "cpr": cpr(h, l, c),
        "levels": sorted(
            [
                {"name": "S3", "price": _r(fibonacci_pivots(h, l, c)["S3"]), "kind": "support"},
                {"name": "S2", "price": _r(fibonacci_pivots(h, l, c)["S2"]), "kind": "support"},
                {"name": "S1", "price": _r(fibonacci_pivots(h, l, c)["S1"]), "kind": "support"},
                {"name": "P", "price": _r(fibonacci_pivots(h, l, c)["P"]), "kind": "pivot"},
                {"name": "R1", "price": _r(fibonacci_pivots(h, l, c)["R1"]), "kind": "resistance"},
                {"name": "R2", "price": _r(fibonacci_pivots(h, l, c)["R2"]), "kind": "resistance"},
                {"name": "R3", "price": _r(fibonacci_pivots(h, l, c)["R3"]), "kind": "resistance"},
            ],
            key=lambda x: x["price"],
        ),
    }


def aggregate_week(days: list[dict[str, float]]) -> dict[str, float] | None:
    """Aggregate daily OHLC dicts (high/low/close) into a weekly OHLC."""
    if not days:
        return None
    return {
        "high": max(float(d["high"]) for d in days),
        "low": min(float(d["low"]) for d in days),
        "close": float(days[-1]["close"]),
    }


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def nearest_level(price: float, levels: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not levels:
        return None
    best = min(levels, key=lambda lv: abs(float(lv["price"]) - price))
    dist = abs(float(best["price"]) - price)
    return {
        **best,
        "distance_points": _r(dist),
        "distance_pct": _r(dist / price * 100) if price else None,
    }


def levels_in_band(price: float, levels: list[dict[str, Any]], band_points: float) -> list[dict[str, Any]]:
    return [
        {**lv, "distance_points": _r(abs(float(lv["price"]) - price))}
        for lv in levels
        if abs(float(lv["price"]) - price) <= band_points
    ]


def target_ladder(direction: str, entry_spot: float, levels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Next levels in the trade direction, closest first."""
    if direction == "bullish":
        candidates = [lv for lv in levels if float(lv["price"]) > entry_spot + 1]
        candidates.sort(key=lambda lv: float(lv["price"]))
    elif direction == "bearish":
        candidates = [lv for lv in levels if float(lv["price"]) < entry_spot - 1]
        candidates.sort(key=lambda lv: float(lv["price"]), reverse=True)
    else:
        candidates = []
    return candidates[:3]
