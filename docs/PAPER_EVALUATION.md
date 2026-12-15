# Paper Broker + Causal Practice — Evaluation

> **Historical engineering review.** The broker/accounting findings still hold,
> but the strategy numbers predate the multi-timeframe context and sentiment
> upgrade. See [STRATEGY_LAB.md](STRATEGY_LAB.md) for current results.

This is the review of the **genuine paper-trading provider** wired into NiftySignal and the **point-in-time historical practice** run through that same provider.

The short version: the broker works end-to-end (order → fill → position → charge → mark → SL/TP → close → cash/realized P&L). The strategy is narrowly positive on the real-spot window and positive on the simulator, but the real sample is only five sessions and the options are reconstructed. Treat this as engineering validation, not proof of live edge.

![Paper practice lab](screenshots/practice-lab.jpeg)

---

## 1. What was built

### Paper broker (`backend/paper/broker.py`)
A separate SQLite-backed account (`data/paper.db`, book `live`) with:
- cash, starting capital, realized P&L, equity
- market/limit orders, order status, fills, charges
- one long option position at a time (configurable by API; practice enforces it)
- entry at **ask + 1 tick**, exit at **bid − 1 tick**
- full Indian F&O charge schedule per leg
- SL / TP monitoring, intrabar gap-aware exits, 15:20 MIS square-off
- MFE/MAE tracking and per-order audit trail
- no naked shorts — sell orders only close an existing long
- no real order endpoint

Verified with a real UI cycle:
1. Take a signal → market buy 130 qty at ₹142.35 (2 lots × 65).
2. Broker debits ₹18,506 premium + ₹31.93 entry charges.
3. Mark-to-market against the chain.
4. Close at bid ₹142.05 → ₹49.82 exit charges → net realized **−₹120.75**.
5. Cash/equity/realized and the order ledger update consistently.

![Paper account](screenshots/paper-account.jpeg)

### Causal replay (`backend/replay/session.py`)
For every decision minute, the snapshot contains only information knowable then:
- 1m spot candles sliced to `t`; 3m/5m/15m resampled from the visible slice
- prior-session OHLC/pivots (known before the open)
- option chain evolved forward from opening OI using only realised returns up to `t`
- IV from prior VIX + realised volatility up to `t`; option prices via Black-Scholes with fractional time-to-expiry
- news filtered by `published <= t`; VIX uses prior close; event calendar is known in advance
- day high/low computed from visible candles only
- `meta.replay.bars_visible`, `info_cutoff`, and `lookahead:false` attached to every snapshot
- option intrabar OHLC reconstructed by repricing the underlying bar's O/H/L/C (the paper broker never sees the spot bar as an option bar)

### Execution model
- Decision on a **completed 5-minute close**
- Fill on the **next 1-minute quote** at ask/bid + 1 tick
- Position sizing from the signal card (Nifty 65 lot)
- SL checked before TP; gaps fill through the stop
- No pyramiding; configurable max open positions; 20-minute same-setup cooldown
- MIS square-off at 15:20 IST
- Full charges on both legs
- Daily loss lock from realised paper P&L

### Data provenance
| Source mode | Spot | Options | News | VIX |
|---|---|---|---|---|
| `simulator` | deterministic causal session | causal reconstructed | generic, time-filtered | session value |
| `real` / `auto` | **real Yahoo ^NSEI 1m** for last ~7 sessions | causal reconstructed | none (historical headlines not available) | prior close |
| older dates in `auto` | simulator | causal reconstructed | generic | session value |

Free intraday NSE option-chain/OI history is not available. The option surface is therefore **reconstructed**, not a replay of actual option ticks. Initial OI uses prior-session pivot walls and a deterministic base, then evolves causally. This is the main limitation of the evaluation.

---

## 2. Results

### A. Real spot, 5 sessions (7–11 Dec 2026)
Source: 5/5 sessions real Yahoo Nifty 1m; options reconstructed causally.

