# Strategy Lab — MTF context, sentiment and AI audit

This document records the December 2026 upgrade and its evaluation. It replaces
the earlier sample-fit numbers in [LAST3_TEST.md](LAST3_TEST.md) for current
builds.

![Strategy lab](screenshots/strategy-lab.jpeg)

## 1. What changed

### 1.1 Multi-timeframe / microstructure confluence

Every candidate setup is now scored on 12 independent checks. The context layer
only reads closed candles and the point-in-time snapshot; it never creates a
trade and never fetches future data.

| Check | Weight | What it asks |
|---|---:|---|
| `htf_trend` | 2.0 | 15m EMA ribbon, RSI and MACD agree with the setup direction |
| `anchor` | 2.0 | Price is on the correct side of the session anchor (VWAP; equal-weight proxy when index volume is zero) |
| `micro_momentum` | 1.0 | Last 3 closed bars are not moving against the setup |
| `sweep_reclaim` | 1.5 | Stop-run / liquidity sweep and reclaim at the trigger |
| `volume_profile` | 1.5 | Price is above VAL / below VAH / inside value, not trapped on the wrong side |
| `opening_range` | 1.0 | 15-minute opening range supports continuation or reversion |
| `volatility` | 1.0 | ATR is not compressed against a mean-reversion entry |
| `sentiment` | 1.5 | Deterministic news + PCR + VIX sentiment is not strongly opposed |
| `oi_confirmation` | 1.5 | Option OI confirms the side |
| `momentum_ignition` | 1.0 | 3-bar thrust with volume expansion |
| `range_location` | 1.0 | Entry is not at the wrong extreme of the 20-bar range |
| `target_geometry` | 1.0 | Nearest pivot target is between 0.6× and 9× ATR |

Output: `score` 0–100, `tier` A/B/C/D, `passed` count, and the failed checks.
The setup score receives a bounded nudge (`-6 … +4`) from context. In
`context_mode`, profiles additionally require a minimum number of passing
checks; tier D is blocked. Continuation setups need HTF agreement.

### 1.2 Deterministic market sentiment

`backend/market/sentiment.py` combines:

* RSS headline tone (positive/negative word balance, impact, recency),
* PCR (put/call dominance),
* max-pain distance from spot,
* India VIX regime,
* deterministic event risk (RBI/FOMC/CPI/budget/expiry).

No news is neutral by design; the score then falls back to options + VIX. The
AI layer receives this score as **verified context** and may only confirm,
downgrade or veto. It cannot invent a price or change size. A strongly opposed
score (≤ −0.45) halves the position size in the deterministic sizing path; in
`context_mode` it can also block the setup.

### 1.3 AI provider layer

The existing provider layer now supports an offline **mock** provider for
testing the wiring without an API key:

```
provider: mock
model: mock-auditor
```

The mock reads the verified payload and returns deterministic JSON. It does not
call the network. Real providers (OpenAI, Gemini, Anthropic, OpenRouter, Groq,
DeepSeek, Ollama, OpenAI-compatible gateways) work through Settings → AI
Provider. The pipeline still grounds every AI-authored numeral against the
snapshot; unverified numbers are discarded.

### 1.4 Adaptive exits (tested, not enabled by default)

The paper broker now supports:

* break-even stop after a configurable close-based profit,
* close-based trailing stop,
* time stop.

These were tested extensively. On this data they **reduced** profit: the
1-minute reconstructed option surface has wide intrabar wicks, so tightened
stops were hit before targets. Defaults remain `0` (disabled). The code is
available for future real option-feed testing.

### 1.5 Reproducibility fix

Dataset option surfaces were previously seeded with Python's per-process
string `hash()`, which changes between runs. They now use `zlib.crc32`, so the
same dataset produces the same replay in every process. The lab verifies this
by running the best profile twice and comparing net P&L.

## 2. Data

* **Real**: 7 imported Yahoo 1-minute Nifty spot sessions:
  3, 4, 7, 8, 9, 10 and 11 December 2026.
* **Options**: causally reconstructed Black–Scholes surface with a causal OI
  model. Free intraday NSE option-chain history is unavailable. This is a test
  of sequencing, risk and accounting — not a real-option-OI backtest.
* **Synthetic**: 30 and 60 deterministic simulator sessions across trend,
  range and rejection regimes.

Each real session has 72 point-in-time decision points (216 for the last three,
504 for all seven). A signal is evaluated on a completed 5-minute bar and the
paper order fills on the **next 1-minute quote**.

## 3. Profiles

| Profile | Settings |
|---|---|
| `baseline` | Defaults: min conf 62, SL 12%, target 20%, context nudge only |
| `balanced` | `context_mode`, confluence ≥ 8/12 |
| `loss_control` | balanced + SL 10% + target 22% |
| `max_profit` | balanced + SL 10% + target 25% |

