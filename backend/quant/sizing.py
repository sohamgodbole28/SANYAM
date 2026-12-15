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


# ---------------------------------------------------------------------------
# Small-target mode: charge-aware fixed rupee target / max net loss
# ---------------------------------------------------------------------------
SMALL_TARGET_TICK = 0.05
SMALL_TARGET_SLIPPAGE_TICKS = 1


def _tick_round(value: float, direction: str | None = None) -> float:
    if value <= 0:
        return SMALL_TARGET_TICK
    raw = value / SMALL_TARGET_TICK
    if direction == "up":
        n = math.ceil(raw - 1e-9)
    elif direction == "down":
        n = math.floor(raw + 1e-9)
    else:
        n = round(raw)
    return round(max(n * SMALL_TARGET_TICK, SMALL_TARGET_TICK), 2)


def _round_trip_with_slippage(entry_premium: float, exit_premium: float, qty: int) -> tuple[float, dict[str, float]]:
    """Paper-broker style net P&L with one tick slippage on entry and exit.

    The paper broker buys at ask+1 tick and exits at level-1 tick. We model the
    same two-tick round-trip friction here so the requested net target and net
    stop are realisable in execution, not just paper arithmetic.
    """
    slip = SMALL_TARGET_SLIPPAGE_TICKS * SMALL_TARGET_TICK
    entry_fill = _tick_round(entry_premium + slip, "up")
    exit_fill = _tick_round(max(exit_premium - slip, SMALL_TARGET_TICK), "down")
    charges = round_trip_charges(entry_fill, exit_fill, qty)
    net = (exit_fill - entry_fill) * qty - charges["total"]
    return net, {
        "entry_fill": entry_fill,
        "exit_fill": exit_fill,
        "charges": charges["total"],
        "slippage_points": round(2 * slip, 2),
    }


