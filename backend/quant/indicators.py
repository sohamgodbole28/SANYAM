"""Technical indicators implemented without a TA dependency.

Every function accepts a list of candle dicts with keys: t, o, h, l, c, v.
Values are floats. All functions are deterministic and total-order safe: short
inputs return ``None`` (or neutral defaults) rather than raising, so the signal
engine can always render a "NO TRADE / warming up" state.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def _arr(candles: list[dict], key: str) -> np.ndarray:
    return np.asarray([float(c[key]) for c in candles], dtype=float)


# ---------------------------------------------------------------------------
# Moving averages / momentum
# ---------------------------------------------------------------------------
def ema_series(values: np.ndarray, period: int) -> np.ndarray:
    if len(values) == 0:
        return values
    alpha = 2.0 / (period + 1)
    out = np.empty_like(values, dtype=float)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def ema(candles: list[dict], period: int) -> float | None:
    if len(candles) < max(2, period // 2):
        return None
    return float(ema_series(_arr(candles, "c"), period)[-1])


def ema_slope(candles: list[dict], period: int, lookback: int = 5) -> float | None:
    if len(candles) < period + lookback:
        return None
    series = ema_series(_arr(candles, "c"), period)
    a, b = float(series[-lookback - 1]), float(series[-1])
    if b == 0:
        return None
    return round((b - a) / b * 100, 4)  # percent slope


def rsi(candles: list[dict], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    closes = _arr(candles, "c")
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def rsi_series(candles: list[dict], period: int = 14) -> list[float | None]:
    out: list[float | None] = []
    for i in range(len(candles)):
        out.append(rsi(candles[: i + 1], period))
    return out

def cci(candles: list[dict], period: int = 20) -> float | None:
    """Commodity Channel Index using typical price and mean deviation.

    CCI = (TP - SMA(TP)) / (0.015 * mean absolute deviation).
    Returns None until a full lookback of candles is available.
    """
    if period <= 0 or len(candles) < period:
        return None
    taps = [
        (float(c["h"]) + float(c["l"]) + float(c["c"])) / 3.0
        for c in candles[-period:]
    ]
    sma = sum(taps) / period
    mean_dev = sum(abs(v - sma) for v in taps) / period
    if mean_dev == 0:
        return 0.0
    return round((taps[-1] - sma) / (0.015 * mean_dev), 2)


def macd(candles: list[dict], fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, float] | None:
    if len(candles) < slow + signal:
        return None
    closes = _arr(candles, "c")
    line = ema_series(closes, fast) - ema_series(closes, slow)
    sig = ema_series(line, signal)
    hist = line - sig
    return {
        "line": round(float(line[-1]), 3),
        "signal": round(float(sig[-1]), 3),
        "hist": round(float(hist[-1]), 3),
        "hist_prev": round(float(hist[-2]), 3),
        "bullish": bool(line[-1] > sig[-1]),
        "rising": bool(hist[-1] > hist[-2]),
    }


def atr(candles: list[dict], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    highs, lows, closes = _arr(candles, "h"), _arr(candles, "l"), _arr(candles, "c")
    trs = []
    for i in range(1, len(candles)):
        trs.append(max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        ))
    if len(trs) < period:
        return None
    val = float(np.mean(trs[:period]))
    for tr in trs[period:]:
        val = (val * (period - 1) + tr) / period
    return round(val, 2)


def atr_percent(candles: list[dict], period: int = 14) -> float | None:
    a = atr(candles, period)
    if a is None or not candles:
        return None
    c = float(candles[-1]["c"])
    return round(a / c * 100, 3) if c else None


def adx(candles: list[dict], period: int = 14) -> dict[str, float] | None:
    """Wilder ADX with +DI / -DI. ADX < 20 means a range, not a trend."""
    if len(candles) < period * 2:
        return None
    highs, lows, closes = _arr(candles, "h"), _arr(candles, "l"), _arr(candles, "c")
    trs, plus_dm, minus_dm = [], [], []
    for i in range(1, len(candles)):
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    if len(trs) < period:
        return None

    def smooth(vals: list[float]) -> list[float]:
        out = [sum(vals[:period])]
        for v in vals[period:]:
            out.append(out[-1] - out[-1] / period + v)
        return out

    tr_s = smooth(trs)
    pdm_s = smooth(plus_dm)
    mdm_s = smooth(minus_dm)
    dxs = []
    plus_dis = []
    minus_dis = []
    for tr, pdm, mdm in zip(tr_s, pdm_s, mdm_s):
        if tr <= 0:
            continue
        pdi = 100 * pdm / tr
        mdi = 100 * mdm / tr
        plus_dis.append(pdi)
        minus_dis.append(mdi)
        denom = pdi + mdi
        dxs.append(100 * abs(pdi - mdi) / denom if denom else 0.0)
    if len(dxs) < period:
        return None
    adx_val = sum(dxs[:period]) / period
    for dx in dxs[period:]:
        adx_val = (adx_val * (period - 1) + dx) / period
    return {
        "adx": round(adx_val, 2),
        "plus_di": round(plus_dis[-1], 2),
        "minus_di": round(minus_dis[-1], 2),
        "trending": bool(adx_val >= 20),
        "strong_trend": bool(adx_val >= 25),
        "direction": "bullish" if plus_dis[-1] > minus_dis[-1] else "bearish",
    }


# ---------------------------------------------------------------------------
# VWAP + volatility bands
# ---------------------------------------------------------------------------
def vwap(candles: list[dict]) -> dict[str, float] | None:
    if not candles:
        return None
    typical = np.asarray([(float(c["h"]) + float(c["l"]) + float(c["c"])) / 3 for c in candles])
    vols = _arr(candles, "v")
    total_vol = float(vols.sum())
    if total_vol <= 0:
        return None
    vwap_val = float(np.sum(typical * vols) / total_vol)
    var = float(np.sum(vols * (typical - vwap_val) ** 2) / total_vol)
    sd = math.sqrt(max(var, 0.0))
    return {
        "vwap": round(vwap_val, 2),
        "upper1": round(vwap_val + sd, 2),
        "lower1": round(vwap_val - sd, 2),
        "upper2": round(vwap_val + 2 * sd, 2),
        "lower2": round(vwap_val - 2 * sd, 2),
        "sd": round(sd, 2),
        "above": bool(float(candles[-1]["c"]) > vwap_val),
    }


def price_anchor(candles: list[dict]) -> dict[str, float]:
    """Equal-weight session price anchor used when index volume is unavailable.

    Yahoo/NSE spot index candles often carry zero volume. A true VWAP is then
    impossible; this equal-weight typical-price anchor preserves the price
    reference without inventing traded volume.
    """
    if not candles:
        return {}
    typical = np.asarray([(float(c["h"]) + float(c["l"]) + float(c["c"])) / 3 for c in candles])
    anchor = float(np.mean(typical))
    sd = float(np.std(typical))
    return {
        "vwap": round(anchor, 2),
        "upper1": round(anchor + sd, 2),
        "lower1": round(anchor - sd, 2),
        "upper2": round(anchor + 2 * sd, 2),
        "lower2": round(anchor - 2 * sd, 2),
        "sd": round(sd, 2),
        "above": bool(float(candles[-1]["c"]) > anchor),
        "proxy": "equal_weight_anchor",
    }


def volume_zscore(candles: list[dict], window: int = 20) -> float:
    if len(candles) < 5:
        return 0.0
    vols = _arr(candles, "v")
    recent = vols[-min(window, len(vols)):]
    mu, sd = float(recent.mean()), float(recent.std())
    if sd <= 0:
        return 0.0
    return round(float((vols[-1] - mu) / sd), 2)


def opening_range(candles: list[dict], minutes: int = 15, tf_minutes: int = 5) -> dict[str, float] | None:
    bars = max(1, minutes // max(tf_minutes, 1))
    if len(candles) < bars:
        return None
    subset = candles[:bars]
    hi = max(float(c["h"]) for c in subset)
    lo = min(float(c["l"]) for c in subset)
    return {"high": round(hi, 2), "low": round(lo, 2), "range": round(hi - lo, 2)}


def swing_points(candles: list[dict], left: int = 2, right: int = 2) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Fractal swing highs/lows used for lightweight divergence detection."""
    highs, lows = [], []
    for i in range(left, len(candles) - right):
        h = float(candles[i]["h"])
        l = float(candles[i]["l"])
        if all(h >= float(candles[j]["h"]) for j in range(i - left, i + right + 1) if j != i):
            highs.append((i, h))
        if all(l <= float(candles[j]["l"]) for j in range(i - left, i + right + 1) if j != i):
            lows.append((i, l))
    return highs, lows


