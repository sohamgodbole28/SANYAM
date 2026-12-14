"""Indian F&O charge model and position sizing.

The charge estimate is a round-trip model: one entry order and one exit order.
It intentionally errs on the conservative side (flat ₹20 brokerage per order,
full statutory schedule, 18% GST) so a displayed net target is achievable in
the real world rather than a frictionless spreadsheet number.
"""

from __future__ import annotations

import math
from typing import Any

from backend.config import CHARGES, MAX_CHARGE_PCT_OF_NOTIONAL, NIFTY_LOT_SIZE


def round_trip_charges(entry_premium: float, exit_premium: float, qty: int) -> dict[str, float]:
    """Full statutory + brokerage friction for a buy-then-sell option trade."""
    buy_value = entry_premium * qty
    sell_value = exit_premium * qty
    turnover = buy_value + sell_value

    brokerage = CHARGES["brokerage_per_order"] * CHARGES["orders_per_round_trip"]
    exchange = turnover * CHARGES["exchange_txn_rate"]
    sebi = turnover * CHARGES["sebi_turnover_rate"]
    stt = sell_value * CHARGES["stt_sell_rate"]
    stamp = buy_value * CHARGES["stamp_buy_rate"]
    ipft = turnover * CHARGES["ipft_rate"]
    gst = (brokerage + exchange + sebi + ipft) * CHARGES["gst_rate"]
    total = brokerage + exchange + sebi + stt + stamp + ipft + gst
    return {
        "brokerage": round(brokerage, 2),
        "exchange": round(exchange, 2),
        "sebi": round(sebi, 2),
        "stt": round(stt, 2),
        "stamp": round(stamp, 2),
        "ipft": round(ipft, 2),
        "gst": round(gst, 2),
        "total": round(total, 2),
        "total_pct_of_entry_notional": round(total / buy_value * 100, 3) if buy_value else 0.0,
    }


def net_target_price(entry_premium: float, qty: int, target_net_pct: float) -> dict[str, float]:
    """Exit premium needed to pocket ``target_net_pct`` after all charges.

    ``target_net_pct`` is measured on deployed premium (entry * qty).
    Solved iteratively because charges scale with the exit value.
    """
    deployed = entry_premium * qty
    desired_net = deployed * target_net_pct / 100.0
    gross_needed = desired_net
    exit_price = entry_premium + gross_needed / qty
    for _ in range(40):
        ch = round_trip_charges(entry_premium, exit_price, qty)["total"]
        exit_price = entry_premium + (desired_net + ch) / qty
    ch = round_trip_charges(entry_premium, exit_price, qty)["total"]
    gross = (exit_price - entry_premium) * qty
    net = gross - ch
    return {
        "exit_premium": round(exit_price, 2),
        "gross_profit": round(gross, 2),
        "charges": round(ch, 2),
        "net_profit": round(net, 2),
        "net_pct": round(net / deployed * 100, 2) if deployed else 0.0,
        "gross_pct": round((exit_price - entry_premium) / entry_premium * 100, 2) if entry_premium else 0.0,
        "target_net_pct": target_net_pct,
    }


def net_target_from_rupees(entry_premium: float, qty: int, desired_net: float) -> dict[str, float]:
    """Exit premium needed to pocket a fixed rupee amount after charges."""
    deployed = entry_premium * qty
    exit_price = entry_premium + max(desired_net, 0) / max(qty, 1)
    for _ in range(40):
        ch = round_trip_charges(entry_premium, exit_price, qty)["total"]
        exit_price = entry_premium + (max(desired_net, 0) + ch) / max(qty, 1)
    ch = round_trip_charges(entry_premium, exit_price, qty)["total"]
    gross = (exit_price - entry_premium) * qty
    net = gross - ch
    return {
        "exit_premium": round(exit_price, 2),
        "gross_profit": round(gross, 2),
        "charges": round(ch, 2),
        "net_profit": round(net, 2),
        "net_pct": round(net / deployed * 100, 2) if deployed else 0.0,
        "gross_pct": round((exit_price - entry_premium) / entry_premium * 100, 2) if entry_premium else 0.0,
        "desired_net": round(desired_net, 2),
    }


