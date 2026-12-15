# Scalping strategy research & stress tests (15 Dec 2026)

## What the external evidence says

| Strategy | Source / test | Result |
|---|---|---|
| **Opening Range Breakout (ORB)** | TheAlgoBench, NIFTY futures 2022–2026, 18 settings, full costs | Best setting +0.8 pts/trade after 2-pt cost; no setting statistically significant; rejected. |
| **30-min ORB, 2:1 RR** | IntradayLab, Nifty spot 2017–2026, 2,122 trades | 48.7% win, PF 1.23, +91.6% gross (no costs); wide ORB >40 pts and short side drove profit; exit 14:30. |
| **VWAP pullback / EMA+VWAP** | ripbacktest NQ 2020–2026, 21,775 trades; cbailey 5.5-year test | −$16.43/trade after costs; +0.001R before costs, −0.027R after. |
| **VWAP band RSI mean reversion** | QuantsApp NIFTY futures, 186 trades | 42% win, −₹91,368 before costs, PF 0.77. |
| **TTM / Bollinger squeeze breakout** | QuanterLab, 20 years S&P 500, 36 settings | Breakout Sharpe −0.28; calm follows calm, squeeze adds little. |
| **Al Brooks H2/L2 20-EMA pullback** | Brooks trading course / price action doctrine | Credible second-pullback framework; not a statistical guarantee. |
| **Linda Raschke Street Smarts** | Opening range, 80-20, Turtle Soup, 20-EMA pullback | Turtle Soup failed a 16-year test; ORB thin after costs. |

Conclusion from the literature: most retail scalping setups are thin or negative
after costs. Nothing justifies "guaranteed profit".

## Honest sample correction — 23 sessions were not enough

The first pass used 23 imported Upstox sessions (Aug–Dec 2026) and looked
encouraging (Lab Best: +₹3,371, PF 1.27). We then imported the missing 55 real
Upstox sessions for the same period and re-ran everything on **78 sessions**.

**The 23-session winner did not survive.** On the 55 sessions that were not used
for selection, every tuned variant lost money:

| Variant (5m, all-day, +20 unless noted) | Trades | Win% | 78-session net | PF | Max DD | 55-session holdout net / PF |
|---|---:|---:|---:|---:|---:|---:|
| **Pullback only + HTF, stop 15 (lead)** | 75 | 41.3 | **+₹5,170** | **1.14** | ₹8,790 | −₹225 / 0.99 |
| Pullback only + HTF, stop 12 | 79 | 36.7 | +₹4,567 | 1.13 | ₹8,532 | −₹1,819 / 0.93 |
| Pullback only, stop 10 | 81 | 33.3 | +₹4,400 | 1.14 | ₹9,498 | −₹1,552 / 0.93 |
| Pullback + breakout + HTF (old "Lab Best") | 82 | 35.4 | +₹3,261 | 1.09 | ₹8,641 | −₹2,299 / 0.92 |
| Pullback only, ADX ≥ 18 | 92 | 35.9 | +₹3,789 | 1.09 | ₹8,294 | −₹3,038 / 0.90 |
| Pullback only, stop 10 + ADX ≥ 18 | 96 | 32.3 | +₹3,057 | 1.08 | ₹11,813 | −₹1,923 / 0.93 |
| Pullback + breakout + ADX 18 + stop 10 + both research setups | 105 | 30.5 | +₹423 | 1.01 | ₹14,502 | −₹3,754 / 0.87 |
| Document 17/9 baseline | 49 | 30.6 | −₹2,364 | 0.86 | ₹6,829 | −₹2,529 / 0.79 |

The "stop 10 + ADX 18" cell that looked best on the 23-session screen (+₹7,146,
PF 1.83) collapsed to +₹3,057 / PF 1.08 / DD ₹11,813 on 78 sessions. That cell
was overfit and is **not** adopted.

