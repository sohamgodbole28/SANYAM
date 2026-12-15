# SANYAM Edge — our own intraday algorithm (research notes)

## Why this exists

The 9/21 EMA pullback engine is a **trend-following** method. On 498 real Upstox
sessions (Oct 2024–Dec 2026) it made 535 trades for only **+₹2,640**, PF 1.01,
max DD ₹25,194. It is not a daily-profit engine. The search below looked for a
different statistical behaviour, not another moving-average variation.

## Data and method

- **498 real Nifty 1-minute sessions** from Upstox, Oct 2024–Dec 2026, with the
  prior session's OHLC for warm-up/prior-day levels.
- 5-minute bars; 30-minute displacement = close now vs close six 5m bars ago.
- Event study first (no position limit, to measure the raw edge), then a
  one-position simulator with realistic costs, then the actual option engine.
- Option P&L in the research simulator is approximated as
  `65 × 0.55 × Nifty move − ₹100 round-trip friction`; the actual engine uses
  reconstructed option premiums, delta 0.50–0.65, and full charges.
- No look-ahead: entries are at the next bar's open; exits use subsequent bars.
  The live engine now evaluates the **last completed** 5m bar for these
  strategies.

## The two edges found

### 1. Morning dip reversal (long only)

When Nifty falls **≥0.3–0.4% in 30 minutes between 09:45 and 12:00**, it tends to
mean-revert over the next 1.5–2 hours. This is the opposite of the trend
checklist: price is below VWAP, RSI is often weak, and the setup is deliberately
allowed to fire without the 9/21 EMA/ADX gates.

One-position, long-only, 30m lookback, 24-bar (2h) time exit, no stop in the
research model:

| Drop threshold | Trades | Win% | Mean / trade | Avg / session | PF | Max DD | Both halves | 2024 / 2025 / 2026 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| ≥0.25% | 126 | 57.9 | +₹506 | +₹128 | 1.49 | ₹21.9k | +/+ | +₹794 / +₹451 / +₹440 |
| ≥0.30% | 126 | 54.0 | +₹678 | +₹172 | 1.62 | ₹20.0k | +/+ | +₹1,310 / +₹359 / +₹705 |
| ≥0.35% | 79 | 57.0 | +₹979 | +₹155 | 1.84 | ₹20.9k | +/+ | +₹1,543 / +₹1,083 / +₹676 |
| ≥0.40% | 59 | 64.4 | +₹1,429 | +₹169 | 2.24 | ₹14.0k | +/+ | +₹1,787 / +₹1,493 / +₹1,189 |

Event-level study (all qualifying events, not one position) confirms the hour
effect: 30m drops in the 10:00 hour averaged +₹459 per event; the 11:00 hour
+₹104; 12:00 −₹439; 13:00 −₹796. **Do not buy afternoon dips.**

### 2. Afternoon drive (long only)

In the 13:00 hour, a **≥0.4% 30-minute up-move continues** for the next ~1.5
hours (opposite of the morning behaviour). Event-level, 18-bar hold:

| Window | Trades | Mean / event | Win% |
|---|---:|---:|---:|
| 13:00–13:59, ≥0.4% 30m rise | 87 | +₹1,515 | — |
| 13:00–13:59, ≥0.5% 30m rise | 50 | +₹3,075 | — |
| 12:00–12:59, ≥0.3% 30m rise | 183 | +₹547 | — |
| 14:00–14:59, ≥0.4% 30m rise | 93 | −₹35 | — |

The last-hour effect disappears, so the drive is capped at 14:30.

## Implementation

- `scalp_dip_enabled` / `scalp_drive_enabled` are **off by default**.
- New candidates `_dip_reversal_candidate` and `_afternoon_drive_candidate`
  return long CE only.
- Morning dip: 30m lookback, min drop 0.3%, entry 09:45–12:00, target +80
  premium points (effectively a time exit), wide 40-point stop, max hold 120m.
- Afternoon drive: 30m lookback, min rise 0.4%, entry 13:00–14:30, target +80,
  stop 40, max hold 120m.
- They appear on the same adaptive strategy board and pass through the same
  contract, freshness, spread, expiry, sizing and daily-loss gates.