def size_position(
    budget: float,
    max_loss_rupees: float,
    entry_premium: float,
    stop_loss_premium: float,
    target_pct: float,
    qty_per_lot: int = NIFTY_LOT_SIZE,
    target_rr: float | None = None,
) -> dict[str, Any]:
    """Lot sizing from budget and risk, then net-of-charge target math."""
    if entry_premium <= 0:
        return {"ok": False, "reason": "Invalid option premium", "lots": 0}
    cost_per_lot = entry_premium * qty_per_lot
    risk_per_lot = max(entry_premium - stop_loss_premium, 0.0) * qty_per_lot
    lots_budget = math.floor(budget / cost_per_lot) if cost_per_lot else 0
    lots_risk = math.floor(max_loss_rupees / risk_per_lot) if risk_per_lot > 0 else 0
    lots = min(lots_budget, lots_risk)
    binding = "budget" if lots_budget <= lots_risk else "risk"

    result: dict[str, Any] = {
        "ok": lots > 0,
        "lots": max(lots, 0),
        "qty_per_lot": qty_per_lot,
        "quantity": max(lots, 0) * qty_per_lot,
        "cost_per_lot": round(cost_per_lot, 2),
        "risk_per_lot": round(risk_per_lot, 2),
        "max_lots_by_budget": lots_budget,
        "max_lots_by_risk": lots_risk,
        "binding_constraint": binding,
        "deployed_capital": round(max(lots, 0) * cost_per_lot, 2),
    }
    if lots <= 0:
        result["reason"] = (
            f"Insufficient budget/risk buffer for 1 Nifty lot ({qty_per_lot} qty) "
            f"at ₹{entry_premium:.2f} premium. Budget allows {lots_budget} lot(s), "
            f"risk allows {lots_risk} lot(s). Lower the strike premium, raise the "
            f"budget/risk cap, or use paper mode."
        )
        return result

    qty = lots * qty_per_lot
    entry_cost = entry_premium * qty
    sl_loss_gross = (entry_premium - stop_loss_premium) * qty
    sl_charges = round_trip_charges(entry_premium, stop_loss_premium, qty)["total"]
    sl_net = sl_loss_gross + sl_charges
    target = (
        net_target_from_rupees(entry_premium, qty, sl_net * float(target_rr))
        if target_rr and float(target_rr) > 0 else
        net_target_price(entry_premium, qty, target_pct)
    )

    result.update({
        "deployed_capital": round(entry_cost, 2),
        "entry_charges": round(round_trip_charges(entry_premium, entry_premium, qty)["total"], 2),
        "sl_premium": round(stop_loss_premium, 2),
        "sl_loss_gross": round(sl_loss_gross, 2),
        "sl_charges": round(sl_charges, 2),
        "sl_loss_net": round(sl_net, 2),
        "sl_loss_pct": round((entry_premium - stop_loss_premium) / entry_premium * 100, 2),
        "target": target,
        "charge_pct_of_entry": round(round_trip_charges(entry_premium, target["exit_premium"], qty)["total"] / entry_cost * 100, 2),
        "friction_ok": bool(
            round_trip_charges(entry_premium, target["exit_premium"], qty)["total"]
            / entry_cost * 100 <= MAX_CHARGE_PCT_OF_NOTIONAL
        ),
    })
    return result


def sl_from_risk_and_atr(
    entry_premium: float,
    sl_pct: float,
    atr_points: float | None,
    delta: float,
    premium_floor_pct: float = 6.0,
) -> dict[str, Any]:
    """Blend a percentage stop with an ATR-derived stop.

    A pure 12% premium stop is frequently inside Nifty's intraday noise. The
    ATR leg translates spot ATR into option premium via delta and a 1.1x buffer.
    We take the WIDER stop (never tighter than the percentage stop) so the trade
    is not stopped by a single normal-range candle, then cap it so one loss can
    still fit the user's risk budget via lot sizing.
    """
    pct_stop_points = entry_premium * sl_pct / 100.0
    atr_stop_points = None
    if atr_points and atr_points > 0 and delta > 0:
        atr_stop_points = max(atr_points * delta * 1.1, entry_premium * premium_floor_pct / 100.0)
    chosen = pct_stop_points
    source = "percent"
    if atr_stop_points and atr_stop_points > chosen:
        chosen = atr_stop_points
        source = "atr_wider"
    chosen = min(chosen, entry_premium * 0.35)  # never risk more than 35% of premium
    return {
        "sl_premium": round(max(entry_premium - chosen, 0.5), 2),
        "sl_points": round(chosen, 2),
        "sl_pct": round(chosen / entry_premium * 100, 2),
        "source": source,
        "pct_stop_points": round(pct_stop_points, 2),
        "atr_stop_points": round(atr_stop_points, 2) if atr_stop_points else None,
    }


