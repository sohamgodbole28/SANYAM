# Experienced Trader Review — NiftySignal v1

This is the Step-6 audit: run the system as a daily Nifty options trader, criticise it honestly, then implement the fixes before calling it finished.

> **Update:** the system now has a genuine paper broker and a causal historical practice runner. The signal-only backtest below was the first audit pass; see [PAPER_EVALUATION.md](PAPER_EVALUATION.md) for the paper-account evaluation (real 1m spot for 5 sessions, reconstructed options, next-minute fills, charges, SL/TP, gap-through stops).

All scenario tests below use the deterministic simulator with the **last completed NSE session (11 Dec 2026)** rewound to specific IST times, so the results are reproducible:

```bash
NIFTY_SIM=1 .venv/bin/python - <<'PY'
from backend.services.snapshot import build_snapshot
from backend.quant.engine import generate_signal
for sc in ("trend", "range", "rejection"):
    for tm in ("09:20","10:30","11:30","12:15","13:15","14:15","14:45","15:15"):
        s = build_snapshot(scenario=sc, sim_time=tm, include_news=False)
        sig = generate_signal(s, {"budget":100000,"max_loss_per_trade":3000,
                                  "daily_max_loss":8000,"target_pct":20,"sl_pct":12})
        print(sc, tm, s["spot"]["price"], sig["action"], sig["confidence"],
              (sig.get("setup") or {}).get("name"), sig.get("no_trade_reasons"))
PY
```

---

## Scenario A — Trend day: P → R1 → R2 with put writing

**Expected:** a CE entry when P is reclaimed, with OI confirmation, targeting R1/R2.

**What I found initially**
- The first P breakout fired at 10:45 with a weak 5-minute body and *negative* volume z-score. It scored 72 because the engineered path kept trending, but a real trader would call it a low-quality breakout.
- After the move, the engine had no way to enter an orderly retest. It either chased or missed the middle of the trend.
- The final R2 breakout card appeared at 15:00 — 30 minutes before the close. That is not an executable intraday setup.

**Fixes implemented**
1. ADX + EMA trend-confirmation gate. No fresh breakout while ADX is still warming up; ADX ≥ 20/22 with alignment is required afterwards.
2. Added **Breakout Pullback / Retest** entries: after P/R1 is reclaimed, the first orderly retest with a matching candle enters instead of the breakout candle.
3. Added **closing-hour protection**: later relaxed to no fresh entry inside the last 10 minutes.
4. Breakout continuation family now needs **80/100** (versus 60–62 for retests/rejections).

**After**
| Time | Spot | Result |
|---|---|---|
| 09:20–11:30 | 26,049 → 26,108 | NO TRADE — ADX warming up / no retest yet |
| **12:15** | **26,126** | **BUY CE · NIFTY 26150 CE · confidence 70 · net +12.4% · R:R 1.02** |
| 12:45 | 26,130 | NO TRADE — contract fails reward/risk and charge gates |
| 14:15 | 26,156 | NO TRADE — R2 breakout lacks volume expansion |
| 15:15 | 26,185 | NO TRADE — 15 min to close |

**Critique that remains:** the 12:15 retest targets R2 only ~42 points away, so the 20% net goal cannot be met after a 12% stop; the card caps the target at 12.4% and warns about marginal R:R. That is honest, but a trader may prefer to wait for the R2 breakout (which lacked volume) or use a structural stop. The system chooses not to chase.

---

## Scenario B — Range-bound expiry chop around P

**Expected:** stand aside or take only high-quality rejection/bounce trades at the extremes.

**What I found initially**
- The engine fired alternating P breakouts and breakdowns: CE 13:15 (62), PE 14:15 (71), CE 14:45 (74). Classic whipsaw. Each was a valid-looking candle at P; the simulated path then reversed.
- The `touched` level check was also wrong at first: `high >= support` marked every support below price as "touched", generating phantom bounce cards. Fixed to check the candle range/proximity properly.

**Fixes implemented**
1. **Efficiency ratio + P-crossing count + ADX** chop filter.
2. Chop penalty (−18) for neutral EMA, ADX 15–28 and low efficiency.
3. Hard block when ADX < 20 and P has crossed ≥3 times in 20 bars without a volume surge.
4. Midday (11:30–13:30) needs a multi-sigma volume expansion.

**After**
| Time | Spot | Result |
|---|---|---|
| 09:20–15:15 | oscillation 26,010–26,085 | **NO TRADE all day** (one candidate scored 71 but was below the 80 breakout floor; the rest were blocked by ADX/whipsaw/trend gates) |

**Critique:** this is the correct trader behaviour in a confirmed range. The terminal shows the reason each candidate was rejected instead of silently doing nothing.

---

## Scenario C — False breakout / rejection at R2

**Expected:** a PE entry on a shooting star / bearish engulfing at R2 with a fresh Call OI wall, targeting P.

**What I found initially**
- The rejection happened around 12:45–13:15, but at 13:15 the card was blocked by the generic "late entry >1.8×ATR" guard. For a mean-reversion entry, being 25 points below R2 after a confirmed rejection is the *confirmation*, not lateness.
- The strict "within the proximity band" requirement meant the system missed the follow-through entirely after price left the level.

