# Trader / Broker Readiness Review

Review date: 13 Dec 2026  
Scope: Nifty options intraday, single-user, paper-only execution.

## Verdict

The system now covers the core loop a discretionary intraday trader needs:

```text
real market data
  → multi-timeframe analysis
  → deterministic setup + risk gates
  → optional AI audit
  → one clear paper call
  → simulated fill / SL / target / charges
  → journal, replay and attribution
```

It is **ready to be used as a paper-trading and decision-support terminal**. It is
**not ready to send real orders** and it does not yet have a complete historical
option-OI archive. Those are explicit boundaries, not hidden assumptions.

## What a trader gets

### 1. Market truth

| Item | Status |
|---|---|
| Nifty spot 1m | Upstox live / historical |
| India VIX | Upstox, Yahoo fallback |
| Option chain | Upstox live, 118 strikes typical |
| OI / PCR / max pain | Upstox real chain |
| Bid / ask / spread | Upstox chain |
| Greeks / IV | Upstox chain |
| Prior day / week pivots | Real daily candles |
| News / event risk | RSS + maintained calendar |
| Source labeling | Upstox / NSE / Yahoo / dataset / stale |
| Stale-data handling | Last real snapshot only; no silent simulator |
| Chain archive | Real chain captured locally every 5 min while live |

### 2. Decision engine

- Six pivot/pattern setups plus retest families.
- 1m / 3m / 5m / 15m context.
- VWAP/anchor, EMA ribbon, ATR, RSI, MACD, ADX.
- Volume profile, opening range, range position, sweep/reclaim, momentum ignition.
- Deterministic sentiment from news + PCR + VIX + event risk.
- Confluence gate with A/B/C/D tiers.
- Global decision engine: **5m**, **1m**, **5m+1m confirmation**, or any custom 1–15m cadence.
- Every call and WAIT row has a full decision trace: execution, rationale, all 12 confluence checks, market context, AI audit and 1m confirmation.
- AI audit: CONFIRM / DOWNGRADE / WAIT, with grounding and no price invention.

### 3. Risk

- Capital, per-trade budget, max loss per trade, daily loss lock.
- Position sizing from premium, stop distance and charges.
- One open paper position at a time.
- Stop/target checked intrabar; SL before TP; gap-aware exits.
- 15:20 square-off.
- Spread, liquidity, premium, expiry, event and charge gates.
- Optional 1:1 rupee reward/risk target (lot-rounded; capped by the next pivot).
- Optional profit ratchet: arms after a prior-close gain, then trails a floor that gives back only a share of peak gain and never falls below entry.
- Optional momentum exit: completed 1m/3m/5m/15m flow must oppose the position, clear a score gate, and the trade must have a profit buffer.
- Optional break-even/trailing/time stop (off by default; tested negative on reconstructed options).
- Live exit monitor every 5–60s (default 10s); replay evaluates once per completed 1m bar.
- Behavioural tail guards: max 6 trades/day, stop new entries after 3 consecutive losses, and a manual **Stop for today** kill switch in the header.
- Guard state is visible: lock reason, trades today and current loss streak.
- AI audit capped per replay (default 4 calls / 240s) so reasoning models cannot appear stuck.
- Full-screen 5-second BUY/SELL alert with sound (honours the sound-alert toggle).

### Exit-policy evidence (5 real Upstox sessions)

| Policy | Trades | Net P&L | PF | Max DD |
|---|---|---|---|---|
| Hard SL/TP only (default) | 8 | ₹16,329 | 5.36 | 2.65% |
| Profit lock 20% / give back 50% | 8 | ₹14,077 | 4.76 | 2.71% |
| 20% lock + 3m momentum exit (+8%) | 8 | ₹14,220 | 4.79 | 2.71% |
| 3m momentum exit (+8%) | 8 | ₹14,220 | 4.79 | 2.71% |
| 1m momentum exit (+5%) | 8 | ₹4,042 | 2.08 | 3.27% |

