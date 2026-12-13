"""Candlestick pattern recognition.

Patterns are evaluated on closed candles only. Each detector returns a record
with a directional bias, a 0-3 quality strength, and the index of the candle
that completes the pattern (used for chart markers).
"""

from __future__ import annotations

from typing import Any

PATTERN_DESCRIPTIONS = {
    "Hammer": "Long lower wick rejection; buyers defended the level.",
    "Inverted Hammer": "Long upper wick after a decline; buyers probing.",
    "Shooting Star": "Long upper wick rejection; sellers capped the level.",
    "Bullish Engulfing": "Full-body bullish engulfing of the prior candle.",
    "Bearish Engulfing": "Full-body bearish engulfing of the prior candle.",
    "Morning Star": "Three-candle bullish reversal.",
    "Evening Star": "Three-candle bearish reversal.",
    "Tweezer Bottom": "Equal lows; second test held.",
    "Tweezer Top": "Equal highs; second test rejected.",
    "Bullish Pin Bar": "Wick-to-body ratio >= 2.5 with bullish close.",
    "Bearish Pin Bar": "Wick-to-body ratio >= 2.5 with bearish close.",
    "Three White Soldiers": "Three consecutive strong bullish closes.",
    "Three Black Crows": "Three consecutive strong bearish closes.",
    "Bullish Marubozu": "Full-body bullish candle; decisive control.",
    "Bearish Marubozu": "Full-body bearish candle; decisive control.",
    "Inside Bar Breakout": "Compression followed by a directional break.",
    "Inside Bar Compression": "Range contraction; breakout pending.",
    "Doji": "Indecision candle at a reference level.",
}


def _body(c: dict) -> float:
    return abs(float(c["c"]) - float(c["o"]))


def _range(c: dict) -> float:
    return max(float(c["h"]) - float(c["l"]), 1e-9)


def _upper_wick(c: dict) -> float:
    return float(c["h"]) - max(float(c["o"]), float(c["c"]))


def _lower_wick(c: dict) -> float:
    return min(float(c["o"]), float(c["c"])) - float(c["l"])


def _bull(c: dict) -> bool:
    return float(c["c"]) > float(c["o"])


def _avg_body(candles: list[dict], idx: int, n: int = 6) -> float:
    subset = candles[max(0, idx - n): idx]
    if not subset:
        return 0.0
    return sum(_body(c) for c in subset) / len(subset)


def _record(idx: int, name: str, bias: str, strength: int) -> dict[str, Any]:
    return {
        "index": idx,
        "name": name,
        "bias": bias,
        "strength": strength,
        "description": PATTERN_DESCRIPTIONS.get(name, ""),
    }


