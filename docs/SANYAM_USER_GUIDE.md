---
title: "Sanyam — User Guide"
subtitle: "Nifty Options Terminal"
author: "Sanyam"
date: "December 2026"
version: "1.0.0"
---

# Sanyam

### Nifty Options Terminal — User Guide

> **Sanyam (संयम)** means restraint. The terminal is built around that idea: one clear call, a hard risk plan, and the discipline to wait when nothing qualifies.

> **Paper-only notice.** Sanyam never places, modifies or cancels a real broker order. There is no order-placement endpoint. Every fill is simulated against the current option bid/ask. This is decision-support and research software, not investment advice.

> **Version:** 1.0.0 · **Guide date:** December 2026

---

## Contents

1. [What Sanyam is](#1-what-sanyam-is)
2. [What Sanyam is not](#2-what-sanyam-is-not)
3. [Install and start](#3-install-and-start)
4. [First-run checklist](#4-first-run-checklist)
5. [The screen map](#5-the-screen-map)
6. [A normal trading day](#6-a-normal-trading-day)
7. [Header and global controls](#7-header-and-global-controls)
8. [Signals screen](#8-signals-screen)
9. [Today's Call panel](#9-todays-call-panel)
10. [Paper desk](#10-paper-desk)
11. [Replay studio](#11-replay-studio)
12. [Settings](#12-settings)
13. [Call alerts](#13-call-alerts)
14. [Strategy & Risk settings reference](#14-strategy--risk-settings-reference)
15. [AI Providers settings reference](#15-ai-providers-settings-reference)
16. [Data & Broker settings reference](#16-data--broker-settings-reference)
17. [Simulator & Alerts settings reference](#17-simulator--alerts-settings-reference)
18. [Default profile reference](#18-default-profile-reference)
19. [How the decision engine works](#19-how-the-decision-engine-works)
20. [How confidence and confluence work](#20-how-confidence-and-confluence-work)
21. [Position sizing and charges](#21-position-sizing-and-charges)
22. [Exit engine](#22-exit-engine)
23. [Behavioural guards](#23-behavioural-guards)
24. [AI audit](#24-ai-audit)
25. [Data sources and feed status](#25-data-sources-and-feed-status)
26. [Upstox token and daily routine](#26-upstox-token-and-daily-routine)
27. [Option-chain archive](#27-option-chain-archive)
28. [Backtests](#28-backtests)
29. [Walk-forward validation](#29-walk-forward-validation)
30. [Limitations and honest boundaries](#30-limitations-and-honest-boundaries)
31. [Troubleshooting](#31-troubleshooting)
32. [Backup, restore and reset](#32-backup-restore-and-reset)
33. [FAQ](#33-faq)
34. [Glossary](#34-glossary)
35. [Safety and disclaimer](#35-safety-and-disclaimer)

## Quick reference

| I want to… | Do this |
|---|---|
| Start the system | Double-click `run.bat` on Windows, or `./run.sh` / `Sanyam.desktop` on Linux |
| Refresh the call | Click **Refresh** in the header |
| See the current plan | Read **Today's Call** on the right |
| Understand a WAIT | Open the **Why** tab, or click the decision in Replay |
| Paper-trade a call | Click **Paper Trade** |
| Skip a call | Click **Skip** |
| Stop trading for the day | Click **Stop for today** |
| Resume after a lock | Click **Resume day**, or use **Reset daily lock** in Settings |
| Inspect a candle | Click the candle; use **Clear** to dismiss |
| Inspect a decision | Replay → click a call or WAIT row → full trace |
| Change strategy | Settings → Strategy & Risk |
| Change AI | Settings → AI Providers |
| Refresh Upstox | Settings → Data & Broker → Connect / Regenerate token |
| Import data | Paper → Data → Import a session |
| Back up my data | Stop servers, copy `data/` and `.env` |

---

## 1. What Sanyam is

Sanyam is a local, browser-based terminal for **Nifty 50 options**. It combines:

- real Nifty spot, India VIX and option-chain data,
- a deterministic pivot, pattern, open-interest and multi-timeframe engine,
- a confluence and confidence gate,
- risk-based position sizing,
- an optional AI audit,
- a genuine paper broker with charges and slippage,
- causal replay and walk-forward validation,
- a journal of every decision, including WAIT.

The default screen is deliberately small: **one chart, one call, one plan**.

The system is designed for a discretionary trader who wants a repeatable process, not an autonomous trading bot.

---

## 2. What Sanyam is not

- **Not a real broker terminal.** No order endpoint exists.
- **Not a guarantee of profit.** The validated sample is small.
- **Not a tick-by-tick HFT system.** The data source is REST-based; replay is 1-minute.
- **Not a source of historical option OI before the archive began.** Older backtests use reconstructed option data.
- **Not a replacement for your own risk judgement.** You remain responsible for every real trade you place elsewhere.

---

## 3. Install and start

### Prerequisites

- **Python 3.10 or newer.**
- **Node.js 20 or newer** (includes npm) for the frontend. On Linux, if Node is
  missing, `setup.sh` / `run.sh` download the current official LTS build into
  `.runtime/node` automatically. No sudo is required, and the folder is
  gitignored. On Windows, install Node from https://nodejs.org/ first.
- A modern browser.
- Internet for live Upstox data, news and optional AI.
- Optional: Git, if you want to clone or update the repository.

### Windows — one click

1. Double-click **`setup.bat`**.
2. Wait for dependencies, frontend build and configuration to finish.
3. Double-click **`run.bat`**.
4. Sanyam opens at `http://127.0.0.1:3011`.

`run.bat` starts:

- **Sanyam API** in one window (backend, port `8011`)
- **Sanyam UI** in another window (frontend, port `3011`)

Close both windows to stop the system.

### Linux — one click

```bash
chmod +x setup.sh run.sh
./setup.sh
```

Then either:

- double-click **`Sanyam.desktop`**, or
- run **`./run.sh`**

`run.sh` starts both servers, waits for them to become ready, and opens the default browser. Press **Ctrl+C** or close the terminal to stop both.

### What setup creates

| Item | Purpose |
|---|---|
| `.venv/` | Python virtual environment |
| `frontend/node_modules/` | Frontend dependencies |
| `frontend/.next/` | Production frontend build |
| `.env` | Optional local configuration, copied from `.env.example` |
| `data/` | SQLite databases, datasets, chain archive |
| `logs/` | Backend and frontend logs |
| `Sanyam.desktop` | Linux clickable launcher (generated) |

### Default ports

| Service | URL |
|---|---|
| Backend API | `http://127.0.0.1:8011` |
| Frontend | `http://127.0.0.1:3011` |

Change ports with environment variables:

```bash
BACKEND_PORT=8011 FRONTEND_PORT=3011 ./run.sh
```

### Manual start

```bash
# Linux
source .venv/bin/activate
uvicorn backend.app:app --host 127.0.0.1 --port 8011
cd frontend && npm run dev
```

```bat
REM Windows
.venv\Scripts\activate
uvicorn backend.app:app --host 127.0.0.1 --port 8011
cd frontend && npm run dev
```

---

## 4. First-run checklist

Do these once after setup:

- [ ] Open `http://127.0.0.1:3011`.
- [ ] Confirm the header says **LIVE** or **UPSTOX**, not **SIM**.
- [ ] Open **Settings → Data & Broker**.
- [ ] Choose **Upstox** as the provider.
- [ ] Enter your Upstox API key, API secret and redirect URI.
- [ ] Click **Connect / Regenerate token** and complete the Upstox login.
- [ ] Confirm **TOKEN SAVED**.
- [ ] Click **Test Upstox**; confirm the test passes.
- [ ] Open **Settings → Strategy & Risk** and choose a profile:
      **Balanced** for a conservative start, **Max-profit** for the research profile.
- [ ] Set **Capital**, **Max loss / trade** and **Daily max loss** to amounts you are comfortable paper-trading.
- [ ] Open **Signals** and click **Refresh**.
- [ ] If the call is actionable, click **Paper Trade** to test the paper broker.
- [ ] Open **Paper → Account** and confirm the position appears.
- [ ] Optional: configure **AI Providers** and test the connection.

> **Important:** Upstox access tokens expire at **3:30 AM IST** every day. Regenerate the token after 3:30 AM and before the market opens.

---

## 5. The screen map

```text
Header
├── Signals
│   ├── Nifty chart
│   └── Today's Call
├── Replay
│   └── Replay studio
└── Paper
    ├── Account
    ├── Backtest
    ├── Validation
    └── Data

Settings (gear icon)
├── Strategy & Risk
├── AI Providers
├── Data & Broker
└── Simulator & Alerts
```

The three top-level tabs are **Signals**, **Replay** and **Paper**. Settings is global and available from every screen.

---

## 6. A normal trading day

### Before market open

1. Start Sanyam.
2. Regenerate the Upstox token after 3:30 AM.
3. Confirm the feed is fresh and the header shows **LIVE/UPSTOX**.
4. Check **Event risk**, India VIX and the news panel.
5. Confirm your risk settings and daily lock status.
6. Set today's paper wallet on **Paper → Account → Paper session**:
   **Continue previous wallet** or **Start with new fund** → **Apply today's wallet**.
7. Choose **Manual** or **Auto** on the mode toggle (header or Paper desk).
   In **Auto**, confirm the scan cadence, feed cadence and whether the AI audit
   should run. Then press **Save auto controls**.
8. Keep the browser tab open and the machine awake. In **Auto**, the backend keeps
   running even if the browser is closed; the browser is only needed to watch and
   to change settings.

### At the open

- **9:00–9:15** is pre-open. The regular market is not open, and live regular-session candles may not exist yet.
- **9:15** regular market opens.
- **~9:16** the first 1-minute candle completes.
- **~9:20** the first 5-minute candle completes.
- The engine may deliberately **WAIT** during the opening range. This is normal.

### During the day

1. Watch **Today's Call**.
2. Read the **Why**, **Context** and **AI audit** tabs.
3. In **Manual**, take a **paper trade** or **skip** it. In **Auto**, entries are
   placed for you on the saved strategy, subject to every risk guard.
4. Let the paper broker manage the stop and target. Each open position is
   monitored independently.
5. Use **Stop for today** if you notice yourself forcing trades. It stops both
   manual and autonomous entries for the day.
6. Do not override the risk plan.

### After the close

1. Review **Paper → Account** and the closed trades.
2. Open **Paper → Sessions** and inspect the day's decisions, orders, feed and
   events. The final `session.json` is written at 15:30.
3. Open **Replay** and inspect the decision trace if needed.
4. Check the chain archive captured the day.
5. Back up `data/` if the day matters to you — it contains the paper database,
   the day-wise session logs and the option-chain archive.

---

## 7. Header and global controls

The header is the only permanent control strip.

| Control | What it does | Notes |
|---|---|---|
| **SANYAM wordmark** | Brand and home identity | Hover for the meaning of Sanyam |
| **Spot price** | Current Nifty spot and change | Updates with the market snapshot |
| **CLOSED / OPEN** | Market session state | Pre-open is shown separately by the engine; regular candles start at 9:15 |
| **UPSTOX / STALE / SIM** | Data source and freshness | `STALE` means the last real snapshot is shown and new buy signals are suppressed |
| **EVENT GREEN / AMBER / RED** | Event-risk level | RED blocks new entries; AMBER asks for extra care |
| **AI / NO AI** | Whether an AI audit is configured and enabled | The deterministic engine remains authoritative |
| **Signals** | Go to the live chart and call | Default screen |
| **Replay** | Go to replay/backtest playback | Uses the same engine and paper broker |
| **Paper** | Go to the paper account and data tools | Account, Sessions, Backtest, Validation, Data |
| **Manual / Auto** | Switches the paper engine mode | Manual: you place entries. Auto: the backend places paper entries on the saved strategy. Exits are always monitored |
| **Stop for today** | Manual kill switch | Blocks new entries for the rest of the day; existing positions keep their stop/target |
| **Resume day** | Clears the daily lock | Use deliberately; it also clears an auto lock for the day |
| **Refresh** | Runs a fresh scan | Uses the configured AI setting |
| **Settings gear** | Opens global settings | Strategy, AI, data, simulator and alerts |

### Daily lock banner

When the day is locked, a banner shows:

- the reason — daily loss cap, trade cap, loss streak or manual stop,
- trades today out of the cap,
- current consecutive-loss streak out of the cap.

New paper calls are blocked, but an already-open position is still managed by its stop, target and broker exits.

---

## 8. Signals screen

The Signals screen contains two panels:

- the **Nifty chart**, on the left,
- **Today's Call**, on the right.

On narrower screens they stack vertically.

![Signals screen](screenshots/minimal-signals.jpeg)

*Figure 1 — Signals: the Nifty chart, call/decision markers and Today's Call.*

### 8.1 Chart toolbar

| Control | What it does |
|---|---|
| **1m / 3m / 5m / 15m** | Changes the chart timeframe. Signals still use completed candles. |
| **CALLS / DECISIONS** | Shows or hides call arrows, WAIT dots, paper entries, exits and the current call plan. |
| **PIVOTS** | Shows or hides daily pivot levels in the full chart view. |
| **VWAP** | Shows or hides the volume-weighted average price. |
| **EMA** | Shows or hides the EMA 9/21/50 ribbon. |
| **OI WALLS** | Shows or hides the highest call/put open-interest strikes. |
| **PATTERNS** | Shows or hides qualifying candlestick pattern markers. |
| **RSI / ATR** | Current 5m RSI and ATR values. |
| **Click a candle for OHLC** | Hint shown on wide screens. |

> The compact Signals chart keeps the essential overlays on. The full chart view in replay exposes the individual toggles.

### 8.2 What the chart shows

- Standard **green/red candlesticks**.
- **Pivot lines** — resistance above, support below, P as the central pivot.
- **VWAP** and **EMA ribbon**.
- **OI walls** — expected call/put concentration.
- **Call/decision markers**:
  - CE/PE call arrows with confidence,
  - WAIT dots,
  - paper entry arrows,
  - exit squares with reason and P&L.
- **Call plan overlay** for the current actionable call:
  - `CALL ENTRY` — the spot trigger,
  - `T1`, `T2` — spot pivot targets,
  - setup name.
- **Selected candle bar** after clicking a candle.

### 8.3 Clickable candles

Click any candle to open the detail bar below the chart:

| Field | Meaning |
|---|---|
| Time | Candle time |
| O / H / L / C | Open, high, low, close |
| Change | Point change and percentage change from the previous candle |
| Range | High minus low |
| Volume | Volume if the feed provides it; otherwise `—` |
| Call chips | CE/PE call or WAIT decision on that candle |
| Trade chips | Paper entry, open position, exit, reason and P&L |
| **Clear** | Dismisses the selected candle |

Click the same candle again or press **Clear** to close the detail bar.

### 8.4 How to read the call plan

The call plan is in **spot points**, not option premium:

- **CALL ENTRY** is the spot level that triggered the setup.
- **T1 / T2** are the next pivot targets.
- The option entry, stop and target are in the right-hand card.

Do not confuse the spot plan with the option premium plan.

---

## 9. Today's Call panel

This is the decision card. It answers one question: **is there a qualified trade right now?**

### 9.1 Top section

| Element | Meaning |
|---|---|
| **TODAY'S CALL** | Panel title; hover the info icon for the one-call rule |
| Time | Time of the signal |
| **BUY CALL / BUY PUT** | Actionable long option call |
| **WAIT** | No qualified setup; capital preservation is the decision |
| **READING MARKET** | The engine is still loading |
| Contract | Strike, option type and expiry |
| **Confidence ring** | Engine confidence from 0–100; 80+ strong, 65–79 acceptable, below 65 usually WAIT |

### 9.2 Entry / Stop / Target

For an actionable call:

| Field | Meaning |
|---|---|
| **Entry** | Suggested option premium. Paper fills use the ask plus one tick of slippage. |
| **Stop** | Hard stop for the option premium. The broker also respects the ATR-based stop when needed. |
| **Target** | Net target after statutory charges. A reward/risk mode can override it. |
| **Lots / qty** | Position size after risk-based sizing |
| **Risk / Reward** | Net rupee risk and net rupee target |

For a WAIT, the card shows the primary reason — for example a stale feed, a failed confluence check, opening-range caution or event risk.

WAIT decisions also carry a **READY x/100** market-readiness score and a **BIAS**
(bullish or bearish). This is not trade confidence. It is the same set of 12
independent checks evaluated on the latest snapshot, so you can see what the
engine is thinking while no setup is actionable. When the first completed
5-minute candle is not available yet, the card shows a warm-up note instead.

### 9.3 Context chips

| Chip | Meaning |
|---|---|
| **TREND** | Higher-timeframe trend alignment: bullish, bearish or neutral |
| **CONFLUENCE** | Grade from the 12 independent checks: A, B, C or D |
| **SENT** | Deterministic sentiment from news, PCR, VIX and event risk |
| **PATTERN** | The candlestick or pivot pattern that armed the setup |

### 9.4 Tabs

#### Why

- plain-language rationale,
- invalidation condition,
- warnings,
- key risk from the AI audit, if enabled.

#### Context

- setup name and timeframe,
- spread and charge friction,
- reward mode and exit policy,
- PCR, max pain,
- implied volatility and delta,
- theta and days to expiry,
- OI walls,
- ADX and RSI,
- all 12 confluence checks with PASS/FAIL and the measured detail: 15m trend,
  session anchor, micro-momentum, sweep/reclaim, volume profile, opening range,
  volatility, sentiment, OI confirmation, momentum ignition, range location and
  target geometry.

For a WAIT, the same panel is titled **Market readiness** and shows the market
bias. For a setup, it is titled **Confluence** and shows that setup's checks.

At the top of the Context tab, **Trade hypothesis** explains exactly what is
missing:

- the nearest trigger and distance,
- what must happen to trigger (close, volume, OI, confluence, HTF, contract and
  risk gates),
- the success path and first target,
- the invalidation,
- the alternate side of the range.

This is generated for every decision, so a WAIT is auditable rather than just a
zero confidence.

> The 15m HTF check uses EMA9/21 while EMA50 is warming (about the first 25
> fifteen-minute bars), and falls back to 5m RSI when 15m RSI is not ready. This
> prevents a permanent HTF fail in the first half of the session.

#### AI audit

- AI verdict: CONFIRM, DOWNGRADE, WAIT or SKIPPED,
- confidence adjustment,
- key risk,
- grounding status,
- node status for the fast/deep audit.

> The AI can confirm, downgrade or veto a deterministic call. It never invents prices or creates a trade.

#### Recent

The most recent calls in the session.

### 9.5 Bottom actions

| Button | What it does |
|---|---|
| **Paper Trade** | Opens a simulated long option position at the current ask plus slippage. Requires a fresh feed and an open market. |
| **Skip** | Logs a shadow trade and dismisses the call. Use it to review what would have happened. |
| **Check again** | Runs a fresh scan when the current decision is WAIT. |
| **Paper only** | Reminder that no real order is sent. |
| **Day** | Realised and unrealised paper P&L for today. |
| **Open** | Open paper positions out of the configured maximum. |
| **Eq** | Paper account equity including open mark-to-market. |

---

## 10. Paper desk

Open **Paper** in the header.

![Paper desk](screenshots/minimal-paper.jpeg)

*Figure 2 — Paper desk: account, backtest, validation and data tabs.*

### 10.1 Paper desk header

| Control | What it does |
|---|---|
| **SIMULATED FILLS** | Confirms every fill is paper-only |
| **RISK ARMED** | Risk guards are active |
| **DAILY LOCK** | New entries are blocked today |
| **Manual / Auto** | Switches the paper engine between manual entries and autonomous paper trading |
| **Reset icon** | Resets the paper account, positions, orders and paper history (day logs are kept) |

### 10.2 Manual vs autonomous paper engine

The paper account has two modes. The toggle sits in the header **and** on the
Paper desk.

| Mode | What happens |
|---|---|
| **Manual** | Sanyam suggests the call. You place the paper order yourself with **Paper Trade**. Open positions are still monitored and exited by the engine. |
| **Autonomous** | The backend scans on the saved strategy and risk settings and opens paper positions automatically while the market is open. The same independent monitor handles every exit. |

Autonomous mode is paper-only and guarded:

- it runs only on trading days between 09:15 and 15:30 IST;
- it needs a fresh market feed; a stale Upstox snapshot suppresses new buys;
- it obeys daily loss cap, max trades/day, loss-streak pause, **Stop for today**
  and **Max open positions**;
- it skips duplicate signals and a contract that is already open;
- it uses exactly the same decision engine, confluence, sizing and charges as
  the manual card;
- the browser auto-scan pauses while autonomous mode is on, so the backend is
  the single source of decisions.

While autonomous mode is on, the manual **Paper Trade** button is disabled. Switch
back to **Manual** to place orders yourself. Exits never wait for the mode.

#### Setting the wallet

Do this **before the first trade** of the day:

1. Open **Paper → Account → Paper session**.
2. Choose **Continue previous wallet** or **Start with new fund**.
3. For a new fund, type the amount (minimum ₹1,000).
4. Press **Apply today's wallet**.

After the first trade the button becomes **Save for next session** — a day that
has already traded cannot be rewritten. **Continue** uses the previous session's
ending equity. **New fund** keeps trade history but starts the session's realized
P&L at zero. On a weekend or exchange holiday the button reads **Save for next
trading session**: the rule is stored and applied when the next session opens.

#### Autonomous controls

| Control | Meaning |
|---|---|
| **Scan every** | How often the backend looks for a new entry (15–300 seconds; default 60) |
| **Feed snapshot every** | How often the live tape is written to the day log (1–30 minutes; default 5) |
| **AI audit in auto** | Let the configured AI audit confirm, downgrade or veto a signal. Off by default; the deterministic engine remains authoritative |
| **Save auto controls** | Persists the cadence and AI choice |

The engine still reads strategy, risk, RR preset, profit lock and exit settings
from **Settings**. Changing them applies to the next scan.

### 10.3 Day-wise session logs

Every scan, order, feed snapshot and lifecycle event is appended to
`data/sessions/YYYY-MM-DD/`:

| File | What it records |
|---|---|
| `feed.jsonl` | Spot, VIX, PCR, max pain, walls, session phase, feed health and source |
| `decisions.jsonl` | Action, confidence, setup, contract, entry/stop/target, confluence, AI verdict, no-trade reasons, skip reason |
| `orders.jsonl` | Every simulated BUY/SELL with quantity, fill price, charges, exit reason and realized P&L |
| `events.jsonl` | Session start/close, mode changes, wallet changes, auto entries/rejections, market phase, errors |
| `session.json` | Final summary written at 15:30 |

Open **Paper → Sessions** to review a day:

- pick the day at the top;
- switch between **Decisions**, **Orders**, **Market feed** and **Events**;
- click any decision row for a structured record — action, setup, contract,
  entry/stop/target, confluence, rationale, AI, market context and the raw log;
- press **Open full signal trace** for the same replay-style trace used in the
  Replay studio: setup logic, rationale, invalidation, confidence anatomy,
  confluence, sizing, AI audit and market context;
- **Pause** stops the 8-second auto-refresh, **Reload** fetches now;
- **Export** downloads that day's log as JSONL.

Every open position, closed trade and paper order also has a **Why** button. It
opens the decision that produced the trade, with the actual fill, stop, target,
exit reason and net P&L attached. This is how you audit an autonomous entry
after the fact: the trade → signal → setup → every score part.

Logs are local and excluded from git. They are not deleted by a paper-account
reset; only the broker’s positions/orders are reset.

### 10.4 Account tab

| Card | Meaning |
|---|---|
| **Equity** | Cash plus open position value |
| **Cash** | Available paper cash |
| **Realized** | Realised paper P&L |
| **Open** | Number of open paper positions |

#### Open positions

Shows each open position:

- contract,
- entry, LTP, stop and target,
- mark-to-market P&L,
- **Close at bid** — closes that position at the current bid minus one tick.

The number of simultaneous positions is controlled by **Max open positions** in Settings → Strategy & Risk. Each position is sized and monitored independently.

#### Recent paper orders

Every simulated buy and sell fill, including charges.

#### Closed paper trades

Closed positions with:

- contract and setup,
- entry and exit time,
- exit reason,
- net realised P&L.

### 10.5 Backtest tab

| Control | What it does |
|---|---|
| **Profile** | Baseline, Balanced, Loss-control or Max-profit |
| **Sessions** | Number of simulator sessions when no datasets are imported |
| **Run backtest** | Runs the production engine over imported sessions, or the simulator if none exist |
| **Reload** | Reloads the last saved backtest |
| **Net P&L / Return / Trades / Win rate / PF / Max DD / Charges** | Result summary |
| **Backtest trades** | Every trade with entry, exit, net P&L, R multiple and result |

> If imported datasets exist, **Run backtest** uses all imported sessions. The Sessions selector applies only to the simulator fallback.

#### Profiles

| Profile | Context gate | Min confluence | Stop | Target |
|---|---|---|---|---|
| **Baseline** | Off | 6 | 12% | 20% |
| **Balanced** | On | 8 | 12% | 20% |
| **Loss-control** | On | 8 | 10% | 22% |
| **Max-profit** | On | 8 | 10% | 25% |

### 10.6 Validation tab

The locked walk-forward check. It needs at least four imported sessions to run.

| Control | What it does |
|---|---|
| **Locked profile** | Pre-registered profile; the test window is never used to tune it |
| **Train sessions** | Number of in-sample sessions |
| **Capital** | Starting paper capital |
| **Max loss / trade** | Net risk per trade |
| **Daily loss** | Daily circuit breaker |
| **Run walk-forward** | Runs the locked profile on train and test windows |
| **Lock version** | Version identifier for the locked configuration |
| **Status** | Validated, not validated, or insufficient sample |
| **Test daily results** | Daily P&L on the held-out window |
| **Out-of-sample trades** | Trades the locked profile produced on unseen sessions |

### 10.7 Data tab

#### Import a session

| Field | Meaning |
|---|---|
| **Date** | Trading date |
| **Name** | Optional friendly label |
| **India VIX** | Optional session VIX |
| **Prior high / low / close** | Previous session levels for pivots |
| **File** | CSV, JSON, TXT or ZIP with 1-minute OHLCV |
| **Option file** | Optional option-chain file |
| **Import** | Parses and stores the session |

#### Import from URL

Paste a direct CSV/JSON URL and click **Import URL**.

#### Quick import

| Button | Meaning |
|---|---|
| **Fetch from Upstox** | Real 1-minute session from Upstox |
| **Fetch from Yahoo** | Fallback, roughly the last seven sessions |

#### Imported sessions

Each dataset card shows source, bars, quality score and actions:

| Action | Meaning |
|---|---|
| **Chart** | Loads the session into the chart |
| **Practice** | Runs the engine on that session |
| **Delete** | Removes the dataset |

---

## 11. Replay studio

Open **Replay** in the header.

Replay uses the **same signal engine, risk gates and paper broker** as live. It is a causal replay, not a slideshow.

### 11.1 Mode and AI controls

| Control | What it does |
|---|---|
| **Live Calls** | Returns to the Signals view and runs a fresh scan |
| **Replay** | Current replay mode |
| **AI OFF / AI ON** | Whether the AI audit runs during the replay |
| **AI policy** | `advisory` changes confidence only; `veto_downgrade` skips calls the AI downgrades; `half_size` halves lots when possible |
| **cap** | Maximum number of AI-audited calls in the replay |
| **NO KEY** | The selected AI provider has no key |
| **5m / 1m / 5m+1m** | Decision cadence |
| **Custom minutes + 1m confirm + Set** | Any 1–15 minute cadence, optionally with 1-minute confirmation |
| **Profile** | Balanced, Loss-control, Max-profit or Baseline |
| **Run replay / Fetch & run** | Fetches the date if needed, runs the backtest, then loads playback |

### 11.2 Session setup

| Field | Meaning |
|---|---|
| **Date** | Session to replay |
| **Capital** | Starting paper capital |
| **Max loss / trade** | Net risk per trade |
| **Daily loss limit** | Daily loss circuit breaker |
| **Use saved risk** | Copies the saved Strategy & Risk values |
| **Imported / Not imported** | Dataset status for the chosen date |

**Apply these risk settings to Live** copies the replay capital, per-trade loss and daily loss back into the live settings.

### 11.3 Playback

| Control | What it does |
|---|---|
| **Resume / Pause** | Starts or pauses playback |
| **Step** | Advances one decision |
| **Restart** | Returns to the first decision |
| **Next call** | Jumps to the next taken call |
| **Next day** | Jumps to the next session |
| **0.5× / 1× / 2× / 4× / 8×** | Playback speed |
| **Progress bar** | Current decision out of total decisions |

### 11.4 Replay summary

| Metric | Meaning |
|---|---|
| **Calls taken** | Calls the paper broker filled |
| **Closed** | Closed paper trades |
| **Net P&L** | Net result including charges and slippage |
| **Equity** | Paper equity at the current playback point |

### 11.5 Calls taken

Click any row to open the **decision trace**.

### 11.6 Decision tape

Every decision, including WAIT.

Click any row to inspect:

- execution details,
- rationale,
- all confluence checks,
- market context at the decision,
- AI audit,
- 1-minute confirmation,
- skip reason.

### 11.7 Current analysis and full trace

The current decision panel shows:

- contract,
- entry,
- status or result,
- stop,
- target,
- outcome.

Use **full trace** for the same detailed audit as the decision tape.

---

## 12. Settings

Open the gear icon in the header.

Settings has four tabs:

- **Strategy & Risk**
- **AI Providers**
- **Data & Broker**
- **Simulator & Alerts**

Changes are applied only when you click **Save settings**. **Cancel** discards them.

> Keys are stored locally in SQLite and masked in API responses. They are never sent back to the browser in clear text.

---

## 13. Call alerts

Every new actionable call and every broker close raises a full-screen alert for **five seconds**.

| Alert | Content |
|---|---|
| **BUY CALL / BUY PUT** | Contract, entry, stop, target, lots, quantity, risk |
| **POSITION CLOSED** | Contract, entry, exit, net P&L, exit reason |

Behaviour:

- a rising chime for BUY,
- a falling chime for SELL,
- click anywhere or the close icon to dismiss,
- the progress bar shows the five-second timer.

Sound is controlled by **Settings → Simulator & Alerts → Sound alert on high-confidence signal**.

Browsers block audio until the first user gesture. Sanyam unlocks audio on the first click or keypress. If you load the page and never interact, the visual alert still appears.

Use **Settings → Strategy & Risk → Test BUY** and **Test SELL** to preview both alerts.

---

## 14. Strategy & Risk settings reference

### 14.1 One-tap strategy profile

| Button | Effect |
|---|---|
| **Baseline** | Context gate off, min confluence 6, stop 12%, target 20% |
| **Balanced** | Context gate on, min confluence 8, stop 12%, target 20%, sentiment gate on |
| **Max-profit** | Context gate on, min confluence 8, stop 10%, target 25%, sentiment gate on |

The profile buttons only change the draft. Click **Save settings** to apply.

### 14.2 Decision engine (global)

The decision cadence controls replays and backtests, and the **Candle close**
live trigger. Live calls can instead use the **Fast scan** trigger below.

| Control | Effect |
|---|---|
| **5m signal** | Decisions at completed 5-minute bars; roughly 72 decisions/day |
| **1m signal** | Decisions every minute; roughly 375 decisions/day; noisier and more active |
| **5m + 1m confirm** | 5-minute signal, 1-minute confirmation close, fill on the following minute |
| **Custom cadence** | Any 1–15 minute decision interval |
| **1m confirm checkbox** | Adds a 1-minute confirmation to the custom cadence |
| **Apply custom** | Applies the custom cadence to replays and backtests |

Analysis remains multi-timeframe (1m/3m/5m/15m).

#### Fast scan — on/off (default on)

| Control | Meaning |
|---|---|
| **Fast scan (default: on, 5s)** | The backend re-checks the engine on the live feed every 2–60 seconds. It does not wait for the 2-minute browser timer. It is not an intrabar engine: setups still form on completed candles. |
| **Every N seconds** | Fast-check interval; default **5 seconds**. |
| **Fast scan off / Candle close** | Old behaviour: act only at the selected decision cadence. |

In **Fast scan** mode:

- the backend loop runs in both **Manual** and **Auto** paper mode;
- a call must repeat on **two consecutive checks** before it is saved or auto-traded;
- the browser auto-scan is disabled so decisions are not duplicated;
- fast-scan probes use the deterministic engine without AI to stay fast;
- hard stop, target, daily loss cap, max trades, loss streak and max open
  positions are unchanged;
- fast scan only checks more often; it does not create intrabar entries, and
  the call card carries a **FAST SCAN** badge. The stop remains mandatory.

The header shows a clickable **5S SCAN** chip when fast scan is on, and
**CANDLE CLOSE** when off. Click the chip to toggle it without opening Settings.
Switch to **Candle close** if you prefer only completed-bar decisions.

> **Default:** Fast scan on, 5 seconds. The old 5-minute decision cadence remains
> the default for replays and backtests.

### 14.3 Risk engine fields

| Field | Default | What it does | Practical note |
|---|---:|---|---|
| **Capital** | ₹1,00,000 | Total paper capital | Used for sizing and return metrics |
| **Per-trade budget** | ₹1,00,000 | Maximum premium deployed per trade | The risk cap usually binds first |
| **Max loss / trade** | ₹3,000 | Net rupee risk allowed on one trade | Size is reduced to respect this |
| **Daily max loss** | ₹8,000 | Stop new entries after this realised daily loss | Existing positions are still managed |
| **Net target** | 20% | Target as a percentage of premium, after charges | Max-profit profile uses 25% |
| **Stop loss** | 12% | Stop as a percentage of premium | ATR may widen the stop |
| **Min confidence** | 62 | Minimum engine score | 80+ is strong; 65–79 is acceptable |
| **Min confluence** | 8 | Number of the 12 independent checks required | Only active when the context gate is on |
| **Max lots** | 20 | Hard cap on lots | Risk usually binds earlier |
| **Min premium** | ₹55 | Skip very cheap options | Cheap options have poor spread/charge economics |
| **Max spread** | 1.5% | Reject wide bid/ask spreads | Protects fill quality |
| **Level band** | 20 points | How close spot must be to a pivot | Larger band = more setups |
| **Max trades / day** | 6 | Behavioural tail guard | Default does not bind on the current sample |
| **Max loss streak** | 3 | Pause new entries after consecutive losses | Tail guard against a revenge spiral |
| **Max open positions** | 3 | Maximum simultaneous paper positions | Each new entry is evaluated independently; each position is monitored independently |

### 14.4 Reward / risk target

| Button | Effect |
|---|---|
| **Off** | Use the percentage target |
| **1:1** | Target net profit equals net risk |
| **1:2** | Target net profit equals 2× net risk |
| **1:3** | Target net profit equals 3× net risk |

The target is still capped by the next pivot or fair move.

> **Evidence:** On five real Upstox sessions, the default percentage target produced **₹16,329** net; 1:1 produced about **₹9,051**; 1:2 produced about **₹8,020**; 1:3 produced about **₹12,947**. The 1:2 rule from the reference video did not improve this sample. It is an option, not the default.

### 14.5 Profit-protection exits

| Control | What it does |
|---|---|
| **Toggle** | Enables or disables the profit ratchet |
| **Arm after gain %** | The trade must earn this prior-close gain before the ratchet arms |
| **Give back % of gain** | Once armed, exit after giving back this share of the peak gain. The floor never goes below entry. |
| **Momentum exit after % gain** | Minimum open profit before a momentum exit is allowed |
| **Momentum exit** | Enables the short-horizon reversal exit |
| **Flip on** | Timeframe for the completed-candle momentum flip: 1m, 3m, 5m or 15m |
| **Score gate** | Minimum strength of the opposing momentum score |
| **Live exit check** | How often the live paper monitor checks exits: 5–60 seconds |

Preset buttons:

| Preset | Effect |
|---|---|
| **Off** | Hard stop and target only |
| **Protect** | Arm 20%, give back 50% of peak gain |
| **Balanced** | 20% arm, 50% giveback, 3m momentum exit at +8% buffer |
| **Tight** | 10% arm, 30% giveback, 1m momentum exit at +5% buffer |

**Test BUY / Test SELL** previews the full-screen alert and sound.

> **Default:** all protective extras are off. The hard stop and target are the base policy. Early exits tested worse on the current sample.

### 14.6 Gates and toggles

| Toggle | Default | Effect |
|---|---|---|
| **MTF confluence gate** | On | Requires the minimum number of multi-timeframe confluence checks |
| **Sentiment veto** | On | Blocks a call when news/PCR/VIX sentiment is strongly opposed |
| **Allow opening-range entries** | Off | The opening range is chaotic; entries need an exceptional score |

### 14.7 Automation

| Control | Default | Effect |
|---|---|---|
| **Auto-refresh calls** | 5m | How often the live scan runs: Off, 1, 2, 3, 4, 5, 6, 7, 10 or 15 minutes |
| **Reset daily lock** | — | Clears the daily lock and allows signals again |

The chart still refreshes every few seconds independently of the scan cadence.

---

## 15. AI Providers settings reference

The AI layer is optional. The deterministic engine owns every price, level and risk number.

### 15.1 Global AI controls

| Control | Effect |
|---|---|
| **AI layer** | Enables or disables the optional audit |
| **Fallback to other model** | If the primary role fails, try the other configured role |

### 15.2 Role cards

There are two roles:

- **Fast model — scanner & news**
- **Deep model — quant & risk debate**

Each card has:

| Control | Effect |
|---|---|
| **Provider** | OpenAI, Anthropic, Gemini, OpenRouter, Groq, DeepSeek, Ollama, OpenAI-compatible gateway, mock |
| **Model** | Preset model list or a custom model ID |
| **Load from provider** | Fetches the provider catalogue; requires an API key or a local provider |
| **API key** | Stored locally and masked after saving |
| **Base URL** | Gateway or local endpoint; **Auto** restores the provider default |
| **Use DeepSeek V4.1 Flash 1017** | One-click preset for the OpenCode Go gateway |
| **Temperature** | Randomness; lower is more deterministic |
| **Max tokens** | Completion budget; reasoning models need at least about 5000 |
| **Test Connection & Latency** | Sends a real test request and shows status, latency and a sample |

### 15.3 AI policy and cap

The AI policy and per-replay cap are in the **Replay studio** header:

| Control | Effect |
|---|---|
| **AI: advisory** | CONFIRM/DOWNGRADE changes confidence only |
| **AI: veto downgrades** | Any AI DOWNGRADE skips the call |
| **AI: half size** | AI DOWNGRADE halves lots when at least two lots exist |
| **cap** | Maximum AI-audited calls per replay |

The live scan uses the saved AI layer and policy. The replay header is the quickest place to experiment with policy.

### 15.4 What the AI can and cannot do

The AI can:

- confirm a call,
- downgrade confidence,
- veto a call,
- flag a key risk.

The AI cannot:

- invent prices or levels,
- change the option contract,
- place an order,
- override the deterministic risk gates.

Ungrounded numerals are discarded automatically.

---

## 16. Data & Broker settings reference

### 16.1 Option-chain data policy

The system requires a verified Nifty option chain for OI walls, PCR and max pain.

If the real chain is unavailable:

- the last real snapshot is shown as **STALE**,
- new buy signals are suppressed,
- the system does **not** mix a real spot with synthetic OI in live mode.

### 16.2 Upstox market data

| Control | Effect |
|---|---|
| **Provider** | Select the data provider. Upstox is the implemented live market-data path. |
| **API key / client ID** | Upstox app credential; stored locally |
| **API secret** | Upstox app secret; stored locally |
| **Redirect URI** | Must exactly match the URI registered in the Upstox app |
| **Access token** | Paste a fresh token or use OAuth |
| **TOKEN SAVED / TOKEN MISSING** | Credential status |
| **Connect / Regenerate token** | Opens the Upstox OAuth flow |
| **Test Upstox** | Checks the token against the live feed |
| **Refresh status** | Reloads saved broker settings from the local store |

> Upstox tokens expire at **3:30 AM IST**. There is no refresh token in this setup. Regenerate the token every trading day.

### 16.3 Option-chain archive

| Control | Effect |
|---|---|
| **Snapshot count** | Number of captured chains |
| **Capture chain now** | Saves the current real chain into the local archive |
| **Refresh** | Refreshes the archive summary |

While live, Sanyam captures the chain automatically every five minutes. This is how future backtests can use real historical OI instead of reconstructed OI.

---

## 17. Simulator & Alerts settings reference

The simulator is for testing the UI and pipeline outside market hours. Keep it off for real decisions.

| Control | Effect |
|---|---|
| **Scenario** | Auto, Trend day, Range/expiry chop, or R2 rejection |
| **Sim session time (IST)** | Rewinds the deterministic path for scenario testing |
| **Sound alert on high-confidence signal** | Enables the BUY/SELL chime |
| **Show VWAP** | Chart preference |
| **Show OI walls** | Chart preference |

The simulator is controlled by `NIFTY_SIM`:

- `NIFTY_SIM=0` — live data path (default in the run scripts)
- `NIFTY_SIM=1` — deterministic simulator

The simulator is never presented as live data.

---

## 18. Default profile reference

### 18.1 Factory risk defaults

| Setting | Default |
|---|---:|
| Capital | ₹1,00,000 |
| Per-trade budget | ₹1,00,000 |
| Max loss / trade | ₹3,000 |
| Daily max loss | ₹8,000 |
| Net target | 20% |
| Stop loss | 12% |
| Min confidence | 62 |
| Min confluence | 8 |
| Max lots | 20 |
| Min premium | ₹55 |
| Max spread | 1.5% |
| Level band | 20 points |
| Max trades / day | 6 |
| Max loss streak | 3 |
| Max open positions | 3 |
| Reward / risk | Off |
| Profit lock | Off |
| Momentum exit | Off |
| Decision mode | 5m |
| AI policy | Advisory |
| AI cap | 4 calls / 240 seconds |
| Live exit check | 10 seconds |
| Auto-refresh calls | 5 minutes |

### 18.2 Reference result

Five real Upstox sessions, ₹1,00,000, 5m, max-profit profile, no profit lock, 0 reward/risk override:

| Configuration | Trades | Net P&L | Win rate | PF | Max DD |
|---|---:|---:|---:|---:|---:|
| **Max open positions = 1** | 9 | +₹16,629.72 | 66.7% | 5.44 | 2.65% |
| **Max open positions = 3** | 10 | +₹26,751.82 | 70.0% | 11.15 | 3.69% |

> This is a small sample, not a promise. The walk-forward status is intentionally conservative: more sessions are needed before treating these defaults as durable. More simultaneous positions also increase aggregate open risk.

---

## 19. How the decision engine works

Sanyam evaluates completed candles, not future data.

1. **Structure** — pivots, trend, VWAP, EMA, ADX, range position.
2. **Setups** — pivot breakout, resistance rejection, support bounce, breakout retest, trend continuation.
3. **Option chain** — OI walls, PCR, max pain, IV, delta, theta.
4. **Confluence** — 12 independent checks across timeframes and market context.
5. **Confidence** — a 0–100 score.
6. **Risk gates** — spread, premium, charges, event risk, feed freshness, daily lock.
7. **Sizing** — lots from capital, per-trade risk, stop distance and charges.
8. **Contract selection** — near-ATM strike with acceptable liquidity and friction.
9. **Optional AI audit** — confirm, downgrade or veto.
10. **Decision** — BUY CALL, BUY PUT or WAIT.

The engine never sees future candles, future option OI or future news in replay.

---

## 20. How confidence and confluence work

### Confidence

- **80–100** — strong alignment
- **65–79** — acceptable
- **Below 65** — usually WAIT

The confidence breakdown is visible in the full trace.

### Confluence grades

| Grade | Meaning |
|---|---|
| **A** | Strong independent agreement |
| **B** | Good agreement |
| **C** | Mixed; needs the minimum check count |
| **D** | Conflicting; usually blocked |

The context gate requires the configured minimum number of checks, typically **8 of 12**.

---

## 21. Position sizing and charges

### Sizing

- Nifty lot size: **65**.
- Quantity must be a multiple of 65.
- Lots are chosen from:
  - per-trade risk,
  - per-trade budget,
  - stop distance,
  - charges.
- The tighter constraint wins.
- One position at a time.

### Charges

Every fill includes:

- brokerage,
- exchange transaction charges,
- SEBI charges,
- STT,
- stamp duty,
- IPFT,
- GST.

Targets are net of charges. The call card shows the charge percentage of the premium.

### Slippage

- Paper entry: ask + one tick.
- Paper exit: bid − one tick.
- Stop and target are evaluated intrabar; SL is checked before TP.

---

## 22. Exit engine

### Base policy

- **Hard stop** — from ATR and percentage stop.
- **Hard target** — net target after charges.
- **Square-off** — 15:20 IST.
- **One position** — no averaging down.

### Optional policies

| Policy | Default | What it does |
|---|---|---|
| **Break-even** | Off | Moves the stop to entry after a gain |
| **Trailing stop** | Off | Trails the stop below the prior peak |
| **Time stop** | Off | Closes after a configured hold time |
| **Profit ratchet** | Off | Arms after a gain, then gives back a share of peak gain |
| **Momentum exit** | Off | Exits when completed-candle flow flips hard against the position |

### Exit reasons

| Reason | Meaning |
|---|---|
| **TARGET** | Net target reached |
| **SL** | Hard stop hit |
| **PROFIT_LOCK** | Profit ratchet floor hit |
| **MOMENTUM_EXIT** | Opposing momentum exit |
| **TIME_STOP** | Maximum hold time reached |
| **TIME / SQUARE_OFF** | Session square-off |
| **MANUAL** | User closed the position |

> The defaults leave the protective extras off because early exits reduced profit on the current Nifty sample. Enable them only after reviewing your own results.

---

## 23. Behavioural guards

The system has four intraday locks.

| Guard | Default | What it does |
|---|---:|---|
| **Daily max loss** | ₹8,000 | Blocks new entries after the realised daily loss cap |
| **Max trades / day** | 6 | Blocks new entries after the trade cap |
| **Max loss streak** | 3 | Blocks new entries after consecutive losses |
| **Manual Stop for today** | — | Blocks new entries until you explicitly resume |

When a guard trips:

- new entries are blocked,
- existing positions keep their stop/target,
- the header banner explains the reason,
- the daily lock shows trades today and the current streak.

The guards are deliberately loose. On the reference sample, the 6-trade cap and 3-loss pause did not bind; tighter settings reduced profit.

---

## 24. AI audit

The AI audit is optional.

- **Fast model** — scanner and news classification.
- **Deep model** — quant and risk debate.
- **Policy** — advisory, veto downgrades, or half size.
- **Cap** — maximum audited calls per replay; default 4 calls / 240 seconds.
- **Grounding** — the AI must use the verified numbers in the signal; ungrounded numerals are discarded.

A reasoning model may take 20–40 seconds per call. That is why the cap exists.

If the AI fails, the deterministic engine remains authoritative.

---

## 25. Data sources and feed status

| Data | Primary | Fallback |
|---|---|---|
| Nifty spot tick | Upstox Market Data Feed V3 | REST quote/candles, Yahoo, historical dataset |
| India VIX | Upstox | Yahoo |
| Option chain | Upstox | None in live mode; stale snapshot |
| News | RSS feeds | None |
| Historical sessions | Upstox 1m import | Yahoo, CSV/JSON import |
| Option OI history | Local chain archive | Reconstructed for older backtests |

### Feed labels

| Label | Meaning |
|---|---|
| **LIVE / UPSTOX** | Fresh real data |
| **STALE** | Last real snapshot; new buy signals suppressed |
| **SIM** | Deterministic simulator |
| **DELAYED** | Feed is older than the freshness gate |

A stale feed is a safety feature, not a failure to hide.

### Market Data Feed V3

When Upstox is connected, Sanyam also opens one read-only V3 WebSocket:

- live Nifty index quote, usually once per second;
- rolling 1m candles and 3m/5m/15m aggregates;
- live ATM option LTP, bid/ask, OI, IV and Greeks;
- automatic reconnect and a REST fallback.

The header shows **FEED V3** when the stream is connected and **REST** when it is
not. Hover the chip for the subscription count and last tick age. The feed is
read-only and never places an order.

---

## 26. Upstox token and daily routine

Upstox access tokens expire at **3:30 AM IST**.

### Every trading morning

1. Open **Settings → Data & Broker**.
2. Click **Connect / Regenerate token**.
3. Complete the Upstox login.
4. Confirm **TOKEN SAVED**.
5. Click **Test Upstox**.
6. Return to **Signals** and refresh.

Without a fresh token:

- the feed becomes **STALE**,
- the chart may show the previous session,
- new buy signals are suppressed,
- the paper broker will not open a new position.

### Market timing

| Time | State |
|---|---|
| 9:00–9:15 | Pre-open |
| 9:15 | Market open |
| ~9:16 | First completed 1m candle |
| ~9:20 | First completed 5m candle |
| 15:30 | Market close |
| 15:20 | Paper MIS square-off |

---

## 27. Option-chain archive

Upstox exposes only the current chain. Sanyam captures it locally while live.

- Automatic capture every five minutes.
- Manual **Capture chain now**.
- Archive snapshots are stored in `data/chain_archive/`.
- Future backtests can use real archived OI.
- Historical OI before the archive began is not available.

---

## 28. Backtests

Backtests use the **same production engine and paper broker**.

- decisions on completed candles,
- next-minute fill,
- one tick slippage,
- full Indian charges,
- intrabar SL before TP,
- 15:20 square-off,
- configurable maximum open positions,
- causal option surface for older sessions.

> Older sessions use a reconstructed option surface because free historical Nifty option-chain data is unavailable. The result is labelled accordingly. Do not treat reconstructed OI as real historical OI.

---

## 29. Walk-forward validation

Walk-forward is the out-of-sample check.

- The profile is locked.
- The test window is never used to choose or tune parameters.
- Train and test results are shown separately.
- Status can be **validated**, **not validated**, or **insufficient sample**.

The current sample is small. More sessions are needed before calling the edge durable.

---

## 30. Limitations and honest boundaries

1. **Paper only.** No real execution.
2. **Small validated sample.** The reference result is five sessions.
3. **No historical option OI before the archive.**
4. **REST data, not tick/order-book data.** True HFT is not possible.
5. **Live hybrid confirmation is not fully automated.**
6. **Daily Upstox token refresh is manual.**
7. **The AI can be slow.** Reasoning models may take 20–40 seconds.
8. **Autonomous mode is snapshot-driven.** It scans on the configured cadence
   (15–300 seconds) and fills at the current option bid/ask, not on ticks. The
   day log is a feed-snapshot log, not a raw tick tape.
9. **The backend must stay running for autonomous entries and exits.** The
   browser can be closed once the backend is up; it is only the control and
   monitoring surface.
10. **In-memory day state is rebuilt from the database.** A restart keeps the
    paper account, positions and log files. A session already traded is not
    rewound.
11. **No guarantee.** Markets change; a backtest is not a promise.

---

## 31. Troubleshooting

### The page does not open

- Confirm `run.sh` / `run.bat` is still running.
- Open `http://127.0.0.1:3011` manually.
- Check `logs/frontend.log`.
- If port 3011 is busy, stop the old process or change `FRONTEND_PORT`.

### The backend does not start

- Check `logs/backend.log`.
- Confirm `.venv` exists.
- Run `./setup.sh` again.
- Confirm Python 3.10+.

### Node or npm is missing on Linux

Install Node.js 20+ or load nvm:

```bash
source ~/.nvm/nvm.sh
nvm use 20
./run.sh
```

### `setup.sh: Permission denied`

```bash
chmod +x setup.sh run.sh
```

### Python venv creation fails

On Debian/Ubuntu:

```bash
sudo apt install python3-venv
```

### The feed is STALE

- Regenerate the Upstox token after 3:30 AM.
- Confirm **Test Upstox** passes.
- Confirm the market is open.
- On weekends and after hours, stale/delayed data is expected.

### No signals

Check, in order:

1. Is the market open?
2. Is the feed fresh?
3. Is the daily lock active?
4. Is event risk RED?
5. Is the opening-range gate active?
6. Is the confluence score below the minimum?
7. Is the spread/premium/charge gate blocking the contract?

WAIT is a valid decision.

### Paper Trade is disabled

- No actionable call,
- market closed,
- stale feed,
- daily lock,
- or a position is already open.

### The AI test times out

- Reasoning models can take 20–40 seconds.
- Lower the cap for replays.
- Use a faster model for the fast role.
- Confirm the base URL and API key.

### The browser alert is silent

- Click once anywhere in the page to unlock audio.
- Confirm the sound toggle is on.
- Check the OS/browser volume and autoplay permissions.

### Windows port already in use

```bat
netstat -ano | findstr :8011
taskkill /PID <pid> /F
```

### Reset the frontend build

```bash
cd frontend
rm -rf .next
npm run build
```

---

## 32. Backup, restore and reset

### Backup

Stop the servers, then copy:

```bash
cp -r data /path/to/backup/
cp .env /path/to/backup/
```

`data/` contains:

- `niftysignal.db` — settings, signals, paper journal, shadow trades
- `paper.db` — live paper account, positions and orders
- datasets
- chain archive
- saved practice results

### Restore

Stop the servers, then copy the backup back into the project root.

### Reset the paper account

Use **Paper → reset icon**. This clears the paper account, positions, orders and paper history.

### Reset the whole local database

> This deletes credentials and history.

Stop the servers first, then remove the database files:

```bash
rm data/niftysignal.db data/paper.db
```

The backend recreates the schema on the next start.

### Reset the daily lock

- Header **Resume day**, or
- **Settings → Strategy & Risk → Reset daily lock**.

---

## 33. FAQ

**Does Sanyam place real orders?**  
No. There is no order-placement endpoint.

**Can I connect Zerodha, Dhan or Angel One?**  
The provider selector lists them, but Upstox is the implemented live market-data path. Do not assume other providers work without checking.

**Does it work after market hours?**  
It shows the last real snapshot, marked STALE or DELAYED. New buy signals are suppressed.

**Why does it say WAIT so often?**  
Because the confluence, event-risk, opening-range and feed gates are deliberately strict. WAIT is a valid position.

**Why did the chart not move at 9:00?**  
9:00–9:15 is pre-open. Regular candles start at 9:15.

**Why did I not get a signal at 9:15?**  
The engine may wait for completed candles and the opening-range gate.

**Can I run it without internet?**  
The simulator can run offline. Live data, news and AI require internet.

**Where are my API keys stored?**  
In the local SQLite settings table, masked in API responses. The database is not encrypted at rest; protect `data/`.

**How do I update Sanyam?**  
```bash
git pull
./setup.sh
./run.sh
```

**Can I use two monitors?**  
Yes. The layout is responsive and the chart/call panels can be viewed side by side on a wide screen.

**Can I use multiple positions?**  
No. The paper broker enforces a configurable maximum number of open positions. Set **Max open positions** in Settings → Strategy & Risk.

**Does the AI decide trades?**  
No. It can confirm, downgrade or veto; the deterministic engine owns the numbers and the risk gates.

---

## 34. Glossary

| Term | Meaning |
|---|---|
| **ATM** | At-the-money; strike closest to spot |
| **OI** | Open interest; outstanding option contracts |
| **PCR** | Put/call ratio |
| **Max pain** | Strike where option holders lose the most at expiry |
| **IV** | Implied volatility |
| **Delta** | Option premium sensitivity to spot |
| **Theta** | Time decay |
| **VWAP** | Volume-weighted average price |
| **EMA** | Exponential moving average |
| **ADX** | Trend-strength indicator |
| **ATR** | Average true range; volatility |
| **Confluence** | Independent checks that agree |
| **R multiple** | Profit or loss divided by initial risk |
| **PF** | Profit factor: gross wins ÷ gross losses |
| **Drawdown** | Peak-to-trough equity decline |
| **MFE / MAE** | Maximum favourable / adverse excursion |
| **Paper trade** | Simulated fill, no real order |
| **Stale** | Last real data; not fresh enough for new calls |
| **PIT** | Point-in-time; only data available at that moment |
| **Walk-forward** | Train on one window, test on unseen later window |
| **OOS** | Out-of-sample |

---

## 35. Safety and disclaimer

Sanyam is educational and research software.

- It does not provide investment advice.
- It does not guarantee outcomes.
- It does not execute real trades.
- Options trading involves substantial risk of loss.
- You are responsible for every real order you place in your broker terminal.

Use paper trading first. Keep position sizes small. Respect the daily lock. If you notice yourself forcing trades, press **Stop for today**.

> **Sanyam** means restraint. The terminal works best when you do.

---

*End of guide.*