def rsi_divergence(candles: list[dict], lookback: int = 30) -> str | None:
    """Return 'bullish' | 'bearish' when price and RSI disagree at recent swings."""
    if len(candles) < 20:
        return None
    subset = candles[-lookback:]
    rsi_vals = rsi_series(subset, 14)
    highs, lows = swing_points(subset, 2, 2)
    if len(highs) >= 2:
        (i1, p1), (i2, p2) = highs[-2], highs[-1]
        r1, r2 = rsi_vals[i1], rsi_vals[i2]
        if r1 is not None and r2 is not None and p2 > p1 and r2 < r1 - 1.5:
            return "bearish"
    if len(lows) >= 2:
        (i1, p1), (i2, p2) = lows[-2], lows[-1]
        r1, r2 = rsi_vals[i1], rsi_vals[i2]
        if r1 is not None and r2 is not None and p2 < p1 and r2 > r1 + 1.5:
            return "bullish"
    return None


def compute_indicators(candles: list[dict], tf_minutes: int = 5) -> dict[str, Any]:
    """Bundle every indicator the UI and engine need for one timeframe."""
    if not candles:
        return {}
    last = float(candles[-1]["c"])
    closes = _arr(candles, "c")
    e9 = ema(candles, 9)
    e21 = ema(candles, 21)
    e50 = ema(candles, 50)
    macd_val = macd(candles)
    vw = vwap(candles)
    if vw is None:
        vw = price_anchor(candles)
    rsi_val = rsi(candles)
    atr_val = atr(candles)
    adx_val = adx(candles)
    slope = ema_slope(candles, 21, 5)
    alignment = "neutral"
    alignment_basis = "neutral"
    if e9 and e21:
        if e50:
            if e9 > e21 > e50 and last > e9:
                alignment = "bullish"
            elif e9 < e21 < e50 and last < e9:
                alignment = "bearish"
            alignment_basis = "ema9/21/50"
        else:
            # 15m EMA50 needs 25 bars; warm up from the 15m EMA9/21 until then
            # instead of reporting a permanent neutral and failing HTF all day.
            if e9 > e21 and last > e9:
                alignment = "bullish"
            elif e9 < e21 and last < e9:
                alignment = "bearish"
            alignment_basis = "ema9/21 (ema50 warming)"
    return {
        "ltp": round(last, 2),
        "ema9": round(e9, 2) if e9 else None,
        "ema21": round(e21, 2) if e21 else None,
        "ema50": round(e50, 2) if e50 else None,
        "ema_slope_pct": slope,
        "ema_alignment": alignment,
        "ema_alignment_basis": alignment_basis,
        "vwap": vw,
        "rsi14": rsi_val,
        "macd": macd_val,
        "adx": adx_val,
        "atr14": atr_val,
        "atr_pct": atr_percent(candles, 14),
        "volume_z": volume_zscore(candles),
        "opening_range": opening_range(candles, 15, tf_minutes),
        "rsi_divergence": rsi_divergence(candles),
        "candle_count": len(candles),
        "last_close": round(last, 2),
    }
