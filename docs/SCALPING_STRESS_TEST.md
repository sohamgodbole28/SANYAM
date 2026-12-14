# Scalping stress test — updated 15 Dec 2026 (78 real sessions)

## Headline

The first test used 23 imported sessions and produced an optimistic Lab Best
(+₹3,371 / PF 1.27). Importing the remaining **55 real Upstox sessions** from the
same period overturned it. On **78 sessions** the lead configuration is:

- **5m, all-day 09:25–15:00, pullback only, 15m HTF filter, +20 / −15.**
- 75 trades · 41.3% win · **+₹5,170** · PF **1.14** · max DD **₹8,790**.
- CE +₹1,151 (32 trades), PE +₹4,019 (43 trades).
- 54 unseen sessions: −₹225 (PF 0.99) — essentially flat.
- Monthly: Aug −₹1,681, Sep −₹1,486, Oct +₹8,386, Nov −₹130, Dec +₹80.

**This is thin and not a proven edge.** October 2026 carries the result; the
first half of the sample is negative. The system is paper-only and every preset
is labelled as a screen, not a guarantee.

## Method

- 78 real Upstox 1-minute Nifty spot sessions (Aug 19–Dec 14 2026), warm-started
  with the prior session. Every date was fetched from Upstox; 55 were unseen
  during the first tuning pass.
- One position at a time (max open 1), actual lab engine, PaperBroker fills,
  full round-trip charges, contract gates (ATM / 1-ITM, delta 0.50–0.65, 1 lot).
- Options are reconstructed causally on all sessions (no intraday chain archive
  in these datasets); replay has no futures volume, so VWAP uses the spot proxy
  and the volume filter is neutral. Live trading uses real Upstox futures volume.
- Chronological splits (`first` = earliest half of trade dates, `second` = latest)
  and the 23-session tuning set vs 55-session holdout.

## 78-session comparison (5m, all-day, +20 target unless noted)

| Variant | Trades | Win% | Net | PF | Max DD | First / second half | 55-session holdout |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Pullback only + HTF, stop 15** | 75 | 41.3 | **+₹5,170** | **1.14** | ₹8,790 | −₹559 / +₹5,729 | −₹225 / PF 0.99 |
| Pullback only + HTF, stop 12 | 79 | 36.7 | +₹4,567 | 1.13 | ₹8,532 | −₹1,507 / +₹6,075 | −₹1,819 / 0.93 |
| Pullback only, stop 10 | 81 | 33.3 | +₹4,400 | 1.14 | ₹9,498 | −₹4,008 / +₹8,408 | −₹1,552 / 0.93 |
| Pullback + breakout (old Lab Best), stop 12 | 82 | 35.4 | +₹3,261 | 1.09 | ₹8,641 | −₹1,363 / +₹4,624 | −₹2,299 / 0.92 |
| Pullback only, ADX ≥ 18 | 92 | 35.9 | +₹3,789 | 1.09 | ₹8,294 | −₹3,380 / +₹7,169 | −₹3,038 / 0.90 |
| Pullback, stop 10 + ADX ≥ 18 | 96 | 32.3 | +₹3,057 | 1.08 | ₹11,813 | −₹7,094 / +₹10,151 | −₹1,923 / 0.93 |
| Pullback + breakout + ADX18 + stop10 + ORB30 + H2 | 105 | 30.5 | +₹423 | 1.01 | ₹14,502 | −₹9,544 / +₹9,967 | −₹3,754 / 0.87 |
| Document 17/9 baseline | 49 | 30.6 | −₹2,364 | 0.86 | ₹6,829 | −₹4,585 / +₹2,220 | −₹2,529 / 0.79 |

Key overfit warning: the "stop 10 + ADX ≥ 18" cell earned **+₹7,146 / PF 1.83**
on the 23-session screen but collapsed to +₹3,057 / PF 1.08 / DD ₹11,813 on 78
sessions. It is not adopted. The earlier 23-session numbers are kept in git
history only.

## Other strategies stress-tested on 78 sessions

| Strategy (5m, all-day, +20 / −12) | Trades | Win% | Net | PF | Max DD | Notes |
|---|---:|---:|---:|---:|---:|---|
| Pullback long only | 35 | 37.1 | +₹2,071 | 1.13 | ₹7,805 | Sep −₹3,452; 55-session holdout +₹600 |
| Pullback short only | 44 | 36.4 | +₹2,496 | 1.13 | ₹3,865 | 55-session holdout −₹2,419 |
| H2/L2 20-EMA second pullback | 13 | 38.5 | +₹1,103 | 1.25 | ₹1,624 | 10 L2 shorts +₹3,107; 3 H2 longs −₹2,005; holdout −₹1,399 |
| Midday box | 8 | 25.0 | +₹121 | 1.05 | ₹1,376 | noise |
| ORB 15m | 0 | — | ₹0 | — | — | never passed gates |
| VWAP reclaim | 0 | — | ₹0 | — | — | never passed gates |
| ORB 30m | 2 | 0.0 | −₹621 | — | ₹621 | too rare, both stopped |

Ensembles with H2 were worse than the lead alone:

| Ensemble | Trades | Net | PF | Max DD | First half |
|---|---:|---:|---:|---:|---:|
| Lead (pullback stop 15) | 75 | +₹5,170 | 1.14 | ₹8,790 | −₹559 |
| Lead + H2 | 85 | +₹3,580 | 1.08 | ₹10,013 | −₹3,614 |
| Lead + H2 (stop 12) | 89 | +₹3,146 | 1.08 | ₹10,220 | −₹4,393 |

H2 trades took precedence/position slots from pullback and degraded the book, so
H2 and ORB30 remain **off** (available as research toggles in Settings).

## Decision for the lab

- **Lab Best**: 5m, 09:25–15:00, pullback only, 15m HTF filter, +20 / −15,
  longs + shorts, 1 lot, max 1 open position.
- The parallel adaptive engine still evaluates every enabled strategy on every
  scan; the lead profile enables only the strategy that survived the larger
  sample. Other setups are one toggle away and clearly marked research.
- Risk guards: daily loss cap ₹4,000, max 3 consecutive losses, max 10 trades/day,
  hard stop active after entry, stale-feed and token-expiry gates.
- **No positive-profit guarantee is possible.** Forward paper trading should run
  with unchanged settings and the evidence re-evaluated after more sessions.