Early exits did not improve this small sample; winners retraced before reaching
target. Defaults therefore remain the hard stop/target, with the ratchet and
momentum exits available as explicit presets. This is not a walk-forward proof.

### Behavioural guard evidence (same 5 sessions)

| Guard | Trades | Net P&L | Result |
|---|---|---|---|
| Default 6 trades/day, 3-loss pause | 8 | ₹16,329 | unchanged |
| 2 trades/day | 5 | ₹5,721 | profits cut |
| Pause after 1 loss | 4 | ₹773 | edge cut |

The default guards are deliberately loose so they do not cut the validated edge.
They exist to stop a future 30-trade day or a revenge spiral, not to filter
normal setups.

### 4. Execution

- Genuine paper broker with cash, positions, orders, fills and P&L.
- Next-minute paper fills.
- One tick slippage.
- Full Indian F&O charge schedule.
- No broker order endpoint. No accidental live execution.

### 5. Journal and evaluation

- Every signal, decision, skip reason and fill is stored.
- Trade P&L, R multiple, MFE/MAE, capture ratio, charges.
- Setup attribution, confidence calibration, confluence attribution.
- Causal replay with 5m / 1m / hybrid cadence.
- AI audit trail and decision confidence changes.
- Shadow tracker for skipped signals.

## Real Upstox evaluation

Five real Upstox spot sessions, 7–11 Dec 2026. Max-profit profile, ₹1,00,000
capital, ₹1,00,000 budget, ₹3,000 max loss/trade, ₹8,000 daily loss.

| Cadence | Trades | Win rate | Net | PF | Max DD | Charges |
|---|---:|---:|---:|---:|---:|---:|
| **5m** | 8 | 62.50% | +₹16,329.33 | **5.36** | **2.653%** | ₹648.67 |
| 1m | 10 | 60.00% | +₹20,101.12 | 4.28 | 2.566% | ₹825.63 |
| 5m + 1m confirmation | 6 | 33.33% | +₹4,768.63 | 1.66 | 9.230% | ₹519.12 |

**Recommendation:** keep **5m** as the production default. 1m is a research mode;
hybrid confirmation was too conservative on this sample.

## Remaining gaps

1. **Historical option OI.** Upstox exposes the current chain only. The new local
   chain archive solves this going forward, not retroactively. Five-day backtests
   still use reconstructed option premiums/OI.
2. **Real order execution.** Intentionally absent. Adding it requires broker
   order APIs, order-state reconciliation, partial fills, rejections and a
   separate live-risk sign-off.
3. **Tick data.** Upstox historical REST is 1-minute minimum. Tick replay needs a
   live WebSocket recorder and an archive.
4. **Automated live hybrid confirmation.** Replay/backtest automate the 1m
   confirmation; live hybrid still needs a manual confirmation click before
   Paper Trade.
5. **Multi-index / sector breadth.** Nifty-only. Bank Nifty, sector indices and
   FII/DII flows are not part of the core.
6. **Order-book depth.** Only top-of-book bid/ask and quantities are used.
7. **Tax / regulatory reporting.** Not a tax ledger.

## Locked scope

The following are now considered **locked core functionality**:

- deterministic signal generation and scoring
- global 5m / 1m / hybrid mode
- risk gates and paper broker accounting
- Upstox live + historical spot data
- real live option chain
- stale-data fail-closed behaviour
- chain archive capture
- AI audit as confirm/downgrade/veto only
- paper-only execution

Future changes should be limited to data quality, broker execution (if explicitly
approved), monitoring and out-of-sample validation. New setup families should not
be added without a walk-forward test.

## Daily operating checklist

1. Open the app and confirm source = **Upstox Live**, not SIM/STALE.
2. Confirm **Test Upstox** is green.
3. Confirm the chain archive shows today’s snapshots.
4. Check event risk and India VIX.
5. Use the Signals view; do not chase a call outside its entry zone.
6. Paper-trade only after the signal, stop and size are visible.
7. At the end of the day, export/retain the practice result.
8. If the feed is stale, do not trade; wait for real data.
