# UI & tested profiles (14 Dec 2026)

## What is on screen

**Header** — brand, Nifty spot, market status, feed chip, fast-scan toggle,
active profile, and the three views.

**Signals**
- Chart: 5m Nifty spot with EMA 9/21 and session VWAP, call/decision markers.
  ADX / RSI / ATR readout. Timeframes 1m/3m/5m/15m. Click a candle for OHLC.
- Today's Call: action, contract, confidence/readiness, entry/stop/target,
  **Why** (hypothesis, rationale, invalidation), **Checklist** (8 scalp
  filters + market facts), **History** (click any row for its full trace).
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

| Profile | Settings | 23-session test (1 position, full charges) |
|---|---|---|
| **Lab Best** | 5m, 09:25–15:00, 15m HTF, +20 / −12 | 11 trades · 54.5% win · +₹4,298 · PF 2.07 · DD ₹1,621 |
| **Lab Wide Stop** | same, +20 / −15 | 10 trades · 60.0% win · +₹4,167 · PF 2.10 · DD ₹1,803 |
| **Pullback Only** | 5m, all day, no HTF, +20 / −15, no breakout | 14 trades · 57.1% win · +₹4,520 · PF 1.73 · DD ₹3,105 |
| **Document 17/9** | 5m, two windows, +17 / −9, no HTF | 8 trades · 25.0% win · −₹1,623 · PF 0.61 · DD ₹2,867 |
| **Short Pullback · research** | 5m, all day, HTF, short only, +20 / −15 | 7 trades · 71.4% win · +₹4,429 · PF 2.93 · DD ₹2,290 |

Evidence is a screen, not a promise: options are reconstructed for sessions
without an archived chain, and the profitable profiles are short-side led with
September concentration. The header shows **Custom** when settings diverge from
all profiles.

## Settings

Three tabs:
- **Strategy & Risk** — tested profile cards; scalp engine (timeframe, window,
  target/stop points, ADX/ATR, RSI, delta band, lots, HTF/long/short/pullback/
  breakout switches, research setups); risk & sizing; fast scan.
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
  (profile/risk changes), locks, entries.