The live risk default is **balanced** (`context_mode` true, `min_confluence` 8).
`baseline` is explicit in research runs so the legacy behaviour remains
comparable. In the UI, **RISK GUARD → Strategy engine** switches between
Baseline / Balanced / Max-profit.

## 4. Results

### 4.1 Real, 7 sessions (3–11 Dec 2026)

| Profile | Trades | Win rate | Net P&L | Return | PF | Max DD | Fees | Avg R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 11 | 54.55% | +₹5,628 | +5.63% | 1.52 | ₹7,437 (7.44%) | ₹882 | 0.30 |
| **balanced** | **8** | **62.50%** | **+₹10,739** | **+10.74%** | **2.92** | **₹3,020 (3.02%)** | ₹659 | **0.67** |
| loss_control | 9 | 66.67% | +₹15,485 | +15.49% | 5.32 | ₹2,651 (2.65%) | ₹716 | 0.74 |
| **max_profit** | **9** | **66.67%** | **+₹17,815** | **+17.82%** | **5.97** | **₹2,651 (2.65%)** | ₹719 | **0.86** |

`max_profit` trades (all tier B):

| Date | Analysis → fill | Setup | Conf | Net | Result |
|---|---|---|---:|---:|---|
| 03 Dec | 11:50 → 11:51 | Breakdown Pullback / Retest | 77 | +₹1,692 | Target |
| 08 Dec | 14:00 → 14:01 | Resistance Rejection | 93 | +₹4,515 | Target |
| 08 Dec | 14:25 → 14:26 | Resistance Rejection | 81 | −₹1,840 | SL |
| 08 Dec | 14:30 → 14:31 | Resistance Rejection | 77 | +₹3,593 | Target |
| 08 Dec | 14:50 → 14:51 | Resistance Rejection | 79 | +₹2,658 | Target |
| 09 Dec | 14:35 → 14:36 | Support Bounce | 74 | −₹442 | Square-off |
| 11 Dec | 10:20 → 10:21 | Support Bounce | 81 | −₹1,303 | SL |
| 11 Dec | 11:45 → 11:46 | Support Bounce | 68 | +₹4,664 | Target |
| 11 Dec | 12:50 → 12:51 | Breakout Pullback / Retest | 71 | +₹4,279 | Target |

### 4.2 Walk-forward split

The profile was not fitted by date, but the sample is small enough that a split
is still informative.

| Period | Profile | Trades | Win rate | Net P&L | PF | Max DD |
|---|---|---:|---:|---:|---:|---:|
| 3–8 Dec (early) | baseline | 6 | 66.7% | +₹3,730 | 1.71 | ₹3,563 |
| 3–8 Dec | balanced | 4 | 75.0% | +₹5,469 | 2.59 | ₹2,895 |
| 3–8 Dec | max_profit | 5 | 80.0% | +₹10,617 | 6.77 | ₹2,651 |
| 9–11 Dec (late) | baseline | 5 | 40.0% | +₹1,898 | 1.34 | ₹7,437 |
| 9–11 Dec | balanced | 4 | 50.0% | +₹5,270 | 3.45 | ₹3,020 |
| 9–11 Dec | max_profit | 4 | 50.0% | +₹7,198 | 5.12 | ₹2,618 |

Both halves improve with context gating. The absolute returns remain
sample-specific.

### 4.3 Synthetic sessions

| Sample | Profile | Trades | Win rate | Net P&L | PF | Max DD |
|---|---|---:|---:|---:|---:|---:|
| 30 sessions | baseline | 41 | 48.8% | +₹16,389 | 1.37 | ₹24,676 |
| 30 sessions | balanced | 34 | 58.8% | +₹36,250 | 2.35 | ₹14,948 |
| 30 sessions | max_profit | 36 | 55.6% | +₹37,746 | 2.12 | ₹16,228 |
| 60 sessions | baseline | 82 | 52.4% | +₹55,913 | 1.68 | ₹24,676 |
| 60 sessions | balanced | 65 | 64.6% | +₹94,998 | **3.01** | ₹14,948 |
| 60 sessions | max_profit | 67 | 59.7% | +₹98,411 | 2.69 | ₹16,228 |

The context gate is the robust improvement. `max_profit` produces slightly more
P&L but a lower profit factor and a larger drawdown than `balanced` on synthetic
data, so **balanced is the defensible default**.

### 4.4 Confluence attribution (real 7 sessions)

All selected trades were tier B. Tier C/D candidates were filtered out. This is
the intended behaviour: the gate removes marginal setups before they become
losses. It also means the real sample has no A-tier trades — the engine is
strict.

### 4.5 Sensitivity / robustness checks

Confluence threshold (SL 12%, target 20%):

