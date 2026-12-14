# Scalping engine — implementation map (15 Dec 2026)

Source: `Scalping indicators for algo.docx` (project root). This lab build replaces
the pivot setup engine with the document's 9/21 EMA scalping method.

## 1. Chart, data and strikes

| Document rule | Implementation |
|---|---|
| 3m or 5m Nifty **spot** chart for signals | `scalp_timeframe` = `5m` (default) or `3m`; signals use spot candles |
| Nifty **futures** for VWAP and volume (spot has no volume) | Front-month NIFTY FUT resolved from Upstox instruments; intraday 1m futures candles + real volume; VWAP/volume computed from futures |
| EMA 9 and EMA 21 on closes | EMA9/21 on the selected timeframe; warm-started with the prior session so they are live at 09:15 |
| ADX 14 / DI 14 | Computed on the selected timeframe; hard gate ADX ≥ 20 |
| RSI 14 with 60 / 40 bands | Bull RSI ≥ 60, bear RSI ≤ 40 |
| ATR 14 ≥ 12–15 pts | Hard gate ATR ≥ 12 pts (configurable) |
| ATM or 1-strike ITM, delta 0.50–0.65 (0.55 ideal) | Contract chooser accepts only ATM or exactly 1-strike ITM with \|delta\| 0.50–0.65, then prefers 0.55 |
| Expiry day after 13:00 → 1-strike ITM | Enforced when `session.is_expiry_day` and IST ≥ 13:00 |

## 2. Trading windows

- Entries only **09:25–11:15** and **13:30–15:00 IST** (`scalp_windows`).
- Breakout preference **09:25–10:30**; pullback preference **10:00–11:30** and **13:45–15:00** (stored; the hard window is the outer pair).
- No fresh entries in the last 10 minutes.
- Midday 11:15–13:30 is excluded by the hard window.

## 3. Setup A — Breakout (momentum expansion)

| Document step | Implementation |
|---|---|
| Tight consolidation of 3–6 candles above VWAP and both EMAs | Scans 3–6 prior candles; width ≤ `min(40, 0.9×ATR)`; consolidation must sit on the correct side of VWAP/EMA21 |
| 9 EMA > 21 EMA, widening; ADX > 20 rising; RSI > 60 | Gates: EMA alignment + gap ≥ 1.5 pts, ADX ≥ 20, RSI ≥ 60 |
| Strong candle closes above the box high with above-average volume | Last candle body ≥ 55% of range, close beyond the box, futures volume ≥ 1.0× average |
| Avoid chasing a breakout candle > 35–40 points | Rejected when the breakout candle range > 40 pts |
| SL below breakout candle low / 21 EMA; target +₹15–20 | Spot structural stop mapped through delta, clamped 5–9 premium points; target +17 premium points |

## 4. Setup B — EMA pullback (continuation)

| Document step | Implementation |
|---|---|
| Price above/below VWAP; 9 well above/below 21 | VWAP side + EMA gap and slope gates |
| Pullback to the 9 EMA or 9–21 zone without closing beyond the 21 EMA | Last 5 candles: at least one touch of the 9 EMA; all closes held on the correct side of 21 |
| ADX stays > 20–22 | ADX ≥ 20 hard gate |
| RSI dips to 50–55 then hooks above 60 (mirror below 40) | RSI min over the pullback ≤ 60 and current RSI ≥ 60 (mirror for bear) |
| Bullish rejection candle (hammer / engulfing) closing above 9 EMA; enter next candle on break of its high | Named pattern strength ≥ 2 or a strong rejection body closing on the correct side of 9 EMA; entry trigger = rejection candle high/low |
| SL just below swing low / 21 EMA; target +₹15–20 | Structural stop clamped to the 8–10 point cap; target +17 premium points |

## 5. Risk, exits and sizing