- They are deliberately **long-only**: the short fade side was negative or
  unstable across 2024–2026.

## Actual option-engine validation (189 sessions, Jan–Dec 2026)

The fast spot/delta model was then checked through the **real engine** with
reconstructed option premiums, real bid/ask quotes, full charges, 1 lot and
target/stop/time exits. This is the number that matters:

| Actual-engine variant | Trades | Win% | Net | PF | Max DD | First / second half |
|---|---:|---:|---:|---:|---:|---:|
| Dip ≥0.3%, stop 40, target 80, 2h hold | 76 | 35.5 | +₹470 | 1.00 | ₹36,843 | +₹12,820 / −₹12,350 |
| Dip ≥0.4%, stop 40, target 80 | 31 | 32.3 | −₹6,445 | 0.87 | ₹20,186 | +₹850 / −₹7,295 |
| Dip ≥0.3%, stop 60, target 80 | 64 | 42.2 | +₹11,779 | 1.13 | ₹36,784 | +₹23,116 / −₹11,337 |
| Dip ≥0.3%, no stop (200), target 200 | 57 | 45.6 | +₹13,507 | 1.16 | ₹47,883 | +₹22,916 / −₹9,409 |
| Dip ≥0.4%, no stop (200), target 200 | 27 | 44.4 | +₹17,151 | 1.39 | ₹28,284 | +₹30,878 / −₹13,727 |
| Afternoon drive ≥0.4%, stop 40 | 18 | 33.3 | +₹5,266 | 1.25 | ₹7,899 | +₹5,759 / −₹493 |
| Dip + drive, wide stop (100), target 200 | 74 | 43.2 | +₹27,746 | 1.27 | ₹55,958 | +₹36,195 / −₹8,449 |

**Conclusion: the fast-model edge did not survive actual option execution
robustly.** Every variant is positive over the mixed 2026 sample because of a
strong first half, and every variant is negative in the second half. The wide
stop needed to keep the reversion thesis alive creates a ₹47k–₹56k drawdown on
a ₹20k account. The strategies are therefore implemented and available as
**research toggles, off by default**, but are **not** wired as the lead profile
and are not presented as a reliable edge.

## What this is not

- **Not a guarantee.** The event study and the actual option walk-forward both
  show regime dependence; the second half of 2026 was negative for every
  SANYAM dip/drive variant.
- The dip rule needs a **wide stop and ~2 hours**. Tight scalping stops destroy
  it; wide stops create unacceptable drawdown on a small account.
- One lot on a ₹20k paper account cannot realistically produce a guaranteed
  ₹1–1.5k every session. Scaling lots scales both profit and drawdown and would
  violate the account's risk limits.
- The live Upstox token must be refreshed before 09:15; no alert can bypass the
  broker's daily token expiry. If it is missing/invalid, the terminal now serves
  the last saved session marked `STALE · NO LIVE DATA` and returns a safe
  `NO_TRADE` (HTTP 200) instead of crashing; all entries stay blocked until the
  token is refreshed.


## Second-half setup finder (added 15 Dec)

Because the morning dip edge failed in the afternoon, the second half now has
its own finder (`scalp_pm_enabled`, off by default):

- **PM Momentum Drive** — 30-minute expansion ≥0.4% in the VWAP direction
  (12:30–14:30, long-only in the current implementation).
- **PM VWAP Reclaim / Breakdown** — completed close back through session VWAP
  with 9/21 EMA alignment and RSI confirmation.
- Fast 498-session research screen: afternoon VWAP reclaim with 90-minute hold
  produced 123 one-position trades, +₹231 mean, PF 1.28, both halves positive;
  afternoon range breakout was rejected (negative).
- **Actual option-engine validation (2026 sessions, 189 days, 1 lot, full
  charges):** 74 trades, 45.9% win, **+₹24,468**, PF **1.36**, max DD ₹11,629,
  first half +₹18,539 / second half +₹5,930 (both positive). This is the first
  afternoon result that held in the actual engine; a one-click profile
  **Second-Half Setup Finder** is now available. It remains paper-only and
  needs a full multi-year/forward check before being treated as proven.