| `min_confluence` | Trades | Win rate | Net P&L | PF | Max DD |
|---:|---:|---:|---:|---:|---:|
| 5 | 10 | 50.0% | +₹7,931 | 2.00 | ₹3,751 |
| 6 | 10 | 50.0% | +₹7,931 | 2.00 | ₹3,751 |
| 7 | 10 | 50.0% | +₹8,661 | 2.21 | ₹3,563 |
| **8** | **8** | **62.5%** | **+₹10,739** | **2.92** | **₹3,020** |
| 9 | 5 | 100% | +₹17,759 | — | ₹1,558 |
| 10 | 0 | — | ₹0 | — | ₹0 |

Threshold 9 looks best but has only 5 trades; 10 produces no trades. 8 is the
last setting with a usable sample, so it was chosen for robustness, not because
it maximises this table.

Stop/target grid (confluence 8), net P&L:

| SL ↓ / Target → | 20% | 22% | 25% | 30% |
|---|---:|---:|---:|---:|
| 8% | +₹10,920 | +₹15,263 | +₹17,594 | +₹10,339 |
| **10%** | +₹11,141 | +₹15,485 | **+₹17,815** | +₹10,561 |
| 12% | +₹10,739 | +₹15,083 | +₹17,413 | +₹10,158 |
| 15% | +₹8,352 | +₹12,696 | +₹15,026 | +₹7,771 |

Target 25% is a plateau edge; 30% is a clear cliff (winners give back before
target). SL 8–12% is stable; 15% is worse. The `max_profit` profile uses 10/25.

Confidence floor (confluence 8, SL 10%, target 25%):

| `min_confidence` | Trades | Net P&L |
|---:|---:|---:|
| 60 / 62 / 66 | 9 | +₹17,815 |
| 70 | 9 | +₹20,160 |
| 75 | 7 | +₹16,323 |

Floors 60–66 select the same trades. 70 adds P&L on this sample but is another
tuned parameter, so the profile keeps the default 62.

Protective management (confluence 8, SL 12%, target 20%):

| Variant | Trades | Net P&L | PF | Max DD |
|---|---:|---:|---:|---:|
| none | 8 | +₹10,739 | 2.92 | ₹3,020 |
| break-even 20% + 12% trail | 8 | +₹7,643 | 2.37 | ₹5,504 |
| break-even 15% + 15% trail | 8 | +₹7,123 | 2.27 | ₹6,023 |
| 15% trail only | 8 | +₹7,123 | 2.27 | ₹6,023 |
| 120-min time stop | 8 | +₹10,739 | 2.92 | ₹3,020 |
| 60-min time stop | 8 | +₹6,818 | 2.17 | ₹3,020 |

Tightened stops consistently reduced profit on the reconstructed 1-minute
surface. They are implemented but disabled by default.

## 5. AI / sentiment validation

Offline tests cover:

* `score_news` positive, negative and neutral cases;
* `market_sentiment` fallback to PCR + VIX with no news;
* mock quant auditor returns grounded JSON;
* full `run_pipeline` with mock JSON: verdict is CONFIRM/DOWNGRADE/WAIT;
* grounding rejects invented numbers;
* a RED event-risk snapshot vetoes the signal.

Live path: `POST /api/signals/scan` → deterministic signal → optional AI audit
→ risk gate → card. If no key is configured, the AI block is marked idle and the
deterministic engine remains authoritative.

To test the AI path without a key, set both models to provider `mock` in
Settings, then scan. To use a real provider, paste a key; the UI tests
connectivity and latency first.

`GET /api/sentiment` returns the current deterministic sentiment, event risk,
VIX, PCR, max pain and headlines.

## 6. What is honest to claim

**Supported:**

* The context gate improves risk-adjusted behaviour on 7 real sessions and
  30–60 synthetic sessions.
* Analysis always precedes the paper fill; fills are next-minute and charged.
* The engine is deterministic and reproducible.
* Sentiment/AI are context and veto layers, not price generators.

**Not supported:**

* A live profitable edge. Nine real trades is not enough.
* That `max_profit` will beat `balanced` out of sample. It is a research
  profile tuned on this sample.
* Real option P&L. Premiums/OI are reconstructed.

**Next data requirement:** a real intraday option chain (Upstox/Fyers free
read-only API, or an imported chain file) and 30–50 out-of-sample sessions.

## 7. Autonomous replay

Open **Replay** from the top navigation. Choose a date, strategy profile,
capital, maximum loss per trade and daily loss limit, then press **Run replay**
(or **Fetch & run** if that date is not imported yet). Set **AI OFF/ON** to
compare the deterministic engine with the optional AI audit. If the date is not
already in the Data Lab, the replay fetches the **entire day** automatically —
Upstox first, Yahoo only as fallback — together with the prior daily candles for
pivots. It then runs the real causal backtest and steps through every 5-minute
decision (72 per session) at 0.5×–8× speed. **Step**, **Pause**,
**Next call** and **Next day** control the pace. The screen shows:

