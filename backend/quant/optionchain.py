"""Option-chain intelligence for the Nifty 50.

The module is provider-agnostic: every provider normalises into the same
``strikes`` list. Analytics computed here are deterministic and are the ONLY
source of OI numbers that the LLM layer is allowed to reference.
"""

from __future__ import annotations

import math
from typing import Any


def _f(x: Any, default: float = 0.0) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs_greeks(spot: float, strike: float, iv_pct: float, days: float, option_type: str, rate: float = 0.065) -> dict[str, float]:
    """Black-Scholes delta/gamma/theta with Indian risk-free proxy (6.5%)."""
    t = max(days, 0.5) / 365.0
    sigma = max(iv_pct, 1.0) / 100.0
    if spot <= 0 or strike <= 0 or sigma <= 0:
        return {"delta": 0.0, "gamma": 0.0, "theta": 0.0}
    d1 = (math.log(spot / strike) + (rate + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    nd1 = norm_cdf(d1)
    nd2 = norm_cdf(d2)
    pdf = math.exp(-0.5 * d1 ** 2) / math.sqrt(2 * math.pi)
    if option_type.upper() in {"CE", "C", "CALL"}:
        delta = nd1
        theta = (-spot * pdf * sigma / (2 * math.sqrt(t)) - rate * strike * math.exp(-rate * t) * nd2) / 365
    else:
        delta = nd1 - 1.0
        theta = (-spot * pdf * sigma / (2 * math.sqrt(t)) + rate * strike * math.exp(-rate * t) * (1 - nd2)) / 365
    gamma = pdf / (spot * sigma * math.sqrt(t))
    return {
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta": round(theta, 2),
        "iv": round(sigma * 100, 2),
        "d1": round(d1, 4),
        "d2": round(d2, 4),
    }


def bs_price(spot: float, strike: float, iv_pct: float, days: float, option_type: str, rate: float = 0.065) -> float:
    """Black-Scholes premium used by the replay engine to mark option P&L."""
    t = max(days, 0.5) / 365.0
    sigma = max(iv_pct, 1.0) / 100.0
    if spot <= 0 or strike <= 0:
        return 0.0
    d1 = (math.log(spot / strike) + (rate + 0.5 * sigma ** 2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    if option_type.upper() in {"CE", "C", "CALL"}:
        value = spot * norm_cdf(d1) - strike * math.exp(-rate * t) * norm_cdf(d2)
    else:
        value = strike * math.exp(-rate * t) * norm_cdf(-d2) - spot * norm_cdf(-d1)
    return round(max(value, 0.05), 2)


def _leg(rec: dict | None) -> dict[str, Any]:
    rec = rec or {}
    oi = _f(rec.get("oi", rec.get("openInterest")))
    chg = _f(rec.get("chg_oi", rec.get("changeinOpenInterest")))
    ltp = _f(rec.get("ltp", rec.get("lastPrice")))
    bid = _f(rec.get("bid", rec.get("bidprice")))
    ask = _f(rec.get("ask", rec.get("askPrice")))
    if ask <= 0 and ltp > 0:
        ask = ltp
    if bid <= 0 and ltp > 0:
        bid = max(ltp - 0.05, 0.05)
    mid = (bid + ask) / 2 if bid and ask else ltp
    return {
        "oi": int(oi),
        "chg_oi": int(chg),
        "prev_oi": int(max(oi - chg, 0)),
        "ltp": round(ltp, 2),
        "iv": round(_f(rec.get("iv", rec.get("impliedVolatility"))), 2),
        "volume": int(_f(rec.get("volume", rec.get("totalTradedVolume")))),
        "bid": round(bid, 2),
        "ask": round(ask, 2),
        "mid": round(mid, 2),
        "spread_pct": round((ask - bid) / mid * 100, 3) if mid > 0 and ask >= bid else 999.0,
        "bid_qty": int(_f(rec.get("bid_qty", rec.get("bidquantity")))),
        "ask_qty": int(_f(rec.get("ask_qty", rec.get("askquantity")))),
        "change_pct": round(_f(rec.get("change_pct", rec.get("pchange"))), 2),
    }


def normalize_nse(payload: dict) -> dict[str, Any]:
    """Normalise NSE ``option-chain-indices`` JSON into the internal shape."""
    records = (((payload or {}).get("records") or {}).get("data")) or []
    expiry = ((payload or {}).get("records") or {}).get("expiryDates") or []
    strikes_map: dict[float, dict[str, Any]] = {}
    for row in records:
        strike = _f(row.get("strikePrice"))
        if strike <= 0:
            continue
        item = strikes_map.setdefault(strike, {"strike": strike, "ce": None, "pe": None})
        if row.get("CE"):
            item["ce"] = _leg(row["CE"])
        if row.get("PE"):
            item["pe"] = _leg(row["PE"])
    strikes = sorted(strikes_map.values(), key=lambda x: x["strike"])
    for s in strikes:
        s["ce"] = s["ce"] or _leg(None)
        s["pe"] = s["pe"] or _leg(None)
    underlying = _f((payload.get("records") or {}).get("underlyingValue"))
    return {
        "expiry": expiry[0] if expiry else None,
        "expiries": expiry[:6],
        "spot": underlying,
        "strikes": strikes,
        "source": "nse",
    }


def max_pain(strikes: list[dict]) -> float | None:
    """Strike where total option-writer payout is minimised."""
    if not strikes:
        return None
    candidates = [s["strike"] for s in strikes]
    best_strike, best_pain = None, None
    for cand in candidates:
        pain = 0.0
        for s in strikes:
            ce_oi = s["ce"]["oi"]
            pe_oi = s["pe"]["oi"]
            pain += max(cand - s["strike"], 0) * ce_oi
            pain += max(s["strike"] - cand, 0) * pe_oi
        if best_pain is None or pain < best_pain:
            best_pain, best_strike = pain, cand
    return best_strike


def _top(strikes: list[dict], leg: str, key: str, n: int = 3) -> list[dict[str, Any]]:
    ranked = sorted(strikes, key=lambda s: s[leg][key], reverse=True)[:n]
    return [{"strike": s["strike"], "value": s[leg][key], "ltp": s[leg]["ltp"]} for s in ranked if s[leg][key] > 0]


def analyze_chain(chain: dict[str, Any], spot: float | None = None) -> dict[str, Any]:
    strikes = chain.get("strikes") or []
    spot = float(spot or chain.get("spot") or 0)
    if not strikes:
        return {
            "available": False, "strikes": [], "totals": {}, "pcr": None,
            "max_pain": None, "walls": {}, "quadrants": {}, "skew": None,
            "atm": None, "support_wall": None, "resistance_wall": None,
        }

    atm = min(strikes, key=lambda s: abs(s["strike"] - spot))["strike"] if spot else strikes[len(strikes) // 2]["strike"]
    ce_oi = sum(s["ce"]["oi"] for s in strikes)
    pe_oi = sum(s["pe"]["oi"] for s in strikes)
    ce_chg = sum(s["ce"]["chg_oi"] for s in strikes)
    pe_chg = sum(s["pe"]["chg_oi"] for s in strikes)
    prev_ce = max(ce_oi - ce_chg, 0)
    prev_pe = max(pe_oi - pe_chg, 0)
    pcr = round(pe_oi / ce_oi, 3) if ce_oi else None
    prev_pcr = round(prev_pe / prev_ce, 3) if prev_ce else None

    # OI walls: expiry-defence strikes plus fresh-writing strikes.
    ce_walls = _top(strikes, "ce", "oi", 3)
    pe_walls = _top(strikes, "pe", "oi", 3)
    ce_fresh = _top(strikes, "ce", "chg_oi", 3)
    pe_fresh = _top(strikes, "pe", "chg_oi", 3)

    # Key walls for the terminal are the nearest overhead/below strike with the
    # largest OI, not a far-wing strike that happens to carry stale OI.
    step = 50
    above = [s for s in strikes if spot <= s["strike"] <= spot + 5 * step]
    below = [s for s in strikes if spot - 5 * step <= s["strike"] <= spot]
    resistance_wall = max(above or [s for s in strikes if s["strike"] >= spot],
                          key=lambda s: s["ce"]["oi"], default=None)
    support_wall = max(below or [s for s in strikes if s["strike"] <= spot],
                       key=lambda s: s["pe"]["oi"], default=None)

    # IV skew: OTM put IV minus OTM call IV around ATM (fear premium).
    otm_calls = [s for s in strikes if s["strike"] > atm and s["ce"]["iv"] > 0][:3]
    otm_puts = [s for s in strikes if s["strike"] < atm and s["pe"]["iv"] > 0][-3:]
    call_iv = sum(s["ce"]["iv"] for s in otm_calls) / len(otm_calls) if otm_calls else None
    put_iv = sum(s["pe"]["iv"] for s in otm_puts) / len(otm_puts) if otm_puts else None
    skew = round(put_iv - call_iv, 2) if put_iv is not None and call_iv is not None else None

    # Smart-money quadrant per strike using option price change vs OI change.
    quadrants = {
        "long_buildup": [], "short_covering": [],
        "short_buildup": [], "long_unwinding": [],
    }
    counts = {k: 0 for k in quadrants}
    for s in strikes:
        for leg_name in ("ce", "pe"):
            leg = s[leg_name]
            if leg["ltp"] <= 0 and leg["chg_oi"] == 0:
                continue
            price_up = leg.get("change_pct", 0) > 0
            oi_up = leg.get("chg_oi", 0) > 0
            if price_up and oi_up:
                key = "long_buildup"
            elif price_up and not oi_up:
                key = "short_covering"
            elif (not price_up) and oi_up:
                key = "short_buildup"
            else:
                key = "long_unwinding"
            counts[key] += 1
            if abs(s["strike"] - atm) <= 200:
                quadrants[key].append({
                    "strike": s["strike"], "leg": leg_name.upper(),
                    "price_change_pct": leg.get("change_pct", 0), "chg_oi": leg.get("chg_oi", 0),
                })
    dominant = max(counts, key=counts.get) if sum(counts.values()) else None

    return {
        "available": True,
        "expiry": chain.get("expiry"),
        "expiries": chain.get("expiries", []),
        "atm": atm,
        "strikes": strikes,
        "strike_range": {"low": strikes[0]["strike"], "high": strikes[-1]["strike"]},
        "totals": {
            "ce_oi": int(ce_oi), "pe_oi": int(pe_oi),
            "ce_chg_oi": int(ce_chg), "pe_chg_oi": int(pe_chg),
            "total_oi": int(ce_oi + pe_oi),
            "ce_volume": int(sum(s["ce"]["volume"] for s in strikes)),
            "pe_volume": int(sum(s["pe"]["volume"] for s in strikes)),
        },
        "pcr": pcr,
        "prev_pcr": prev_pcr,
        "pcr_change": round(pcr - prev_pcr, 3) if pcr is not None and prev_pcr is not None else None,
        "bias": (
            "bullish" if pcr is not None and pcr >= 1.2 else
            "bearish" if pcr is not None and pcr <= 0.8 else "neutral"
        ),
        "max_pain": max_pain(strikes),
        "walls": {
            "ce_oi": ce_walls, "pe_oi": pe_walls,
            "ce_fresh": ce_fresh, "pe_fresh": pe_fresh,
            "resistance_strike": resistance_wall["strike"] if resistance_wall else None,
            "resistance_oi": resistance_wall["ce"]["oi"] if resistance_wall else 0,
            "support_strike": support_wall["strike"] if support_wall else None,
            "support_oi": support_wall["pe"]["oi"] if support_wall else 0,
        },
        "skew": {"put_iv": round(put_iv, 2) if put_iv else None,
                 "call_iv": round(call_iv, 2) if call_iv else None,
                 "put_minus_call": skew},
        "quadrants": {"counts": counts, "dominant": dominant, "samples": quadrants},
        "source": chain.get("source"),
    }


def strike_atm(chain: dict[str, Any], spot: float, step: int = 50) -> float:
    return round(spot / step) * step


def leg_for(chain: dict[str, Any], strike: float, option_type: str) -> dict[str, Any] | None:
    leg_key = "ce" if option_type.upper() == "CE" else "pe"
    wanted = float(strike)
    for s in chain.get("strikes", []):
        if abs(float(s["strike"]) - wanted) < 0.01:
            return s[leg_key]
    return None


def premium_candidates(
    chain: dict[str, Any],
    spot: float,
    option_type: str,
    atm: float,
    count_each_side: int = 3,
    as_of: str | None = None,
) -> list[dict[str, Any]]:
    """ATM and nearby strikes with greeks, sorted by |delta - 0.5|."""
    out = []
    expires = chain.get("expiry")
    days = 2.0
    try:
        from datetime import date, datetime
        if expires:
            exp = datetime.fromisoformat(str(expires)[:10]).date()
            base = date.fromisoformat(str(as_of)[:10]) if as_of else date.today()
            days = max((exp - base).days + 1, 1)
    except Exception:
        pass
    step = 50
    iv_proxy = 13.5
    for offset in range(-count_each_side, count_each_side + 1):
        strike = atm + offset * step
        leg = leg_for(chain, strike, option_type) or {}
        iv = leg.get("iv") or iv_proxy
        greeks = bs_greeks(spot, strike, iv, days, option_type)
        premium = leg.get("ltp") or 0.0
        if premium <= 0:
            intrinsic = max(spot - strike, 0) if option_type.upper() == "CE" else max(strike - spot, 0)
            premium = max(intrinsic + max(spot * iv / 100 * math.sqrt(days / 365) * 0.4, 5), 5)
        out.append({
            "strike": strike,
            "option_type": option_type.upper(),
            "premium": round(float(premium), 2),
            "iv": round(float(iv), 2),
            "delta": greeks["delta"],
            "gamma": greeks["gamma"],
            "theta": greeks["theta"],
            "bid": leg.get("bid", round(premium - 0.05, 2)),
            "ask": leg.get("ask", round(premium + 0.05, 2)),
            "spread_pct": leg.get("spread_pct", 0.15 if premium else 999),
            "oi": leg.get("oi", 0),
            "chg_oi": leg.get("chg_oi", 0),
            "moneyness": "ATM" if offset == 0 else ("ITM" if offset < 0 else "OTM"),
            "offset": offset,
            "days_to_expiry": round(days, 1),
        })
    out.sort(key=lambda c: abs(abs(c["delta"]) - 0.5))
    return out
