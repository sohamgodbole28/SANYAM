# Scalping stress test — 14 Dec 2026

## Questions

1. Should the two excluded windows (11:15–13:30 and the shoulders) be traded?
2. Why 3m/5m instead of 1m with the live feed?
3. Which settings and trusted scalping strategies are actually reliable?

## Method

- 23 real Upstox sessions (Aug–Dec 2026), warm-started with the prior session.
- One position at a time (max open 1), actual lab engine, PaperBroker fills,
  full charges, contract gates (ATM / 1-ITM, delta 0.50–0.65, 1 lot).
- Options are real where archived, causally reconstructed otherwise; no futures
  volume in replay (VWAP = spot proxy, volume neutral).
- Chronological split: first half vs second half of trading dates.
- 26-variant matrix plus a confirmed upstox-only run of the promising cells.
- Sample is small. Treat these as screens, not proof.

## 1. Timeframe: 5m wins, 1m does not

| Variant | Trades | Win% | Net | PF |
|---|---:|---:|---:|---:|
| 5m base (doc 17/9, two windows) | 8 | 25.0 | −₹1,623 | 0.61 |
| 3m base | 17 | 29.4 | −₹2,590 | 0.68 |
| 1m base | 23 | 21.7 | −₹2,516 | 0.68 |
| 1m + midday | 28 | 25.0 | −₹2,388 | 0.76 |

1m produces more trades but worse win rate and PF. 3m is between. The live feed
improves fill timing, not signal quality; the document's 3m/5m choice holds, and
**5m is the base**. 1m is available in Settings but not recommended.

## 2. Windows: the midday exclusion was too strict, but only with a wider stop

All-day = 09:25–15:00 (morning + midday + afternoon).

| 5m variant | Trades | Win% | Net | PF | First half | Second half |
|---|---:|---:|---:|---:|---:|---:|
| Base (two windows), stop 9 | 8 | 25.0 | −₹1,623 | 0.61 | −₹833 | −₹790 |
| All-day, stop 9 | 16 | 37.5 | +₹600 | 1.09 | +₹665 | −₹65 |
| All-day, stop 12 | 16 | 50.0 | **+₹2,391** | 1.34 | +₹1,778 | +₹614 |
| All-day, stop 15 | 15 | 53.3 | +₹1,747 | 1.24 | +₹1,194 | +₹554 |
| All-day, stop 20 | 15 | 53.3 | +₹1,520 | 1.20 | +₹496 | +₹1,024 |

Including midday helps only when the stop is widened. The document's ₹8–10 cap
is too tight for option-premium noise: several long trades were directionally
right (`spot` went in favour) but were stopped by a 15–20 point premium swing
before the target.

## 3. Exit plateau and the HTF filter

| 5m all-day variant | Trades | Win% | Net | PF | Max DD | First / second |
|---|---:|---:|---:|---:|---:|---:|
| Stop 12, target 20 | 16 | 50.0 | +₹4,144 | 1.60 | ₹2,781 | +₹2,557 / +₹1,587 |
| Stop 15, target 20 | 15 | 53.3 | +₹3,500 | 1.48 | ₹3,105 | +₹1,972 / +₹1,527 |
| Stop 20, target 20 | 15 | 53.3 | +₹3,272 | 1.44 | ₹2,503 | +₹1,275 / +₹1,998 |
| Stop 15, target 20 + **15m HTF filter** | 10 | 60.0 | **+₹4,167** | **2.10** | **₹1,803** | +₹3,087 / +₹1,079 |
| Stop 12, target 20 + **15m HTF filter** | 11 | 54.5 | **+₹4,298** | **2.07** | **₹1,621** | +₹3,477 / +₹821 |
| Pullback only, stop 15, target 20 | 14 | 57.1 | +₹4,520 | 1.73 | ₹3,105 | +₹1,972 / +₹2,548 |
| Profit lock (6% / 40% giveback) | 15 | 53.3 | −₹349 | 0.94 | ₹3,187 | hurts winners |

The plateau across stop 12–20 and target 20 is more convincing than any single
cell. The 15m EMA alignment filter cuts the drawdown roughly in half and
removes the losing consolidation-breakout trade.

## 4. Setups and sides

- **9/21 EMA pullback** is the edge. **Breakout** was negative in every variant
  tested; with the HTF filter it no longer fires.
- **Opening Range Breakout, VWAP reclaim, Midday Box** added no robust edge in
  this implementation (ORB/VWAP mostly produced the same trades; the midday box
  added losing trades).
- **Sides:** with stop 12/target 20/HTF, shorts are 7 trades, 71% win,
  +₹4,429; longs 3 trades, 33% win, −₹262. Without the HTF filter, longs are
  still negative. The short side carries the result.
- The sample is balanced by day (12 up / 11 down sessions), so this is not simply
  a falling market — put premiums also benefit from volatility expansion, which
  calls do not. The long side needs separate work.

## 5. Honest robustness check

The best cells are positive in both halves, but the profit is concentrated:

| Month | Trades | Net |
|---|---:|---:|
| Sep 2026 | 5 | +₹4,060 |
| Oct 2026 | 1 | −₹973 |
| Nov 2026 | 2 | +₹752 |
| Dec 2026 | 2 | +₹327 |

Total: 10 trades (stop 15 / target 20 / HTF), +₹4,167, PF 2.10, max DD ₹1,803.
Eleven trades with stop 12: +₹4,298, PF 2.07, DD ₹1,621.

**This is not yet evidence of a durable edge.** Ten trades over five months, one
dominant month, short-side concentration, reconstructed options, and a large
multiple-testing surface all apply.

## 6. Decision for the lab

- 5m, all-day window 09:25–15:00.
- Target +₹20, stop ₹12 premium points (stop 12 chosen for the lower drawdown;
  stop 15 is the higher-PF alternative).
- 15m HTF filter ON.
- Pullback + breakout enabled; ORB, VWAP and Midday Box OFF.
- Longs and shorts both enabled.
- 1 lot, full exit, max 1 open position.

Next: forward paper-test this profile and add more sessions; separately fix the
long side (a regime filter or a different long trigger) before calling the
system reliable.