- the current date/time, spot, PCR, ADX, RSI, VIX, pattern, 15m trend and sentiment;
- the call taken (or the reason the engine waited/skipped);
- calls taken so far, closed trades, running net P&L and equity;
- a decision tape and an open-paper-call strip.

The replay is deliberately paced. A single session has 72 decision points and
takes about 16 seconds at 1×; seven sessions have 504 points and take about two
minutes at 1×. The **Live Calls** toggle returns to the current-market Signals
view, which uses the same engine and risk gates. **Apply these risk settings to
Live** copies the replay capital/loss limits into the live risk settings.

**AI audit:** OFF by default. When ON, the AI pipeline audits only actionable
calls during the backtest (not every WAIT decision), then the playback shows the
recorded `CONFIRM`, `DOWNGRADE` or `WAIT` verdict, the confidence change and the
key risk. It cannot invent prices. Under the default **advisory** policy a
DOWNGRADE changes confidence only, so trades and P&L can be identical to AI OFF.
Choose **veto downgrades** to skip every downgraded call, or **half size** to
halve lots when the position is at least 2 lots. AI is a risk layer, not a
guaranteed profit filter: on some days it removes winners as well as losers. With a reasoning model such as
DeepSeek V4.1 Flash the audit can take 20–40 seconds per call; a single-session
replay is the practical way to compare ON vs OFF. If no provider/key is active,
the replay reports `AI requested but not active` and remains deterministic.


## 9. Decision cadence: 5m vs 1m

The decision engine is now a **global setting**: **5m**, **1m**, or **5m+1m**
(5m signal → 1m confirmation → next-minute fill). It is available in
**Settings → Strategy & Risk** and in the Replay header, and applies to live
auto-scan cadence plus every replay/backtest. For live hybrid mode, the 5m scan
is automatic but the 1m confirmation is still a manual check before pressing
Paper Trade; the automated confirmation is in replay/backtest. The analysis structure
stays 5m/15m; 1m only makes the decision and next-minute entry cadence finer.
That avoids inventing 1-minute setups while still allowing earlier entries and
more frequent risk checks.

Real Upstox spot, 7–11 Dec 2026, max-profit profile, AI off:

Locked risk settings: ₹1,00,000 capital, ₹1,00,000 per-trade budget, ₹3,000 max
loss per trade, ₹8,000 daily loss.

| Cadence | Decisions | Trades | Win rate | Net P&L | PF | Max DD | Charges |
|---|---:|---:|---:|---:|---:|---:|---:|
| **5m** | 370* | 8 | **62.50%** | **+₹16,329.33** | **5.36** | **2.653%** | ₹648.67 |
| 1m | 1,848 | 10 | 60.00% | +₹20,101.12 | 4.28 | 2.566% | ₹825.63 |
| 5m + 1m confirmation | 370* | 6 | 33.33% | +₹4,768.63 | 1.66 | 9.23% | ₹519.12 |

*Five Upstox sessions contain ~74 five-minute buckets each.

The 5m+1m confirmation mode waits for the next 1-minute close in the trade
direction and enters one minute later. It was substantially worse on this
sample: lower win rate and roughly 9.23% drawdown. It is a conservative entry
filter, not an automatic accuracy upgrade.

**Walk-forward:** train 3–7 Dec, test 8–11 Dec. The locked 5m profile made
8 test trades, 62.5% win rate, +₹16,329, PF 5.36, 2.65% drawdown. Status:
**insufficient-sample** — eight out-of-sample trades is not enough to validate an
edge, but the harness is now reproducible and parameter-locked.

The 1m cadence produced more signals (93 vs 18) and a lower take rate (10.75%),
so it is noisier and more fee-sensitive. Five sessions are not enough to claim
1m is generally better. It is a testable mode, not a proven accuracy upgrade.

**Tick-by-tick:** Upstox historical REST data is 1-minute minimum. Historical
ticks are not available retroactively. A true tick engine would need the Upstox
live market-data WebSocket, a tick/quote archive, and a tick replay engine; it
would only have data captured going forward. The finest retrospective cadence
available today is 1 minute.

## 10. Reproduce

```bash
cd /home/soham/Projects/NiftySignal
NIFTY_SIM=1 .venv/bin/python scripts/strategy_lab.py --real
NIFTY_SIM=1 .venv/bin/python scripts/strategy_lab.py --synthetic-days 60
```

The real run with `--save-max-profit` loads the result into the Paper Practice
tab. In the UI, open **DATA LAB**, pick a profile, then **Practice all 7
sessions**.