def detect_at(candles: list[dict], i: int) -> list[dict[str, Any]]:
    """Detect patterns completing at candle index ``i``."""
    if i < 0 or i >= len(candles):
        return []
    c = candles[i]
    out: list[dict[str, Any]] = []
    rng = _range(c)
    body = _body(c)
    upper, lower = _upper_wick(c), _lower_wick(c)
    avg_body = _avg_body(candles, i)
    bull = _bull(c)

    # Doji / indecision
    if body <= rng * 0.1:
        out.append(_record(i, "Doji", "neutral", 1))

    # Pin bars and hammers
    if body > 0 and max(upper, lower) / body >= 2.5:
        if lower > upper * 1.5:
            out.append(_record(i, "Bullish Pin Bar", "bullish", 2))
        elif upper > lower * 1.5:
            out.append(_record(i, "Bearish Pin Bar", "bearish", 2))

    if lower >= body * 2 and upper <= max(body * 0.8, rng * 0.15):
        strength = 3 if lower >= body * 3 else 2
        out.append(_record(i, "Hammer", "bullish", strength))
    if upper >= body * 2 and lower <= max(body * 0.8, rng * 0.15):
        strength = 3 if upper >= body * 3 else 2
        out.append(_record(i, "Shooting Star", "bearish", strength))

    # Marubozu: body >= 90% of range, meaningful size versus recent bodies
    if body >= rng * 0.9 and rng >= max(avg_body, 1e-9):
        out.append(_record(i, "Bullish Marubozu" if bull else "Bearish Marubozu",
                           "bullish" if bull else "bearish", 3))

    # Engulfing
    if i >= 1:
        p = candles[i - 1]
        pb, pc, po = _body(p), float(p["c"]), float(p["o"])
        if bull and not _bull(p) and float(c["c"]) >= po and float(c["o"]) <= pc and body >= pb * 1.05:
            out.append(_record(i, "Bullish Engulfing", "bullish", 3))
        if (not bull) and _bull(p) and float(c["c"]) <= po and float(c["o"]) >= pc and body >= pb * 1.05:
            out.append(_record(i, "Bearish Engulfing", "bearish", 3))

    # Tweezers
    if i >= 1:
        p = candles[i - 1]
        tol = max(float(c["h"]) - float(c["l"]), 1e-9) * 0.08
        if abs(float(c["l"]) - float(p["l"])) <= tol and bull and not _bull(p):
            out.append(_record(i, "Tweezer Bottom", "bullish", 2))
        if abs(float(c["h"]) - float(p["h"])) <= tol and (not bull) and _bull(p):
            out.append(_record(i, "Tweezer Top", "bearish", 2))

    # Three-candle stars
    if i >= 2:
        a, b = candles[i - 2], candles[i - 1]
        ab, bb = _body(a), _body(b)
        if _bull(a) and _body(b) <= ab * 0.45 and bull and float(c["c"]) > (float(a["o"]) + float(a["c"])) / 2:
            out.append(_record(i, "Morning Star", "bullish", 3))
        if (not _bull(a)) and _body(b) <= ab * 0.45 and (not bull) and float(c["c"]) < (float(a["o"]) + float(a["c"])) / 2:
            out.append(_record(i, "Evening Star", "bearish", 3))

    # Three soldiers / crows
    if i >= 2:
        trio = candles[i - 2:i + 1]
        if all(_bull(x) and _body(x) >= _range(x) * 0.55 for x in trio) and float(trio[0]["c"]) < float(trio[1]["c"]) < float(trio[2]["c"]):
            out.append(_record(i, "Three White Soldiers", "bullish", 3))
        if all((not _bull(x)) and _body(x) >= _range(x) * 0.55 for x in trio) and float(trio[0]["c"]) > float(trio[1]["c"]) > float(trio[2]["c"]):
            out.append(_record(i, "Three Black Crows", "bearish", 3))

    # Inside bar compression + breakout (relative to the prior inside bar)
    if i >= 2:
        inside = candles[i - 1]
        mother = candles[i - 2]
        if float(inside["h"]) <= float(mother["h"]) and float(inside["l"]) >= float(mother["l"]):
            if float(c["c"]) > float(mother["h"]):
                out.append(_record(i, "Inside Bar Breakout", "bullish", 2))
            elif float(c["c"]) < float(mother["l"]):
                out.append(_record(i, "Inside Bar Breakout", "bearish", 2))
            else:
                out.append(_record(i, "Inside Bar Compression", "neutral", 1))

    return out


def scan(candles: list[dict], lookback: int = 40) -> list[dict[str, Any]]:
    """All pattern markers in the recent window, chronological, deduplicated."""
    if not candles:
        return []
    start = max(0, len(candles) - lookback)
    out: list[dict[str, Any]] = []
    for i in range(start, len(candles)):
        out.extend(detect_at(candles, i))
    seen: set[tuple[int, str]] = set()
    unique = []
    for p in out:
        key = (p["index"], p["name"])
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def last_pattern(candles: list[dict], window: int = 2) -> dict[str, Any] | None:
    """Highest-strength pattern completing in the last ``window`` candles."""
    best: dict[str, Any] | None = None
    for i in range(max(0, len(candles) - window), len(candles)):
        for p in detect_at(candles, i):
            if p["bias"] == "neutral":
                continue
            if best is None or (p["strength"], p["index"]) > (best["strength"], best["index"]):
                best = p
    return best