All variants show the same chronological pattern: negative in Aug–Sep 2026,
positive in Oct–Dec 2026. Pullback-only + HTF with stop 15 is the least-fragile
configuration: both CE (+₹1,151) and PE (+₹4,019) are positive, it avoids the
losing breakout setup (4 trades, −₹2,157 in the old profile), the 54 unseen
sessions are close to flat (−₹225, PF 0.99) instead of clearly negative, and it
keeps a normal stop within the original 12–15 point plateau. October 2026
(+₹8,386) still carries the result. Its edge is **thin and unproven**.

## Our parallel strategy engine

Every enabled strategy is evaluated independently on **every scan** (including
the live forming 5m candle) and returns candidates in the same schema. The
engine:

1. collects all candidates (OR logic: any strategy can trigger);
2. drops blocked/invalid ones;
3. tries the candidates in score order and uses the first one with a valid
   ATM/1-ITM contract (OR fallback — a rejected top strike no longer kills the call);
4. publishes a **strategy board** (ACTIVE / BLOCKED / IDLE per strategy, score,
   side, reason);
5. detects a **strategy switch** when the active setup changes from A to B on the
   same day and logs `strategy_switch` in the day's events; the call card, trace
   and decision log show the switch;
6. paper entries use two consecutive fast-scan confirmations (3–5s apart) in
   autonomous mode, so a forming-candle flicker does not become an order and a
   pending confirmation is reset when the active strategy changes.

## Research setups added (behind flags, default OFF)

| Setup | Code | 78-session behaviour |
|---|---|---|
| ORB 30m (range ≥ 40, gap ≤ 0.8%, one trade/day) | `scalp_orb30` | Only 2 trades in 78 sessions, both stopped, −₹621. Too rare and no edge. |
| H2/L2 second pullback at 20 EMA | `scalp_h2` | Standalone: 13 trades, 38.5% win, +₹1,103, PF 1.25, DD ₹1,624. But 10 shorts carried +₹3,107 and the 3 longs lost −₹2,005; the 7 unseen sessions lost −₹1,399. |
| Midday box | `scalp_midday_box` | 8 trades, 25% win, +₹121, PF 1.05 — noise. |
| ORB 15m / VWAP reclaim | `scalp_orb`, `scalp_vwap` | 0 trades under the current gates on 78 sessions (redundant/filtered out). |
| Breakout (9/21 momentum expansion) | `scalp_breakout` | 4 trades, −₹2,157 on 78 sessions; removed from the lead profile. |

Adding ORB30/H2 to the old ensemble lowered net from +₹3,261 to +₹1,218 and to
+₹423 when combined with the overfit stop-10/ADX-18 cell. Adding H2 to the lead
profile also lowered net from +₹5,170 / PF 1.14 / DD ₹8,790 to +₹3,580 / PF 1.08
/ DD ₹10,013 (stop 15) and +₹3,146 / PF 1.08 / DD ₹10,220 (stop 12). These
setups stay **off** by default and remain available as research toggles in
Settings.

## Reliability position (no guarantee)

- This is a paper-trading signal system with hard risk gates: 1 lot, 1 open
  position, +20/−12 premium points, daily loss cap (₹4,000), max 3 consecutive
  losses, max 10 trades/day, feed-freshness gate, and a hard stop that remains
  active after entry.
- Options can gap through the stop; the stated loss cap is a normal-condition
  target, not a guaranteed maximum.
- Out of sample (55 unseen sessions) the lead profile is flat-to-negative
  (−₹225, PF 0.99); stop 12 was −₹1,819. The 78-session positive result is
  carried by Oct 2026 (+₹8,386). This is a screen for forward paper trading,
  **not evidence of a durable edge**.
- **No system can guarantee positive profit.** The engine is built to avoid bad
  trades, cap losses, and keep every decision auditable — not to promise returns.


## SANYAM dip/drive research — actual option validation (15 Dec 2026)

A 498-session event study found morning 30m down-moves mean-revert and
13:00-hour up-moves continue. Added as `scalp_dip_enabled` and
`scalp_drive_enabled` (off by default). The actual option-engine validation on
189 sessions in 2026 did not confirm a robust edge: every variant was negative
in the second half, and the wide-stop version needed to preserve the reversion
thesis produced ₹28k–₹56k drawdowns. See `docs/SANYAM_EDGE.md` for the full
table. They remain research toggles, not the lead profile.
