# UI & tested profiles (15 Dec 2026)

## What is on screen

**Header** — brand, Nifty spot, market status, feed chip, fast-scan toggle,
active profile, and the three views. On expiry days an **EXPIRY** chip explains
the contract/theta rules; when the Upstox token will expire before the next open
a **REFRESH TOKEN / TOKEN EXPIRED** chip appears (tokens expire daily at 03:30
IST). The preset menu shows each profile's tested evidence and a clear
"screen, never a guarantee" footnote.

**Signals**
- Chart: 5m Nifty spot with EMA 9/21 and session VWAP, call/decision markers.
  ADX / RSI / ATR readout. Timeframes 1m/3m/5m/15m. Click a candle for OHLC.
- Today's Call: action, contract + active strategy name, confidence/readiness,
  entry/stop/target, **FORMING** chip while the live candle is still open,
  **Why** (hypothesis, adaptive-switch note, rationale, invalidation),
  **Checklist** (strategy monitor board + 8 scalp filters + market facts),
  **History** (setup name + SWITCH marker; click any row for its full trace).
- Strategy monitor (Checklist tab): every enabled strategy on every scan with
  ACTIVE / BLOCKED / IDLE, side, score and a CALL marker on the chosen setup.
  A note explains that the next valid strategy can take over on any scan.
- Paper trading buttons and the day/open/equity strip.

**Replay** — pick a date and a tested profile, run the same engine through the
paper broker, step through every decision including WAIT rows, with full trace.

**Paper** — four tabs:
- **Account**: session wallet, equity, open positions, orders, closed trades.
- **Sessions**: day-wise decisions, orders, feed snapshots and events. Every
  file stays on disk under `data/sessions/<date>/`.
- **Backtest**: run a tested profile over the imported sessions.
- **Data**: import sessions and manage the dataset store / chain archive.

## Profiles (one click, editable)

Apply from the header **PROFILE** menu, the Settings profile cards, or the
Backtest/Replay selectors. Applying writes the settings, logs a
`settings_updated` event, and re-scans. Every new decision logs the exact
constraints used, so old logs remain truthful after a profile change.

| Profile | Settings | 78-session test (1 position, full charges) |
|---|---|---|
| **Lab Best** | 5m, 09:25–15:00, HTF, pullback only, +20 / −15 | 75 trades · 41.3% win · +₹5,170 · PF 1.14 · DD ₹8,790 |
| **Tight Stop** | same, +20 / −12 | 79 trades · 36.7% win · +₹4,567 · PF 1.13 · DD ₹8,532 |
| **Long Pullback · research** | 5m, all day, HTF, pullback only, long only, +20 / −12 | 35 trades · 37.1% win · +₹2,071 · PF 1.13 · DD ₹7,805 |
| **Short Pullback · research** | 5m, all day, HTF, pullback only, short only, +20 / −12 | 44 trades · 36.4% win · +₹2,496 · PF 1.13 · DD ₹3,865 |
| **Document 17/9** | 5m, two windows, +17 / −9, no HTF, breakout + pullback | 49 trades · 30.6% win · −₹2,364 · PF 0.86 · DD ₹6,829 |

The earlier 23-session numbers were overfit: the 55 sessions imported later
changed the ranking and are reported in `docs/SCALPING_STRESS_TEST.md`. Evidence
is a screen, not a promise: options are reconstructed for sessions without an
archived chain, the lead profile is flat on those 54 unseen sessions, and
October 2026 carries the positive result. The header shows **Custom** when
settings diverge from all profiles.

## Settings

Three tabs:
- **Strategy & Risk** — tested profile cards; scalp engine (timeframe, window,
  target/stop points, ADX/ATR, RSI, delta band, lots, HTF/long/short/pullback/
  breakout switches, research setups including SANYAM dip reversal and
  afternoon drive with editable threshold/stop/target/max-hold fields); risk &
  sizing; fast scan.
- **Data & Feed** — Upstox token connect/test, feed status, chain archive.
- **Paper & Alerts** — full-screen sound alert, chart defaults, daily lock reset.

## What was removed

- Old pivot-era profiles (Baseline / Balanced / Max-profit), confluence fields,
  RF/RR/exit-policy clutter, AI provider management and the simulator tab.
- Validation panel, dead components (old signal feed, command bar, option-chain
  panel, analytics drawer, dataset lab, risk panel, validation panel).

## Audit trail

`data/sessions/<date>/` keeps:
- `decisions.jsonl` — every scan, including WAIT, with constraints and checks;
- `orders.jsonl` — every paper fill and exit;
- `feed.jsonl` — market snapshots used for decisions;
- `events.jsonl` — session lifecycle, paper settings, **settings_updated**
  (profile/risk changes), locks, entries, **strategy_switch** (adaptive
  handoff between setups), pending-confirmation resets.

Decision rows now preserve `strategy_board`, `active_strategy`,
`strategy_switch_from` and `bar_complete` alongside the exact constraints.
