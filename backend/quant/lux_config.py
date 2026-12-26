"""Non-secret defaults for the LuxAlgo Smart Money Concepts engine.

These values mirror the 2026 LuxAlgo SMC setup walk-through:

* Historical mode / coloured candles (coloured trend derived from structure)
* Internal structure: BOS + CHoCH, confluence filter on
* Swing structure: BOS + CHoCH on the higher timeframe
* Swing points off (labels are visual only)
* Internal + swing order blocks, ATR filter, high/low mitigation,
  swing order blocks capped at 3 mitigated blocks
* Equal highs/lows: bar confirmation 5, sensitivity threshold 0.15
* Fair value gaps: auto threshold on, extension 1 bar
* MTF highs/lows: daily, weekly and monthly
* Premium/discount/equilibrium zones
* 2:1 scalp / 3:1 swing reward:risk (options are long-only CE/PE, paper only)

Everything here is independent from the Sanyam pivot/EMA/scalp settings.
"""

from __future__ import annotations

DEFAULT_LUXALGO_CONFIG = {
    "timeframe": "5m",
    "htf": "15m",
    "internal_length": 2,
    "swing_length": 3,
    "atr_period": 14,
    # Structure display/filter flags (the engine tracks both; these control
    # which modules contribute to the confluence score).
    "internal_structure": True,
    "swing_structure": True,
    "show_internal_bos": True,
    "show_internal_choch": True,
    "show_swing_bos": True,
    "show_swing_choch": True,
    "confluence_filter": True,
    "min_confluence_checks": 2,
    # Tier thresholds (same ladder as Sanyam's checklist: A/B/C/D).
    "tier_a_min": 75.0,
    "tier_b_min": 60.0,
    "tier_c_min": 45.0,
    # Autonomous paper entry needs tier A/B and quality strictly above this floor.
    "auto_min_quality": 55.0,
    # Relative confluence weights (defaults sum to 100; engine normalises by total).
    "weights": {
        "swing_structure": 16,
        "internal_structure": 14,
        "colored_candles": 6,
        "premium_discount": 12,
        "order_block": 18,
        "fair_value_gap": 12,
        "equal_highs_lows": 5,
        "mtf_levels": 9,
        "risk_reward_room": 8,
    },
    # Order blocks
    "internal_order_blocks": True,
    "swing_order_blocks": True,
    "swing_order_blocks_max": 3,
    "ob_filter": "atr",              # atr | cumulative_mean_range
    "ob_atr_min": 0.35,               # block range >= this × ATR
    "ob_mitigation": "high_low",      # high_low | close
    "ob_max_age_bars": 60,
    # Equal highs / lows
    "equal_highs_lows": True,
    "equal_bar_confirm": 5,
    "equal_sensitivity": 0.15,
    # Fair value gaps
    "fvg": True,
    "fvg_auto_threshold": True,
    "fvg_atr_min": 0.20,
    "fvg_extend_bars": 1,
    # Multi-timeframe highs/lows
    "mtf_highs_lows": True,
    "mtf_include": ["daily", "weekly", "monthly"],
    # Premium / discount
    "premium_discount": True,
    # Risk / entries
    "mode": "day",                    # day | swing
    "swing_min_rr": 3.0,
    "min_rr": 2.0,
    # Aligned with Sanyam's normal tier ladder: A >=75, B >=60, C >=45.
    "min_confidence": 60.0,
    "max_stop_atr": 2.6,
    "min_stop_atr": 0.35,
    "event_recent_bars": 4,
    "entry_windows": [["09:25", "15:20"]],
    "max_spread_pct": 1.5,
    "min_premium": 55.0,
    "delta_min": 0.45,
    "delta_max": 0.70,
    "max_stop_points": 60.0,
    "target_expiry_itm_after": "13:00",
}


def lux_config(overrides: dict | None = None) -> dict:
    """Return a merged config without mutating the defaults."""
    out: dict = {}
    for k, v in DEFAULT_LUXALGO_CONFIG.items():
        if isinstance(v, dict):
            out[k] = dict(v)
        elif isinstance(v, list):
            out[k] = list(v)
        else:
            out[k] = v
    for k, v in (overrides or {}).items():
        if k == "weights" and isinstance(v, dict):
            out[k] = {**(out.get("weights") or {}), **v}
        elif isinstance(v, dict):
            out[k] = dict(v)
        elif isinstance(v, list):
            out[k] = list(v)
        else:
            out[k] = v
    return out
