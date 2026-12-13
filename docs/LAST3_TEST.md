# Last-3-session paper test — 9–11 Dec 2026

> **Superseded for current builds.** The engine now includes multi-timeframe
> confluence, deterministic sentiment and a reproducibility fix. See
> [STRATEGY_LAB.md](STRATEGY_LAB.md) for the current 7-session, walk-forward and
> synthetic results. The numbers below are kept as a historical record of the
> earlier deterministic-only build.

![Last 3 practice](screenshots/last3-practice.jpeg)

Data: **real Nifty 1-minute spot** imported from Yahoo for 9, 10 and 11 Dec 2026.
Options: **causally reconstructed** (free intraday NSE option-chain history was not
available). Each day has 72 point-in-time decision points (216 total).

The system analyzes first, then the paper broker fills on the **next 1-minute
quote**. Every trade below shows that sequence, e.g. `decision 14:30 → fill 14:31`.

> **No AI was used.** AI is optional audit/veto; the deterministic quant engine
> produced the signals. The paper broker simulated fills; no real order was sent.

## Baseline profile

Default settings: min confidence 62, SL 12%, target 20%, all setups.

| Metric | Value |
|---|---|
| Trades | 4 (2W / 2L) |
| Win rate | 50.0% |
| Net P&L | **−₹866.46 (−0.87%)** |
| Profit factor | 0.82 |
| Max drawdown | ₹6,836.51 (6.75%) |
| Charges | ₹346.46 |
| Avg hold | 31.8 min |
| Signals / taken | 8 / 4 |
| Flat sessions | 1 |

| Date | Decision → fill | Setup | Entry | Net | Result |
|---|---|---|---|---|---|
| 09 Dec | 13:50 → 13:51 | Breakdown Pullback / Retest | PE 25900 | −₹3,026.16 | SL |
| 09 Dec | 14:30 → 14:31 | Support Bounce | CE 25950 | +₹98.31 | Square-off |
| 11 Dec | 10:20 → 10:21 | Support Bounce | CE 25750 | −₹1,666.89 | SL |
| 11 Dec | 11:55 → 11:56 | Support Bounce | CE 25750 | +₹3,728.28 | Target |

## Loss-control profile

SL 15%, disable breakdown-retest.

| Metric | Value |
|---|---|
| Trades | 3 (2W / 1L) |
| Win rate | 66.67% |
| Net P&L | **+₹2,588.47 (+2.59%)** |
| Profit factor | 3.22 |
| Max drawdown | ₹2,597.25 (2.58%) |
| Charges | ₹219.53 |
| Avg hold | 31.3 min |

It removed the 09 Dec breakdown-retest loss and cut the 09 Dec bounce loss, while
keeping the 11 Dec target. Still only three trades.

## “Maximise profit, minimise loss” — sample-optimized profile

Min confidence 66, disable breakdown-retest.

| Metric | Value |
|---|---|
| Trades | **2 (2W / 0L)** |
| Win rate | 100% |
| Net P&L | **+₹3,826.59 (+3.83%)** |
| Profit factor | — (no losses) |
| Max drawdown | ₹1,957.63 (1.94%) |
| Charges | ₹177.41 |
| Avg hold | 40 min |

| Date | Decision → fill | Setup | Entry → exit | Net | Result |
|---|---|---|---|---|---|
| 09 Dec | 14:30 → 14:31 | Support Bounce | CE 25950 · ₹180.1 → ₹179.6 | +₹98.31 | Square-off |
| 11 Dec | 11:55 → 11:56 | Support Bounce | CE 25750 · ₹139.55 → ₹169.1 | +₹3,728.28 | Target |

## Honest verdict

The optimized profile is **not a validated strategy**. It was selected after
looking at the same three days; it works by avoiding the two worst trades and
keeping one good bounce. Two trades and 100% win rate is an in-sample artifact.

- Baseline: negative.
- Loss-control: positive, 3 trades, reasonable drawdown.
- Max-profit: best in-sample, but 2 trades — do not deploy it on this evidence.
- Need at least 20–50 out-of-sample sessions, with real option OI, before tuning.

The imported data is real spot but reconstructed options. This is a test of
decision sequencing, paper fills, charging and risk control — not a claim of live
profitability.
