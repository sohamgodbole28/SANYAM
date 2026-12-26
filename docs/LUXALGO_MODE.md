# LuxAlgo SMC Mode

The Experimental terminal has two **independent** decision engines:

| Mode | Engine | Decision inputs |
|---|---|---|
| **Sanyam** (default) | Existing pivot + candlestick + OI + 9/21 EMA scalping engine | Unchanged |
| **LuxAlgo SMC** | Standalone Smart Money Concepts engine (`backend/quant/luxalgo.py`) | Completed candles + option quotes for contract execution only |

Switch with the **ENGINE** toggle in the main dashboard header: **SANYAM / LUXALGO SMC**.
The choice persists in `settings.engine.mode` and can also be changed with
`POST /api/engine/mode {"mode":"luxalgo"}` or `{"mode":"sanyam"}`.

## Video reference

Reference: *Best Smart Money Concepts Settings for LuxAlgo (2026 Update)* —
<https://www.youtube.com/watch?v=m_LOCTmJDfk>.

The engine implements every LuxAlgo SMC concept from the video:

| Video setting | Implementation |
|---|---|
| Historical mode / backtestable structure | All structure, order blocks, FVG and liquidity are computed causally from completed candles |
| Coloured candles | `colored_trend` derived from swing/internal structure |
| Internal structure: BOS + CHoCH | 5m internal structure (`internal_length: 2`) |
| Swing structure: BOS + CHoCH | 15m swing structure (`swing_length: 3`) |
| Confluence filter | 9-check weighted confluence score; needs ≥3 checks and score ≥70 to call (default) |
| Internal + swing order blocks | Built from BOS/CHoCH origin candles; active + recently mitigated blocks tracked |
| ATR order-block filter | Block range must be ≥0.35 × ATR (`ob_filter: "atr"`; cumulative mean range fallback supported in config) |
| High/low mitigation | Bullish OB invalidated below low; bearish OB above high (`ob_mitigation: "high_low"`, `"close"` supported) |
| Swing OB mitigation cap 3 | `swing_order_blocks_max: 3` |
| Equal highs/lows | Confirmed swing cluster, `equal_bar_confirm: 5`, `equal_sensitivity: 0.15` |
| Fair value gaps | 3-candle imbalance with `fvg_auto_threshold` ATR size filter, `fvg_extend_bars: 1` |
| Multi-timeframe highs/lows | Previous Day, Previous Week and Previous Month highs/lows (Upstox daily history extended to previous month) |
| Premium / discount zones | Dealing-range position with equilibrium, premium and discount zones |
| Risk/reward | Minimum 2:1 for internal/scalp setups; 3:1 for swing-structure setups, enforced on **net** P&L after charges |
| Swing points | Computed internally for structure; display is not required for decisions |
| Day-trading setup | Default `mode: "day"`; all modules enabled except display-only swing point labels |

## Decision playbook

Only completed bars are used. The engine emits **BUY_CE** (bullish SMC) or
**BUY_PE** (bearish SMC), never real orders. Candidate setups:

- Internal / swing **CHoCH** reversals
- Internal / swing **BOS** continuation retests
- Internal / swing **order-block** retests
- **Fair value gap** retests
- **Equal highs/lows liquidity sweeps**
- **Daily / weekly / monthly level** rejection, reclaim or breakout

Each candidate is scored on the LuxAlgo confluence checklist:
swing structure (16), internal structure (14), coloured trend (6),
premium/discount (12), order block (18), fair value gap (12),
equal highs/lows (5), MTF highs/lows (9), structural R:R room (8) = 100.

A candidate is confirmed when it has ≥3 passing checks and score ≥70.
Tier mapping: A ≥80, B ≥65, C ≥50, D below. Only confirmed A/B calls are
auto-eligible in autonomous paper mode.

## Independence guarantees

- **Sanyam untouched**: no changes to `backend/quant/engine.py`,
  `backend/quant/scalping.py`, Sanyam profiles, settings defaults or existing
  signals. Sanyam history rows default to `engine_mode='sanyam'`.
- **No cross-engine inputs**: `luxalgo.py` never imports the Sanyam pivot/EMA/scalp
  engine, readiness score, strategy board or AI pipeline.
- **Separate signal stream**: `signals.engine_mode` isolates history, latest
  decisions, cooldowns, duplicate checks and `latest_decision` cache per mode.
- **AI disabled in Lux mode**: the Sanyam AI audit layer is skipped; the LuxAlgo
  SMC engine is final and deterministic.
- **Sanyam persona paused in Lux mode**: the dashboard shows the LuxAlgo SMC
  analysis panel instead; persona background calls pause in Lux mode.
- **Independent exits**: paper positions tagged `engine_mode="luxalgo"` keep
  their own structural stop and 2R/3R target; Sanyam's trailing/breakeven/
  profit-ratchet/momentum exits do not modify Lux positions (and vice versa).
- **Shared infrastructure only**: snapshot feed, option pricing, paper broker,
  budget/loss caps and session logs are shared infrastructure, not decision
  logic.
- **API keys, tokens, datasets, chain archive and paper history** are preserved
  when switching modes.

## Dashboard

- **Header**: `ENGINE [SANYAM | LUXALGO SMC]` toggle; Sanyam-only profile/target/
  small-target controls hide in Lux mode and a `LUX SMC · 2R/3R` chip appears.
- **Chart**: in Lux mode Sanyam pivots/EMA/VWAP/OI overlays hide; SMC overlay
  draws premium/discount/EQ, daily/weekly/monthly highs/lows, active order
  blocks, FVGs and equal highs/lows. Toggle with `SMC LEVELS`.
- **Analysis panel**: shows structure, premium/discount gauge, confluence checks
  with pass/fail reasons, active order blocks, FVGs, equal highs/lows and MTF
  levels.
- **Today's Call**: shows LuxAlgo SMC confluence score, rationale, setup and
  contract. Checklist tab shows Lux-specific metrics and checks.

Paper mode, daily lock, token status and App Update remain shared and unchanged.