def size_small_target_position(
    entry_premium: float,
    desired_net_profit: float,
    max_net_loss: float,
    budget: float,
    max_lots: int = 1,
    qty_per_lot: int = NIFTY_LOT_SIZE,
    max_spread_ratio: float = 0.6,
    spread_points: float | None = None,
) -> dict[str, Any]:
    """Charge-aware small-target sizing.

    Target: exit level solved so net P&L after full charges AND paper-broker
    two-tick slippage is at least ``desired_net_profit``.

    Stop: stop level solved so net loss after full charges AND two-tick
    slippage is at most ``max_net_loss``. If charges alone exceed the loss
    budget, the trade is rejected rather than silently widening risk.
    """
    if entry_premium <= 0:
        return {"ok": False, "reason": "Invalid option premium", "lots": 0}
    desired_net_profit = max(float(desired_net_profit), 1.0)
    max_net_loss = max(float(max_net_loss), 1.0)
    slip = SMALL_TARGET_SLIPPAGE_TICKS * SMALL_TARGET_TICK
    entry_fill = _tick_round(entry_premium + slip, "up")
    qty_lot = int(qty_per_lot)
    # Charges when entry and exit are near entry: below this the loss budget
    # cannot even pay round-trip costs, so no stop exists.
    floor_charges = round_trip_charges(entry_fill, entry_fill, qty_lot)["total"]
    if max_net_loss <= floor_charges + 1.0:
        return {
            "ok": False, "lots": 0, "quantity": 0,
            "reason": (
                f"Small-target max loss ₹{max_net_loss:.0f} cannot cover round-trip charges "
                f"~₹{floor_charges:.0f}; raise max loss or lower the premium."
            ),
        }

    # Solve the exit FILL that nets desired_net_profit.
    target_fill = entry_fill + desired_net_profit / qty_lot
    for _ in range(50):
        ch = round_trip_charges(entry_fill, target_fill, qty_lot)["total"]
        target_fill = entry_fill + (desired_net_profit + ch) / qty_lot
    # Broker exit at TP level minus one tick. Round the level UP so the actual
    # fill still meets/exceeds the requested net profit.
    target_level = _tick_round(target_fill + slip, "up")
    target_actual_fill = _tick_round(target_level - slip, "down")
    target_charges = round_trip_charges(entry_fill, target_actual_fill, qty_lot)["total"]
    target_gross = (target_actual_fill - entry_fill) * qty_lot
    target_net = target_gross - target_charges

    # Solve stop FILL where net loss (gross loss + charges) equals max_net_loss.
    def loss_at(stop_fill: float) -> float:
        return (entry_fill - stop_fill) * qty_lot + round_trip_charges(entry_fill, stop_fill, qty_lot)["total"]

    lo, hi = SMALL_TARGET_TICK, entry_fill
    if loss_at(lo) < max_net_loss:
        # Even a near-zero stop does not lose enough to hit the cap; choose lo.
        stop_fill = lo
    else:
        for _ in range(70):
            mid = (lo + hi) / 2.0
            if loss_at(mid) > max_net_loss:
                lo = mid
            else:
                hi = mid
        stop_fill = hi
    # Broker exit at SL level minus one tick. Round the stop level UP so the
    # actual loss is no larger than the requested max net loss.
    stop_level = _tick_round(stop_fill + slip, "up")
    actual_stop_fill = _tick_round(stop_level - slip, "down")
    sl_charges = round_trip_charges(entry_fill, actual_stop_fill, qty_lot)["total"]
    sl_gross = (entry_fill - actual_stop_fill) * qty_lot
    sl_net = sl_gross + sl_charges
    if sl_net > max_net_loss + 0.01:
        # One more tick higher reduces loss; never exceed the cap.
        stop_level = _tick_round(stop_level + SMALL_TARGET_TICK, "up")
        actual_stop_fill = _tick_round(stop_level - slip, "down")
        sl_charges = round_trip_charges(entry_fill, actual_stop_fill, qty_lot)["total"]
        sl_gross = (entry_fill - actual_stop_fill) * qty_lot
        sl_net = sl_gross + sl_charges
    if stop_level >= entry_premium:
        return {
            "ok": False, "lots": 0, "quantity": 0,
            "reason": (
                f"Small-target stop would sit at/above entry after charges "
                f"(net loss cap ₹{max_net_loss:.0f}); setup not feasible."
            ),
        }
    stop_room = round(entry_premium - stop_level, 2)
    if spread_points is not None:
        max_spread = max(0.05, stop_room * max(float(max_spread_ratio), 0.05))
        if float(spread_points) > max_spread + 1e-9:
            return {
                "ok": False, "lots": 0, "quantity": 0,
                "reason": (
                    f"Spread {float(spread_points):.2f} pts exceeds {max_spread:.2f} pts "
                    f"({max_spread_ratio*100:.0f}% of stop room {stop_room:.2f}); "
                    "too wide for a small-target stop."
                ),
            }

    cost_per_lot = entry_premium * qty_lot
    risk_per_lot = max(sl_net, 0.01)
    lots_budget = math.floor(budget / cost_per_lot) if cost_per_lot else 0
    lots_risk = math.floor(max_net_loss / risk_per_lot) if risk_per_lot > 0 else 0
    cap = max(int(max_lots or 1), 1)
    lots = min(lots_budget, lots_risk, cap)
    result: dict[str, Any] = {
        "ok": lots > 0,
        "lots": max(lots, 0),
        "qty_per_lot": qty_lot,
        "quantity": max(lots, 0) * qty_lot,
        "cost_per_lot": round(cost_per_lot, 2),
        "risk_per_lot": round(risk_per_lot, 2),
        "max_lots_by_budget": lots_budget,
        "max_lots_by_risk": lots_risk,
        "max_lots_cap": cap,
        "binding_constraint": "cap" if lots == cap else ("budget" if lots_budget <= lots_risk else "risk"),
    }
    if lots <= 0:
        result["reason"] = (
            f"Insufficient budget/risk buffer for 1 Nifty lot ({qty_lot} qty) "
            f"at ₹{entry_premium:.2f} premium. Budget allows {lots_budget} lot(s), "
            f"risk allows {lots_risk} lot(s)."
        )
        return result
    qty = lots * qty_lot
    # Scale values to actual quantity (normally 1 lot).
    scale = qty / qty_lot
    total_target_charges = round_trip_charges(entry_fill, target_actual_fill, qty)["total"]
    total_sl_charges = round_trip_charges(entry_fill, actual_stop_fill, qty)["total"]
    total_target_gross = (target_actual_fill - entry_fill) * qty
    total_target_net = total_target_gross - total_target_charges
    total_sl_gross = (entry_fill - actual_stop_fill) * qty
    total_sl_net = total_sl_gross + total_sl_charges
    result.update({
        "deployed_capital": round(entry_premium * qty, 2),
        "entry_charges": round(round_trip_charges(entry_fill, entry_fill, qty)["total"], 2),
        "sl_premium": stop_level,
        "sl_points": round(entry_premium - stop_level, 2),
        "sl_fill": actual_stop_fill,
        "sl_loss_gross": round(total_sl_gross, 2),
        "sl_charges": round(total_sl_charges, 2),
        "sl_loss_net": round(total_sl_net, 2),
        "sl_loss_pct": round((entry_premium - stop_level) / entry_premium * 100, 2),
        "target": {
            "exit_premium": target_level,
            "exit_fill_est": target_actual_fill,
            "points": round(target_level - entry_premium, 2),
            "gross_profit": round(total_target_gross, 2),
            "charges": round(total_target_charges, 2),
            "net_profit": round(total_target_net, 2),
            "net_pct": round(total_target_net / (entry_premium * qty) * 100, 2) if entry_premium else 0.0,
            "gross_pct": round((target_actual_fill - entry_fill) / entry_fill * 100, 2) if entry_fill else 0.0,
            "target_points": round(target_level - entry_premium, 2),
            "requested_net": round(desired_net_profit, 2),
            "note": (
                f"Small-target: net ₹{total_target_net:.0f} after ₹{total_target_charges:.2f} charges "
                f"and two-tick slippage (requested net ₹{desired_net_profit:.0f}); full exit."
            ),
        },
        "small_target": {
            "enabled": True,
            "entry_fill_est": entry_fill,
            "target_fill_est": target_actual_fill,
            "stop_fill_est": actual_stop_fill,
            "target_level": target_level,
            "stop_level": stop_level,
            "requested_net_profit": round(desired_net_profit, 2),
            "requested_max_loss": round(max_net_loss, 2),
            "net_profit": round(total_target_net, 2),
            "max_loss_net": round(total_sl_net, 2),
            "charges_target": round(total_target_charges, 2),
            "charges_stop": round(total_sl_charges, 2),
            "slippage_points": round(2 * slip, 2),
            "stop_room_points": stop_room,
            "spread_points": round(float(spread_points), 2) if spread_points is not None else None,
            "spread_ratio": round(float(spread_points) / stop_room, 2) if spread_points is not None and stop_room > 0 else None,
        },
        "charge_pct_of_entry": round(total_target_charges / (entry_premium * qty) * 100, 2) if qty else 0,
        "friction_ok": bool(total_target_charges / (entry_premium * qty) * 100 <= MAX_CHARGE_PCT_OF_NOTIONAL) if qty else False,
    })
    return result