| Document rule | Implementation |
|---|---|
| Target +₹15–20 premium points | `scalp_target_points` default **17** |
| Stop ₹8–10 premium points, strictly capped | `scalp_sl_points` default **9**; structural stop is clamped to the cap |
| 1 lot = 65 qty; ₹1 premium = ₹65 | `scalp_max_lots` default **1**; `size_scalp_position` |
| Exit 70–80% at target, trail rest with 9 EMA | For 1 lot the document asks for a full exit (no partial, avoids double brokerage); the engine exits full quantity at +17. Multi-lot trailing is not enabled by default. |
| Risk table: +15 → ~₹915 net; -8 → ~₹580 net | Actual net is computed with the full charge model (`round_trip_charges`) |
| No-trade: flat/intertwined EMA, <40–50 pt range | Hard gates on EMA gap < 1.5 pts and 20-bar range < 40 pts |

## 6. What was removed

- All pivot setups (breakout/breakdown, R1/S1 rejection/bounce, pivot retest) are
  no longer generated. The engine does not read P/R1/R2/S1/S2 for signals.
- Previous-day levels remain only as an optional chart overlay, off by default.
- The 12-check pivot confluence is replaced by the 8-filter scalping checklist
  (EMA, VWAP, ADX, RSI, ATR, futures volume, session window, OI bias).

## 7. Warm-up (critical)

A 5m EMA21 needs 21 bars (~105 minutes), and a 3m EMA21 ~63 minutes. Without
warm-up the entire morning scalp window has no EMA signal. The engine now
prepends the previous session's 1m candles (spot and futures) for indicator
calculation, while VWAP/opening-range/volume stay session-only. Replay datasets
use the previous available dataset for the same warm-up.

## 8. Validation snapshot (78 real Upstox sessions, 15 Dec 2026)

The first 23-session screen was overfit. With 55 additional unseen sessions the
lead profile is 5m, all-day, pullback only, 15m HTF, +20 / −15:

| Variant | Trades | Win rate | Net | PF | Max DD |
|---|---:|---:|---:|---:|---:|
| **Lead: pullback only, +20/−15** | 75 | 41.3% | +₹5,170 | 1.14 | ₹8,790 |
| Pullback only, +20/−12 | 79 | 36.7% | +₹4,567 | 1.13 | ₹8,532 |
| Old lead: pullback + breakout, +20/−12 | 82 | 35.4% | +₹3,261 | 1.09 | ₹8,641 |
| Document 17/9 baseline | 49 | 30.6% | −₹2,364 | 0.86 | ₹6,829 |

Holdout (54 unseen sessions for the lead): −₹225, PF 0.99. Monthly: Aug −₹1,681,
Sep −₹1,486, Oct +₹8,386, Nov −₹130, Dec +₹80. The edge is thin and October-led;
this is a forward-paper screen, not proof of durable profitability. See
`docs/SCALPING_STRESS_TEST.md` and `docs/STRATEGY_RESEARCH.md`.

## 9. Parallel adaptive monitoring

- `evaluate_scalp_detailed()` evaluates every enabled strategy on every scan
  (including the forming candle) and returns candidates + a per-strategy board
  (ACTIVE / BLOCKED / IDLE, side, score, reason).
- `generate_scalp_signal()` uses OR logic (any enabled strategy can trigger),
  tries candidates in score order with contract fallback, marks the chosen
  strategy and publishes `active_strategy`, `strategy_board` and `bar_complete`.
- `signals.py` detects a same-day handoff from the previous persisted BUY's
  `setup_id` to the new one, attaches `strategy_switch_from`, appends a warning
  and logs a `strategy_switch` event. Decision logs keep the board and switch.
- Fast-scan confirmation is keyed by action + setup_id + strike + option_type;
  if the active setup changes before two confirmations, pending is reset and
  logged as `instant_pending_reset`.
- UI: FORMING chip, active strategy name, adaptive-switch note, and the Strategy
  monitor in the Checklist tab. Trace modal shows the same board and switch.

## 10. Caveats

- Replay datasets have no futures volume, so VWAP falls back to a spot equal-weight
  proxy and the volume filter is neutral in backtests. Live uses real futures data.
- The prior-session futures history uses the current front-month contract, so a
  rollover can slightly distort the warm-up VWAP/volume (not the EMA/RSI).
- The document's expiry note says "Thursday"; Nifty weekly expiry is currently
  Tuesday in this environment. The engine uses the actual `is_expiry_day` flag.
- The engine is paper-only. No order endpoint is called.