| Metric | Value |
|---|---|
| Trades | 8 |
| Win rate | 50.00% (4W / 4L) |
| Net P&L | **+₹614.04** |
| Return on ₹1,00,000 | **+0.61%** |
| Profit factor | 1.06 |
| Expectancy | +₹76.75/trade |
| Average R | 0.05R |
| Max drawdown | ₹7,466.81 (7.22%) |
| Charges paid | ₹650.21 |
| Avg hold | 31.1 min |
| Signals / taken | 22 / 8 (36.36%) |
| Flat sessions | 1 |
| Gap-through stops | **2** |
| Winner MFE capture | 0.66× |
| Point-in-time decisions | 360 |

Daily:

| Date | Source | Signals | Taken | Trades | Net P&L | Nifty move |
|---|---|---|---|---|---|---|
| 07 Dec | REAL | 4 | 1 | 1 | −₹1,814 | 98,186 |
| 08 Dec | REAL | 10 | 3 | 3 | +₹3,275 | 101,461 |
| 09 Dec | REAL | 5 | 2 | 2 | −₹2,909 | 98,553 |
| 10 Dec | REAL | 0 | 0 | 0 | ₹0 | 98,553 |
| 11 Dec | REAL | 3 | 2 | 2 | +₹2,061 | 100,614 |

Per setup:

| Setup | N | Win rate | Net P&L |
|---|---|---|---|
| Resistance Rejection | 4 | 50% | +₹1,461 |
| Support Bounce | 3 | 66.7% | +₹2,276 |
| Breakdown Pullback / Retest | 1 | 0% | −₹3,123 |

### B. Deterministic causal simulator, 20 sessions
| Metric | Value |
|---|---|
| Trades | 23 |
| Win rate | 52.17% (12W / 11L) |
| Net P&L | **+₹12,946.68** |
| Return | +12.95% |
| Profit factor | 1.55 |
| Expectancy | +₹562.90/trade |
| Avg R | 0.33R |
| Max drawdown | ₹15,117.01 (14.78%) |
| Charges | ₹1,860.32 |
| Avg hold | 53.5 min |
| Signals / taken | 68 / 23 (33.8%) |
| Flat sessions | 7 |
| Gap-through stops | 2 |
| Winner MFE capture | 0.91× |
| Point-in-time decisions | 1,440 |

Per setup:

| Setup | N | Win rate | Net P&L |
|---|---|---|---|
| Breakout Pullback / Retest | 7 | 85.7% | +₹14,846 |
| Bearish Pivot Breakdown | 3 | 100% | +₹7,043 |
| Resistance Breakout Continuation | 2 | 0% | **−₹3,836** |
| Resistance Rejection | 11 | 27.3% | **−₹5,106** |

The simulator result is strongly driven by the retest family. The rejection family was the loss centre. Filtering rejection to confidence ≥80 improves the simulator to +₹20,784 / 76.9% / PF 4.22 and the real sample to +₹3,095 / 60% / PF 1.65. But a threshold of 78 turns the real sample to −₹1,774. **That sensitivity is noise, not edge.** The default 62 was left unchanged; collect 30–50 sessions before tuning.

---

## 3. Decision audit

### What the engine saw at entry
Each practice trade stores the exact point-in-time information:
- spot, VIX, session phase
- PCR, max pain, support/resistance OI walls
- nearest Fibonacci level and distance
- ADX, ATR, RSI, VWAP, EMA alignment, volume z-score
- latest candlestick pattern, event risk, feed label
- `bars_visible` and `info_cutoff`

The UI exposes the latest entry's information under **Execution & data provenance**. Tests assert that a 09:44 snapshot contains no later candles or headlines.

### What the decisions did well
- **Retest entries** are the most consistent edge: 85.7% in simulation, 50% in the small real sample, with +₹16.4k simulated.
- **Exit discipline** is good: winners captured 0.89–0.93 of their maximum favourable excursion. Targets are not being cut early.
- **Risk filtering works**: configurable max open positions, daily loss lock, spread/charge gates, price-ran-away checks. In the real 5 sessions, 1 signal was rejected because price left the entry zone, 12 were skipped because a position was already open and 1 hit the same-setup cooldown.
- **No-trade discipline**: 8 of 20 simulated sessions and 1 of 5 real sessions produced no trade.