**Fixes implemented**
1. Mean-reversion cards use a **target-relative late limit** (`max(1.8×ATR, 0.55 × distance-to-target)`), not the breakout limit.
2. Added **post-rejection follow-through**: if R1/R2 was rejected within the last 7 bars with a ≥2-strength bearish pattern and price is now below the level with P still below, generate a valid rejection card.
3. OI wall check uses the nearest high-OI strike, not a far-wing strike; fresh Call writing at the wall adds score.
4. Added breakdown pullback/retest for the second leg.

**After**
| Time | Spot | Result |
|---|---|---|
| 12:30 | 26,168 | NO TRADE — rejection score 33, not confirmed |
| **13:15** | **26,143** | **BUY PE · NIFTY 26150 PE · confidence 66 · 20.0% net after fees · R:R 1.62** |
| 13:45 | 26,126 | NO TRADE — rejection score 43 (move already extended) |
| 14:15 | 26,075 | NO TRADE — late entry (43 pts beyond R1, target nearly done) |
| 14:45 | 26,020 | BUY PE retest (13.9% net, R:R 1.12) — optional second leg |

This is the best-quality card in the three scenarios: a clear level, a confirmation candle, a defending Call wall, an invalidation above R1, and a realistic target at P.

---

## Signal timing, stop noise, charges and UI

### 1. "Are signals firing too late?"
- Early breakouts were being chased after the first 1.5×ATR. Fixed with the late-entry guard.
- The opposite failure was also present: mean-reversion confirmations were rejected as "late". Fixed with a separate target-relative rule.
- Closing-hour entries were removed. Retests now provide a second, better entry instead of chasing the first candle.

### 2. "Is the stop too tight for Nifty's ATR noise?"
- The initial stop was a flat 12% of premium. A 12% premium stop on a 12.8-point 5m ATR can be inside one normal candle.
- `sl_from_risk_and_atr()` now blends the percentage stop with `ATR × |delta| × 1.1`, takes the **wider** stop (never tighter), caps it at 35% of premium, and lets lot sizing absorb the extra risk.
- The card discloses whether the stop is percentage or ATR-blended.
- Backtest exits now include **0.2% exit slippage** so results do not assume perfect fills at the SL/target tick.

### 3. "Are charges eating the 20% target?"
- A minimum premium (`₹55` default) and a **charge-friction gate** (round-trip costs ≤1.5% of deployed premium) prevent low-premium strikes where ₹80–100 of friction dominates.
- The net target is solved iteratively after brokerage, exchange, SEBI, STT, stamp, IPFT and GST — not a gross percentage.
- Cards show the actual net % even when the pivot target caps it below the requested 20%, with a warning.

### 4. "Is the UI cluttered under fast movement?"
- The 3-panel layout was hiding the signal feed at a 1000px viewport. Breakpoint corrected; a Risk Guard overlay was added for widths below 1280px.
- Pattern labels were overwhelming the chart; now only ≥2-strength patterns, max 6 markers, short labels.
- Chart height was overflowing into the option chain (time axis clipped). Fixed with a height-clamped chart and a scrollable center column.
- Duplicate setup cards every minute were spamming the journal. Added a 15-minute same-setup cooldown; the card is reused with a `REUSED #id` chip.
- Fixed a timezone bug where pytz LMT produced `+05:53`; session minutes-to-close were off by 23 minutes, which affected the closing gate. Now normalized to +05:30.

### 5. Risk and journal integrity
- Daily P&L was only counting `CLOSED%` statuses, so target/SL/manual exits did not move the circuit breaker. Fixed to include `TARGET`, `SL`, `MANUAL`.
- The AI risk gate required R:R ≥1.15 while the engine allowed ≥1.0, causing AI to veto cards the engine presented. Aligned: engine rejects R:R <1.0, gate blocks <1.0, and marginal 1.0–1.15 cards get warnings.
- Masked API keys were being sent in the connection-test HTTP header (Unicode error). The backend now resolves the stored key when the UI sends a mask.

---

## Backtest attribution (simulated, deterministic)

20 sessions, one setup per day, net of charges and exit slippage:

| Metric | Value |
|---|---|
| Trades | 12 |
| Win rate | 58.3% |
| Profit factor | 1.53 |
| Net P&L | +₹6,502 |
| No-signal days | 8 |
| Brier score | 0.142 (20 samples; lower is better) |

| Setup | N | Win rate | Net P&L |
|---|---|---|---|
| Breakout Pullback / Retest | 6 | 66.7% | +₹5,533 |
| Resistance Rejection | 6 | 50.0% | +₹969 |

30-session window: 20 trades, 50.0% win, PF 1.20, +₹4,972, 10 no-signal days.

**Honest interpretation:** the retest and rejection families carry the edge; the raw breakout-continuation family was the loss centre and is now gated behind an 80/100 floor. The sample is small and generated by a deterministic simulator with an upward-drift bias on "trend" days. This is validation of wiring and discipline, not evidence of live profitability.

---

## What I would do before trading it

1. Run 20 live/paper sessions on real NSE data and compare the live signal distribution to this simulator.
2. Add a real broker tick feed (Kite/Dhan/Upstox) for true bid/ask depth and option LTP, replacing the REST snapshot.
3. Recalibrate confidence after 50–100 closed paper trades; the current Brier score is based on 20 samples.
4. Add a volatility-surface model for expiry-day gamma/theta so far-OTM cards are priced more precisely.
5. Keep the daily loss circuit breaker on. The system is designed to say "no trade" more often than "buy".