def size_scalp_position(
    entry_premium: float,
    target_points: float,
    sl_points: float,
    budget: float,
    max_loss_rupees: float,
    max_lots: int = 1,
    qty_per_lot: int = NIFTY_LOT_SIZE,
) -> dict[str, Any]:
    """Scalping sizing in **premium points** (the document's ₹15–20 / ₹8–10).

    Target and stop are absolute option-premium point moves, not percentages.
    Full quantity is exited at the target (one lot => one exit, no partial).
    """
    if entry_premium <= 0:
        return {"ok": False, "reason": "Invalid option premium", "lots": 0}
    target_points = max(float(target_points), 1.0)
    sl_points = max(float(sl_points), 0.5)
    target_premium = round(entry_premium + target_points, 2)
    sl_premium = round(max(entry_premium - sl_points, 0.5), 2)
    cost_per_lot = entry_premium * qty_per_lot
    sl_charges = round_trip_charges(entry_premium, sl_premium, qty_per_lot)["total"]
    risk_per_lot = (entry_premium - sl_premium) * qty_per_lot + sl_charges
    lots_budget = math.floor(budget / cost_per_lot) if cost_per_lot else 0
    lots_risk = math.floor(max_loss_rupees / risk_per_lot) if risk_per_lot > 0 else 0
    lots = min(lots_budget, lots_risk, max(int(max_lots or 1), 1))
    result: dict[str, Any] = {
        "ok": lots > 0,
        "lots": max(lots, 0),
        "qty_per_lot": qty_per_lot,
        "quantity": max(lots, 0) * qty_per_lot,
        "cost_per_lot": round(cost_per_lot, 2),
        "risk_per_lot": round(risk_per_lot, 2),
        "max_lots_by_budget": lots_budget,
        "max_lots_by_risk": lots_risk,
        "max_lots_cap": max(int(max_lots or 1), 1),
        "binding_constraint": "cap" if lots == max(int(max_lots or 1), 1)
        else ("budget" if lots_budget <= lots_risk else "risk"),
    }
    if lots <= 0:
        result["reason"] = (
            f"Insufficient budget/risk buffer for 1 Nifty lot ({qty_per_lot} qty) "
            f"at ₹{entry_premium:.2f} premium. Budget allows {lots_budget} lot(s), "
            f"risk allows {lots_risk} lot(s)."
        )
        return result
    qty = lots * qty_per_lot
    entry_cost = entry_premium * qty
    sl_gross = (entry_premium - sl_premium) * qty
    sl_net = sl_gross + sl_charges
    target_charges = round_trip_charges(entry_premium, target_premium, qty)["total"]
    target_gross = (target_premium - entry_premium) * qty
    target_net = target_gross - target_charges
    result.update({
        "deployed_capital": round(entry_cost, 2),
        "entry_charges": round(round_trip_charges(entry_premium, entry_premium, qty)["total"], 2),
        "sl_premium": sl_premium,
        "sl_points": round(entry_premium - sl_premium, 2),
        "sl_loss_gross": round(sl_gross, 2),
        "sl_charges": round(sl_charges, 2),
        "sl_loss_net": round(sl_net, 2),
        "sl_loss_pct": round((entry_premium - sl_premium) / entry_premium * 100, 2),
        "target": {
            "exit_premium": target_premium,
            "points": round(target_premium - entry_premium, 2),
            "gross_profit": round(target_gross, 2),
            "charges": round(target_charges, 2),
            "net_profit": round(target_net, 2),
            "net_pct": round(target_net / entry_cost * 100, 2) if entry_cost else 0.0,
            "gross_pct": round((target_premium - entry_premium) / entry_premium * 100, 2),
            "target_points": target_points,
            "note": f"Scalp target +₹{target_points:.0f} premium points (full exit).",
        },
        "charge_pct_of_entry": round(target_charges / entry_cost * 100, 2) if entry_cost else 0,
        "friction_ok": bool(target_charges / entry_cost * 100 <= MAX_CHARGE_PCT_OF_NOTIONAL) if entry_cost else False,
    })
    return result