### What needs attention
1. **Gap risk is real and exceeds the stated max loss.** Two real trades lost −19.4% and −17.5% against a nominal 12% stop. Both were option positions that gapped through the stop (one was a day-before-expiry PE). The broker's fill model is correct; the *sizing* assumes the stop is a hard floor, which options do not guarantee. Recommendation: size with a 1.5× stop stress for expiry-eve/low-premium options, or skip those cards.
2. **Rejection setups are inconsistent.** 22% win rate in the 20-session simulation, 50% in 5 real sessions. The sample is too small to justify a threshold change; collect 30–50 live/paper sessions before tuning.
3. **One-position discipline caps the sample.** 44 of 68 simulated signals and 12 of 22 real signals were skipped because a position was open. This is intentional (no pyramiding), but it means the evaluation measures a narrow slice of signals. A future variant could allow a second independent position or exit-and-reverse.
4. **Late-day entries.** Several fills occur between 14:00 and 14:50. Some are valid continuation/retest entries; theta is material. The 15:20 square-off and <30-minute entry block cap the worst of it, but a 14:30 no-new-entry rule deserves a separate test.
5. **Execution drag is small in rupees but large relative to the real edge.** Charges totalled ₹650 on 8 real trades against a net +₹614 — gross P&L was about ₹1,264, so fees consumed roughly half the gross edge. The simulated window paid ₹1,860 against +₹12,947. Low-premium/high-frequency trading will not survive this; keep the premium/friction gates and consider fewer, higher-conviction trades.
6. **Confidence is not calibrated.** The causal 20-session practice produced a Brier score of **0.297** (target <0.20); the 80–89 bucket won only 33% while the 90–100 bucket won 100% on two trades. Treat the score as a ranking, not a probability. Recalibrate only after 50+ live/paper trades.
7. **The option surface is reconstructed.** OI/IV levels are plausible and causal, but not the actual NSE chain. A real historical option feed is the single biggest upgrade for a credible backtest.

---

## 4. How to reproduce

Backend + terminal running, then:

1. Open **PAPER PRACTICE** in the bottom drawer.
2. Choose:
   - `Deterministic simulator (causal)` for 20/30 sessions, or
   - `Real spot 1m (last ~7 sessions)` for 5 sessions.
3. Set starting cash and **Run practice**.
4. Inspect:
   - net/return/win/PF/expectancy/avg R/max DD/gap stops/win capture
   - equity curve and daily table
   - every trade with entry, exit, R, MFE, reason
   - per-setup edge, skip reasons and entry-time information
   - data provenance and the no-lookahead policy

API:

```bash
curl -X POST http://127.0.0.1:8010/api/practice/run \
  -H 'content-type: application/json' \
  -d '{"source":"real","days":5,"starting_cash":100000}'

curl http://127.0.0.1:8010/api/practice/latest
curl http://127.0.0.1:8010/api/paper/account
```

## 5. Verdict

The **paper provider is genuine enough to evaluate execution and P&L**: it has a real cash account, orders, fills, charges, positions, marks, protective exits and a trade ledger. The **replay is causally correct** and exposes only point-in-time information; this is enforced by tests. The strategy is narrowly positive on the real-spot window and positive on the simulator window but the real sample is five sessions and the options are reconstructed. The honest conclusion is **promising, not proven** — and the gap-through-stop finding is a concrete risk that must be handled before scaling size.

## 15 Dec live log audit — gross vs effective P&L

Paper broker fills BUY at ask + 1 tick and SELL at bid − 1 tick, and deducts
full statutory + brokerage charges on both legs. Audit of the 15 closed live
paper trades today: gross P&L **+₹1,345.50**, total charges **₹819.46**
(avg ~₹54.6 per round trip), net realized **+₹526.04**. By 12:52 gross was
+₹783.25 but charges had already consumed ₹486.16 → net **+₹297.09** — the
"₹800 gross looked like ₹300 net" effect. Examples: #22 gross +₹334.75 / net
+₹282.96 (charges ₹51.79); #26 gross +₹295.75 / net +₹241.47 (₹54.28);
#27 gross +₹74.75 / net +₹19.10 (₹55.65); #17 +₹61.75 / net +₹7.35 (₹54.40).
Realized P&L is net of charges (not a formula bug). Closed-trade cards and
SELL alerts now show Gross / Charges / Net explicitly.
