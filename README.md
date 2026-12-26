# Sanyam — Nifty 50 Options Terminal

> **Sanyam (संयम)** means restraint. The terminal is built around that idea: one clear call, a hard risk plan, and the discipline to wait when no setup qualifies.

A human-in-the-loop decision-support terminal for intraday Nifty 50 options. It reads a verified Fibonacci-pivot + candlestick + open-interest context, computes every indicator deterministically, then uses an optional two-model AI audit to confirm, downgrade, or veto a trade card.

> **This application never places, modifies, or cancels orders.** There is no order endpoint in the backend. Execution is manual in your broker terminal. It is educational/research software, not investment advice.

> **Full user guide:** [docs/SANYAM_USER_GUIDE.md](docs/SANYAM_USER_GUIDE.md) — screen-by-screen controls, every setting, daily workflow, troubleshooting and PDF-ready sections.
>
> **Configuration test log:** [docs/CONFIG_TESTS.md](docs/CONFIG_TESTS.md) — every parameter sweep, capital size, trade count, return, PF and drawdown. Raw data: [docs/config_tests.csv](docs/config_tests.csv).

## Quick start (one click)

**Prerequisites:** Python **3.10+**. Node.js **20+** is used by the frontend; if it is not
installed, `setup.sh` / `setup.bat` download the current official LTS build into
`.runtime/node` automatically (Linux and Windows, no sudo/admin needed). Git is only
needed if you want to clone/update the repo. The Experimental branch runs on ports
**8011** (API) and **3011** (UI).

### Windows

1. Double-click **`setup.bat`** once. It creates `.venv`, installs Python and frontend dependencies, ensures Node.js 20+ (portable download if needed), creates/wires `.env`, and builds the UI.
2. Double-click **`run.bat`**. It runs setup automatically if dependencies/build are missing, starts the API and UI in two windows, waits for health, and opens `http://127.0.0.1:3011` in your default browser.
3. Close the **Sanyam API** and **Sanyam UI** windows to stop the servers.

### Linux

```bash
chmod +x setup.sh run.sh
./setup.sh
```

Then:

- Double-click **`Sanyam.desktop`** (created by setup), or
- run **`./run.sh`**

`setup.sh` installs everything, creates/wires `.env`, and builds the UI. `run.sh` runs setup automatically if dependencies/build are missing, starts both servers, waits for them, and opens the default browser. Press **Ctrl+C** or close the terminal to stop both.

### Defaults

| Item | Value |
|---|---|
| Backend | `http://127.0.0.1:8011` |
| Frontend | `http://127.0.0.1:3011` |
| Live data | `NIFTY_SIM=0` by default |
| Logs | `logs/backend.log`, `logs/frontend.log` |
| Local state | `data/` (SQLite, datasets, chain archive — never committed) |
| Config | `.env` (optional; Settings in the UI is the primary path) |

Regenerate the **Upstox token after 3:30 AM IST** on each trading day. Without a fresh token the app shows the last real snapshot as **STALE** and suppresses live buy signals.

### Settings defaults migration

On startup, a versioned one-time migration (`settings_defaults_version` in `app_meta`) brings older local databases onto the current defaults: **50/25 Balanced**, **₹20,000 capital/budget**, **₹3,000 max loss/trade**, **₹4,000 daily max loss**, protection values, autonomous ₹20k paper settings, 2m auto-scan, and the current DeepSeek provider/model configuration. It preserves each machine's API keys, Upstox credentials/token state, daily lock dates and all paper/data history. After the marker is recorded, later user edits are never overwritten.

### LuxAlgo SMC mode (independent engine)

The main dashboard header has an **ENGINE** toggle: **SANYAM** or **LUXALGO SMC**.
LuxAlgo SMC mode is a completely separate Smart Money Concepts engine based on
the 2026 LuxAlgo SMC setup walk-through (internal/swing BOS & CHoCH, confluence
filter, internal/swing order blocks with ATR filter and high/low mitigation,
equal highs/lows, auto-threshold FVGs, daily/weekly/monthly highs & lows,
premium/discount zones and 2R/3R net targets). It does not modify the existing
Sanyam engine, metrics, settings or history; each mode stores its own signal
stream and paper positions are exit-isolated. See [docs/LUXALGO_MODE.md](docs/LUXALGO_MODE.md).

### In-app update (Settings → App Update)

The Experimental app has a local-only **App Update** tab in Settings. It checks `origin/experimental`, shows incoming commits, and can fast-forward, install dependencies, rebuild the UI and restart both servers.

- Requires Git and a **clean tracked working tree** on the `experimental` branch
- Refuses diverged branches or local tracked edits instead of overwriting them
- Preserves `.env`, `data/`, SQLite databases, datasets, logs and paper history
- Runs the updater detached so it survives the API restart; the UI polls progress/logs and reloads when healthy
- If the build fails, the error is shown and the servers are not restarted

See [docs/SELF_UPDATE.md](docs/SELF_UPDATE.md).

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

### Design language

The interface is a **black, white and orange** terminal, not a blue AI dashboard. The wordmark and headings use a modern sans; the palette stays neutral, with orange reserved for action and focus. Bullish/bearish colours stay standard green/red.

- **Signals** keeps the chart and today's call in front of you. Rationale, context and AI audit live in tabs, not in one long scroll. **Click any candle** to inspect its OHLC, range, volume and any call or paper trade on that bar.
- **Paper** groups the account, backtests, validation and data into clear cards.
- **Replay** keeps the session setup together, with every decision traceable.
- **Tooltips** sit on primary controls and on the small info marks next to risk fields, chart toggles and data options. Hover anything unfamiliar; the explanation appears in place.
- Native `title` tooltips are used as a fallback on form fields and icon buttons.

Nothing in the backend, signal engine, risk logic or paper broker changed for this redesign.

![Signals view](docs/screenshots/minimal-signals.jpeg)

![Paper desk](docs/screenshots/minimal-paper.jpeg)

---

## Clean, trader-first UI

The default screen is deliberately small:

- **Signals** — the Nifty chart with pivots, VWAP/EMA, OI walls, candlestick patterns and **call/decision markers**: CE/PE calls, WAIT dots, paper entries, exits and realised P&L, plus **one clear call**: BUY CALL / BUY PUT / WAIT, entry, stop, target, size and confidence. The **CALLS / DECISIONS** toggle hides or restores the markers.
- **Paper** — a separate desk for the simulated account, orders, closed trades, backtests and imported data, plus **manual/autonomous** mode, the day's wallet, **day-wise session logs** and previous-session history.
- **Auto Replay** — choose a date, capital, per-trade loss and daily loss; if the date is not imported it fetches the entire day automatically (Upstox first, Yahoo fallback), runs the real causal backtest, then steps through every decision at 0.5×–8× speed. A **global decision engine** selector in Settings and Replay offers **5m**, **1m**, **5m+1m**, and any custom 1–15 minute cadence; analysis remains 5m/15m. Every call and WAIT row is clickable for a full decision trace: execution, rationale, all confluence checks, market context, AI audit and 1m confirmation. **AI OFF/ON** audits actionable calls and shows the confidence change or veto. A **policy** selector decides whether a downgrade is advisory (confidence only), vetoes the call, or halves size. A Live/Replay toggle returns to the current-market call view with the same engine.
- **Settings** — strategy, risk, AI providers, broker/data and simulator controls live behind one gear button. Risk includes a one-switch **1:1 rupee reward/risk** target, custom cadence, AI audit cap, behavioural guards (max trades/day, consecutive-loss pause) and Upstox token/chain-archive controls. The header carries a **Stop for today** button that blocks new entries until you explicitly resume.

No order terminal, no option-chain wall, no analytics drawer on the signal screen. The complexity is still in the engine; it is just not presented to the trader unless requested.

---

## What the trader gets

Every actionable card answers, in one screen:

| Field | Example |
|---|---|
| Action | `BUY CALL (CE)` / `BUY PUT (PE)` / `NO TRADE (WAIT)` |
| Contract | `NIFTY 15 Dec 2026 26200 CE` |
| Entry window | `10:20 – 10:35 IST · Valid while Spot > 26,175.4` |
| Entry zone | `₹141.2 – ₹145.1` |
| Size | `2 lots × 65 = 130 qty · Capital ₹18,636` |
| Stop | `₹126.15 (-12%, max loss ₹2,315 including costs)` |
| Net target | `₹169.68 (+17.9% net after ₹87 charges · ₹3,336 profit)` |
| Confidence | `67/100` with a seven-block anatomy |
| Why | Pivot, pattern/OI, trend/flow bullets |
| Invalidation | `5m close back below R2 (26,158) or PCR flips down` |
| Gates | Spread, charges, staleness, event risk, expiry, R:R |
| AI audit | Verdict, model, latency, grounding status, veto |

**Paper engine:** manual or autonomous execution on the same card, a wallet that
rolls over (or starts fresh) each day, independently monitored multi-positions,
and day-wise logs of every feed snapshot, decision, order and event.

---

## Architecture

```text
NSE option chain ──┐
NSE/Yahoo candles ─┼─► MarketService ─► Snapshot builder ─► deterministic quant engine
India VIX ─────────┘   (cached, timed)      (1m/3m/5m/15m)          │
                                                                   ├─ Fibonacci pivots (D/W)
Indian RSS news ───► event risk (GREEN/AMBER/RED)                  ├─ candlestick patterns
                                                                   ├─ VWAP / EMA / ATR / RSI / MACD / ADX
                                                                   ├─ OI walls / PCR / max pain / quadrants
                                                                   └─ six-setup state machine + gates
                                                                             │
                                                              optional AI pipeline (LangGraph-style DAG)
                                                              quant audit (deep) ── news audit (fast)
                                                                   └──── deterministic risk gate ────┘
                                                                             │
                                   signal card + genuine paper broker + shadow tracker
                                                                             │
                                      causal historical practice / replay runner
                                                     (same PaperBroker class)
                                                                             │
                                              FastAPI REST + WebSocket ─► Next.js dark terminal
```

### Backend (`backend/`)
- `market/` — calendar (IST sessions, expiries), providers, deterministic simulator, RSS news.
- `quant/` — pivots, indicators, candle patterns, option-chain analytics, microstructure, sizing, state machine.
- `ai/` — universal provider layer + multi-agent pipeline with numeric grounding.
- `services/` — scans, paper monitoring, shadow resolution, analytics, replay/backtest.
- `store.py` — SQLite settings, signals, paper trades, shadow trades, caches.

### Frontend (`frontend/`)
Next.js 16 + React 19 + Tailwind 4 + `lightweight-charts` v5 + Zustand + Sonner.

---

## Quick start

### 1. Backend

```bash
cd /home/soham/Projects/NiftySignal
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8011
```

### 2. Frontend

```bash
cd frontend
npm install
PORT=3011 npm run dev    # http://localhost:3011 (localhost only)
```

On this workspace Node 22 is available at `/tmp/opencode/node/node22/bin`; `scripts/dev.sh` detects it automatically.

### 3. One-command dev (both servers)

```bash
./scripts/dev.sh
```

`dev.sh` starts the deterministic simulator by default. Use `NIFTY_SIM=0 ./scripts/dev.sh` for live-first data.

- Backend: `http://127.0.0.1:8011` (docs at `/docs`)
- Frontend: `http://localhost:3011`

### Demo / offline mode

The simulator is deterministic and fully exercises every button. It is **always labelled `SIM FEED`**.

```bash
NIFTY_SIM=1 .venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8011
```

Inside **Settings → Simulator & Alerts** choose:
- **Scenario:** Auto / Trend day / Range chop / R2 rejection.
- **Sim session time:** e.g. `10:30` or `12:15` (blank = session close).

The top bar also exposes the scenario dropdown when the simulator is active.

---

## Data-source policy (no fake OI on real prices)

1. **Upstox (preferred when configured):** real Nifty/India VIX 1-minute candles, real option chain with OI, bid/ask, IV and Greeks.
2. Otherwise try the NSE option-chain endpoint with cookie warm-up.
3. If NSE is reachable, use NSE OI + Yahoo/NSE intraday candles for the missing legs.
4. If Upstox/NSE cannot provide a real chain, serve the **last real snapshot as STALE** and suppress new calls. The simulator is only used when `NIFTY_SIM=1` is explicitly set for development.
5. Every snapshot carries a single `source` and per-feed timestamps.
6. Stale data suppresses live buy signals; the badge shows `LIVE`, `DELAYED`, `STALE · NO LIVE DATA`, or `SIM FEED`.
7. Auto-scan and manual scans use the same gates. Repeated identical setups are reused for 15 minutes.
8. While live on Upstox, the real option chain is archived locally every five minutes so future backtests can use real historical OI.

India VIX comes from Upstox (`NSE_INDEX|India VIX`) or Yahoo (`^INDIAVIX`) as fallback. Headlines come from Moneycontrol, Economic Times, Mint, Business Standard and NDTV Profit RSS; items older than 10 days are ignored.

### Upstox Market Data Feed V3 (realtime)

When Upstox is configured, Sanyam opens one read-only **Market Data Feed V3**
WebSocket:

- subscribes to `NSE_INDEX|Nifty 50` and the ATM ± 10 option strikes,
- decodes the official protobuf schema (`backend/market/feed_v3.py`),
- updates the index quote about once per second,
- builds rolling 1m candles from ticks and aggregates 3m/5m/15m,
- overlays live LTP, bid/ask, OI, IV and Greeks on the option chain,
- reconnects automatically and falls back to REST when the feed is down,
- exposes `GET /api/feed/status` and streams `/ws/live` to the UI.

The header shows **FEED V3** when connected, **REST** when it is not. The feed is
read-only and never places an order. One connection and ~43 subscriptions are
used, well inside Upstox's limits (2 connections, 2,000 full-mode keys).

### Upstox read-only data setup

1. Create an app at [Upstox Developer Apps](https://account.upstox.com/developer/apps).
2. Set the redirect URI to `http://localhost:8011/api/broker/upstox/callback` (or update the field in Settings to match your app).
3. In **Settings → Data & Broker**, choose **Upstox (read-only)**, paste the API key, secret and redirect URI, then click **Connect / Regenerate token**. Complete the Upstox login in the new tab.
4. Or paste a manually generated access token. Tokens expire at **3:30 AM IST**; Upstox does not issue refresh tokens, so reconnect daily.
5. Click **Test Upstox**. When it is green, restart with `NIFTY_SIM=0` to use live Upstox data.
6. In **Paper → Data**, use **Fetch Upstox 1-minute** to import past Nifty sessions. Upstox 1-minute history goes back to 2022; older ranges need chunked requests.

The token is stored only in local SQLite and is masked in every API response. The app has no order-placement endpoint.

---

## Market sentiment + multi-timeframe context

`backend/market/sentiment.py` produces a deterministic score from headline tone,
PCR, max-pain distance, India VIX and scheduled event risk. No news is neutral;
the score then falls back to options + VIX. `GET /api/sentiment` exposes it.

`backend/quant/context.py` scores every candidate on 12 independent checks:
15m trend/RSI/MACD, session anchor, 3-bar micro momentum, sweep/reclaim, volume
profile (POC/VAH/VAL), opening range, ATR compression/expansion, sentiment
alignment, OI confirmation, 3-bar ignition, range location and target geometry.

The result is a bounded score nudge plus an optional hard gate (`context_mode`,
`min_confluence`). Research profiles require 8/12 checks; tier D is blocked and
continuation setups need 15m agreement. See [docs/STRATEGY_LAB.md](docs/STRATEGY_LAB.md).

---

## Universal AI provider layer

**Settings → AI Providers** exposes two independent roles:

| Role | Used for | Suggested |
|---|---|---|
| **Fast** | news/macro classification | `gpt-4o-mini`, `gemini-2.5-flash`, `claude-haiku` |
| **Deep** | quant/OI audit + risk debate | `gpt-4o`, `gemini-2.5-pro`, `claude-sonnet-4`, custom |

Providers: **OpenAI**, **Google Gemini**, **Anthropic Claude**, **OpenCode Go / OpenAI-compatible** (OpenRouter, Groq, Together, DeepSeek, Ollama, vLLM), plus **Mock (offline deterministic test)**. The mock provider needs no key and returns grounded JSON from the verified payload; use it to test the wiring, never for live decisions.

The settings form auto-fills the provider base URL, offers a model dropdown with the provider's presets, and still accepts a custom model ID. **Load from provider** fetches the live model catalog where the API supports it (OpenAI, Gemini, Anthropic, OpenRouter, Groq, DeepSeek, Ollama and OpenCode Go). The form no longer resets while you type: background state polling cannot overwrite an in-progress key or provider selection.

**OpenCode Go** uses `https://opencode.ai/inference/go/openai/v1`. The gateway requires a stable `x-opencode-session` header and a real client user agent; Sanyam sends both automatically. The model you want is displayed as **DeepSeek V4.1 Flash 1017**; its API model ID is `deepseek-v4.1-flash`. The canonical/build name `deepseek-v4.1-flash-1017` is not the chat model ID. **Load from provider** fills the live list with human names and IDs, and the OpenCode card has a one-click **Use DeepSeek V4.1 Flash 1017** preset. Reasoning models such as this one are automatically given at least 6000 completion tokens; their hidden reasoning otherwise consumes the whole budget and returns an empty JSON body.

For OpenCode Go:
1. Provider = `OpenCode Go / OpenAI-Compatible Gateway`
2. Base URL = your gateway root ending in `/v1`
3. Model ID = the exact model, e.g. `deepseek-v4.1-flash`
4. API key = gateway key
5. **Test Connection & Latency** → shows HTTP status, milliseconds, model echo, and a diagnostic on failure.

Keys are stored locally in SQLite, masked in every API response, and can also come from `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, etc.

### Zero-hallucination contract
- The engine owns **every number** (strike, premium, lots, SL, target, pivot, OI).
- The AI can only `CONFIRM`, `DOWNGRADE`, or `WAIT` and adjust confidence by ±10.
- AI-authored numerals are checked against the verified snapshot. Any ungrounded value (e.g. a fabricated `27,999.99`) causes the entire AI rationale to be **discarded** and the deterministic rationale retained.
- A WAIT verdict vetoes a buy card. An AI news escalation can tighten risk but never loosen it.
- The deterministic risk gate (event risk, feed freshness, daily lock, spread, charges, R:R, sizing, expiry) cannot be bypassed by a model.

Verified behaviours (with a local OpenAI-compatible mock):
- CONFIRM +3 confidence, grounded rationale.
- Fabricated levels → `grounded:false`, rationale discarded, warning shown.
- WAIT → card changed to `NO_TRADE`, veto reason shown.
- Primary failure → fallback to the other role.

---

## Genuine paper broker + historical practice

### Paper broker (not a spreadsheet)
`backend/paper/broker.py` is a real simulated broker with a separate account
(`data/paper.db`):

- cash, equity, realized/unrealized P&L, deployed premium
- market and limit orders, fills, order ledger, per-leg charges
- long-only option positions (sell orders only close an existing long)
- entry at ask + 1 tick, exit at bid − 1 tick
- SL/TP monitoring with gap-aware intrabar exits and 15:20 MIS square-off
- optional **profit ratchet**: arms after a real gain, then exits when the trade gives back a configured share of the *peak gain* — the floor never drops below entry
- optional **momentum exit**: closes only when completed 1m/3m/5m/15m flow flips hard against the position, the score clears a floor, and the trade has a minimum profit buffer
- optional break-even/trailing/time stop (off by default)
- live exit monitor every 5–60 seconds (default 10s); replay evaluates once per completed 1m bar
- behavioural tail guards: max **6 trades/day**, stop after **3 consecutive losses**, and a manual **Stop for today** kill switch
- MFE/MAE tracking, configurable max open positions, daily loss lock
- full Indian charge schedule on both legs

The behavioural guards are deliberately loose. On the five real Upstox sessions
the default 6/3 settings changed nothing (max 4 trades/day, max 1 loss in a row),
while a 2-trade cap cut the result to ₹5,721 and a 1-loss pause cut it to ₹773.
They are tail-risk guards against the “I’m up, let me press” failure mode, not a
new entry filter.

Try it: take an actionable signal → **Paper Trade** → **Paper Book**; or use
the REST endpoint below. There is still no real order endpoint.

### Manual vs autonomous paper engine

Sanyam can run the paper account in two modes. The toggle is in the header and
on the Paper desk:

| Mode | Behaviour |
|---|---|
| **Manual** | The engine still scans and suggests calls. You decide when to press **Paper Trade**. Stops, targets and the exit monitor still run on every open position. |
| **Autonomous** | A backend loop scans on the saved strategy/risk settings during market hours and opens paper positions by itself. Exits stay with the same independent monitor (SL, target, profit lock, momentum, 15:25 square-off). |

The autonomous loop is deliberately conservative:

- paper orders only — there is no real broker order path,
- only on a trading day, 09:15–15:30 IST,
- only when the saved feed is fresh and the market session is open,
- the saved strategy, confluence, sizing and risk settings are used unchanged,
- daily loss cap, max trades/day, loss-streak pause, **Stop for today** and
  `max_open_positions` all still apply,
- duplicate signals and the exact same contract already open are skipped,
- stale Upstox snapshots suppress new buys rather than inventing a fill,
- the browser auto-scan pauses in autonomous mode so decisions are not duplicated.

##### Fast scan trigger (default, can be toggled off)

The backend decision loop runs on the live feed in both manual and autonomous
paper mode. It does not wait for the browser's old 2-minute timer:

| Trigger | Behaviour |
|---|---|
| **Fast scan (default, 5s)** | Re-checks the engine every few seconds on the live feed. A call must repeat on two consecutive checks before it is saved or auto-traded. It is not an intrabar engine: setups still form on completed candles. |
| **Candle close** | Keeps the old behaviour: only act at the configured decision cadence. |

The interval is configurable from **2–60 seconds** in **Settings → Strategy & Risk
→ Fast scan trigger**. The fast scan can be toggled on/off from the header chip
or from this setting. In fast-scan mode the browser auto-scan is disabled because
the backend owns the cadence. Probes run without AI so the check stays fast; the
engine's risk gates, hard stop, daily loss cap, trade cap and position limit
still apply. Fast scan only checks more often — it does not create intrabar
entries. The header chip reads **5S SCAN** when on and **CANDLE CLOSE** when off.

#### WAIT readiness and the 12 checks

A WAIT is not an empty 0/100. Every live decision now carries a **market
readiness** score built from the same 12 independent checks:

- the call card shows **READY x/100** instead of a zero confidence;
- the **Context** tab lists all 12 checks with PASS/FAIL and the measured
  detail (15m trend, anchor, micro-momentum, sweep/reclaim, volume profile,
  opening range, volatility, sentiment, OI confirmation, ignition, range
  location, target geometry);
- the **Sessions** decision log stores the same 12 checks for every five-second
  probe, so the audit trail is complete;
- the latest live decision is shown in memory between saved signals, so the
  card updates as the check set changes;
- every decision carries a **trade hypothesis**: the nearest trigger, how far
  away it is, what must happen (close, volume, OI, confluence, HTF, contract and
  risk gates), the success path and the invalidation. An alternate path shows
  the other side of the range.

The 15m HTF check now uses **EMA9/21 while EMA50 is warming**, and falls back to
5m RSI when 15m RSI is not ready. This removes the old structural fail that made
the check impossible for most of the session.

READY is market alignment, not trade confidence. A high readiness with no
completed-bar setup is still a WAIT.

### Wallet roll-over

Set the wallet before the first trade of the day, on **Paper → Account →
Paper session**:

| Wallet rule | Meaning |
|---|---|
| **Continue previous wallet** | Start today with the previous session's ending equity. This is the default. |
| **Start with new fund** | Start today with the amount you type. Trade history is kept; realized P&L for the new session starts at zero. |

After the first trade the choice is saved for the next session — it cannot
rewrite a day that has already traded. On a weekend or holiday the same control
saves the rule for the next trading session. The paper account is never mixed with the
real broker account.

#### Day-wise logs

Everything is written under `data/sessions/YYYY-MM-DD/`:

| File | Contents |
|---|---|
| `feed.jsonl` | Five-minute heartbeat snapshots (spot, VIX, PCR, max pain, walls, session, feed health) plus a snapshot for every scan |
| `decisions.jsonl` | Every scan: action, setup, contract, entry/stop/target, confluence tier, AI verdict, no-trade reasons, skip reason, market context |
| `orders.jsonl` | Every simulated BUY/SELL: quantity, fill, charges, exit reason, realized P&L |
| `events.jsonl` | Session start/close, mode changes, wallet changes, autonomous entries/rejections, market phase, errors |
| `session.json` | Final day summary written at 15:30 |

The **Paper → Sessions** tab shows these day by day with live refresh and JSONL
export. Click a decision for the full record, then **Open full signal trace** for
the replay-style trace: setup, rationale, invalidation, score anatomy,
confluence, AI audit, market context and sizing. Open and closed positions and
paper orders carry a **Why** button that opens the same trace with the actual
fill, exit and net P&L attached. Logs are local and gitignored.

```http
GET  /api/paper/session                    # today's session + recent sessions
POST /api/paper/session/config             # mode, scan cadence, feed cadence, AI in auto
POST /api/paper/session/start              # continue or new-fund wallet
GET  /api/paper/sessions?limit=30
GET  /api/paper/sessions/2026-12-14/logs?kind=decisions&tail=200
```

`kind` is `feed`, `decisions`, `orders` or `events`.

### How exits decide (and why the default is not “exit on a down candle”)

A trade is **not** closed just because price turns down. That rule tested badly:
on the five real Upstox sessions it cut winners that later reached target. The
broker therefore keeps the hard stop and target as the base policy, and adds
optional protective layers:

| Policy | Trigger | What it protects |
|---|---|---|
| Hard SL | Original stop (ATR/percentage blended) | Maximum loss per trade |
| Target | Net target after charges | Profit objective |
| Profit ratchet | Prior close gain ≥ arm % | Gives back only a share of the **peak gain**, floor ≥ entry |
| Momentum exit | Opposing completed 1m/3m/5m/15m flow ≥ score gate | Reversal after the trade already has a buffer |
| Break-even / trail / time stop | Prior MFE / hold time | Optional, off by default |

Real-Upstox 5-session comparison (₹1,00,000, 5m, 8 baseline trades):

| Configuration | Trades | Net P&L | Win | PF | Max DD |
|---|---|---|---|---|---|
| Hard SL/TP only (default) | 8 | **₹16,329** | 62.5% | 5.36 | 2.65% |
| Profit lock 10% arm / 30% giveback | 10 | ₹8,303 | 60.0% | 2.84 | 3.09% |
| Profit lock 20% arm / 50% giveback | 8 | ₹14,077 | 62.5% | 4.76 | 2.71% |
| 20% lock + 3m momentum exit (+8% buffer) | 8 | ₹14,220 | 62.5% | 4.79 | 2.71% |
| 1m momentum exit (+5% buffer) | 8 | ₹4,042 | 62.5% | 2.08 | 3.27% |
| 5m momentum exit (+8% buffer) | 8 | ₹10,916 | 62.5% | 3.91 | 3.29% |
| 3m momentum exit (+8% buffer) | 8 | ₹14,220 | 62.5% | 4.79 | 2.71% |

> These exit-policy numbers were measured before the 10-minute close window and
> configurable multi-position changes. Current defaults may produce a different
> trade count.

The sample is small, so the result is reported rather than hidden: early exits
lowered expectancy because the winners pulled back before continuing. The
defaults stay off. If you want give-back protection, the least damaging preset
is **Protect: arm 20%, give back 50% of peak gain**; a 1m momentum exit should
only be used after learning the trade's normal noise. None of this is a claim of
HFT execution: Upstox REST is not a tick/order-book feed, and the replay
granularity is 1m.

### Full-screen call + sound
Every new BUY_CALL / BUY_PUT signal and every broker close (SL, target, profit
lock, momentum exit, square-off) raises a 5-second full-screen alert with the
contract, entry/stop/target or exit/net P&L, and a rising (buy) or falling
(sell) chime. Sound honours **Settings → Simulator & Alerts → sound alerts** and
is unlocked on the first click/keypress so auto-scan alerts can still be heard.
Replay is intentionally silent per-step; the alert is for live/paper calls.

### Causal historical practice
`backend/replay/` replays the **exact production engine and PaperBroker** over a
point-in-time historical session:

- only candles up to the decision minute; 3m/5m/15m resampled from the visible slice
- prior-session pivots, prior-close VIX
- option OI/IV evolved forward from opening OI using only realised returns so far
- news filtered by publication time; no future headlines
- day high/low only from visible candles
- decisions on completed 5m bars, fills on the **next 1m** ask/bid + 1 tick
- intrabar SL before TP, gap-through fills, full charges, 15:20 square-off

Free intraday NSE option-chain history is unavailable, so the option surface is
**reconstructed causally** (Black-Scholes + a causal OI/IV model). Recent spot
candles can be **real Nifty 1m** (Yahoo, last ~7 sessions). Every result carries
its provenance; nothing is presented as a real option tick replay.

Run it from **PAPER PRACTICE** in the bottom drawer, or:

```bash
curl -X POST http://127.0.0.1:8011/api/practice/run \
  -H 'content-type: application/json' \
  -d '{"source":"real","days":5,"starting_cash":100000}'
```

Results include net P&L, return, win rate, profit factor, expectancy, avg R,
max drawdown, charges, gap-through stops, win capture, equity curve, daily
results, every trade, setup attribution, skip reasons and the exact information
available at entry.

### Data Lab — import any past-day chart/stats export
The **DATA LAB** accepts CSV/JSON/ZIP/HTML-table/direct-URL exports of a past
session and replays them through the same point-in-time engine and paper broker:

- Nifty 1m OHLCV chart export required; prior H/L/C and VIX optional
- optional intraday option-chain rows (`ts,strike,type,ltp,oi,chg_oi,iv,bid,ask,volume`) or JSON with both series
- quality report: bars, gaps, duplicates, OHLC consistency, option rows/strikes
- **chart** view with signal markers
- **practice** on one session or all imported sessions
- no future rows: each decision sees only rows at or before its minute
- direct **Upstox 1m** import for past sessions
- direct **Yahoo 1m** import for the last ~7 sessions
- no chart-image OCR; use the site’s CSV/JSON export

See [docs/DATA_LAB.md](docs/DATA_LAB.md). The trader/broker readiness review,
capability checklist and locked scope are in
[docs/TRADER_READINESS.md](docs/TRADER_READINESS.md). The current evaluation is documented in
[docs/STRATEGY_LAB.md](docs/STRATEGY_LAB.md): multi-timeframe confluence,
deterministic sentiment, AI audit (including an offline mock provider), 7 real
sessions, walk-forward split and 30/60 synthetic sessions. The earlier
deterministic-only run is kept in [docs/LAST3_TEST.md](docs/LAST3_TEST.md).

### Evaluation snapshot (current Upstox build)
Real Upstox Nifty 1m spot, 7–11 Dec 2026. Locked max-profit profile, ₹1,00,000
capital, ₹1,00,000 budget, ₹3,000 max loss/trade, ₹8,000 daily loss.

| Mode | Trades | Win rate | Net P&L | PF | Max DD |
|---|---:|---:|---:|---:|---:|
| **5m** | 8 | 62.5% | **+₹16,329** | **5.36** | **2.65%** |
| 1m | 10 | 60.0% | +₹20,101 | 4.28 | 2.57% |
| 5m + 1m confirmation | 6 | 33.3% | +₹4,769 | 1.66 | 9.23% |

The 5m profile is the production default. 1m has more profit but more trades,
fees and noise. The hybrid was worse on this sample. Walk-forward train 3–7 Dec /
test 8–11 Dec produced 8 test trades and is still **insufficient-sample** for a
validated edge. Options are causally reconstructed; live Upstox chain data is
real, but historical option OI is not yet available before the archive.

Full review: [docs/TRADER_READINESS.md](docs/TRADER_READINESS.md).
Evaluation: [docs/STRATEGY_LAB.md](docs/STRATEGY_LAB.md).

---

## Quant engine

### Fibonacci pivots (previous day and previous week)
```
P  = (H + L + C) / 3
R  = H - L
R1 = P + 0.382R     S1 = P - 0.382R
R2 = P + 0.618R     S2 = P - 0.618R
R3 = P + 1.000R     S3 = P - 1.000R
```
Also computed for comparison: classic pivots, CPR (pivot/BC/TC + narrow flag), Camarilla H1-H4/L1-L4. The UI toggles Spot/Futures and Fib/Classic/Camarilla overlays. Weekly levels use the prior completed week.

### Confluence
- Candles: 1m, 3m, 5m, 15m.
- Patterns: hammer, inverted hammer, shooting star, engulfing, morning/evening star, tweezers, pin bars (wick/body ≥ 2.5), three soldiers/crows, Marubozu, inside-bar compression/breakout.
- Indicators: VWAP + ±1σ/±2σ, EMA 9/21/50 + slope, ATR(14), RSI(14) + divergence, MACD(12,26,9), ADX(14) with ±DI, volume z-score, opening range, VPIN-style signed-volume order flow.

### Option chain
- ±10 strikes around ATM, CE/PE OI, ΔOI, LTP, IV, volume, bid/ask, depth.
- PCR + intraday PCR change, max pain, IV skew, OI walls (nearest high-OI strike + fresh writing).
- Smart-money quadrant: long buildup, short covering, short buildup, long unwinding.

### Six setup families
1. Bullish pivot breakout → CE (target R1/R2)
2. Bearish pivot breakdown → PE (target S1/S2)
3. R1/R2 rejection → PE (target P)
4. R1/R2 breakout continuation → CE (target next R)
5. S1/S2 bounce → CE (target P)
6. S1/S2 breakdown continuation → PE (target next S)

Plus **breakout pullback/retest** and **post-rejection follow-through** entries added during the trader audit.

Every candidate is scored on level, pattern, trend, momentum, OI, flow and regime blocks (0–100). Breakout continuation requires a higher confidence floor (80) than a retest/rejection (60–62).

### Non-bypassable gates
- **Trend confirmation:** ADX ≥ 20/22 and EMA alignment; no fresh breakout while ADX is still warming up.
- **Range/whipsaw:** P-crossing count, efficiency ratio, ADX and volume; no P breakout in a confirmed chop.
- **Late entry:** breakouts cannot be chased >1.8×ATR; mean-reversion cards use a target-relative limit.
- **Closing hour:** no fresh entry inside the last 10 minutes.
- **Opening range:** 09:15–09:30 blocked unless the score is ≥85.
- **Midday chop:** 11:30–13:30 requires volume expansion.
- **Event risk:** GREEN / AMBER (size ×0.5) / RED (no new trades).
- **Expiry:** far-OTM blocks after 13:30 on expiry Tuesday.
- **Staleness:** chain older than 15s suppresses live entries.
- **Liquidity:** spread ≤1.5%, two-sided quote.
- **Charges:** round-trip friction ≤1.5% of deployed premium.
- **Reward/risk:** net target must exceed the net stop; marginal cards get warnings.
- **Daily circuit breaker:** locks new signals at the daily loss cap (manual reset override).

---

## Sizing and Indian F&O charges

Lot size: **65 units** (NSE Nifty).

```
max_lots_by_budget = floor(budget / (premium × 65))
max_lots_by_risk   = floor(max_loss / (SL_points × 65))
recommended_lots   = min(both)
```

If zero: the card refuses to invent a size and tells the user to lower the premium strike, raise the budget/risk cap, or use paper mode.

Round-trip charges modelled:
| Component | Rate |
|---|---|
| Brokerage | ₹20 × 2 orders |
| NSE exchange transaction | 0.035% of premium turnover |
| SEBI turnover | ₹10/crore |
| STT (sell) | 0.1% of sell premium |
| Stamp (buy) | 0.003% |
| NSE IPFT | 0.0005% |
| GST | 18% on brokerage + exchange + SEBI + IPFT |

The **net target price is solved iteratively** so the trader pockets the requested net return *after* all of the above. Targets are capped by the next pivot-implied option move; if that cap produces a marginal net return, the card says so explicitly.

---

## Terminal guide

- **Top bar:** spot, futures + basis, India VIX + regime, PCR + change, max pain, session clock, feed badge, event risk, Scan Now, auto-scan (OFF/1m/3m/5m), paper/signal-only mode, risk guard, settings.
- **Left (≥1280px):** capital/budget/max-loss/daily-loss/target/SL, presets, advanced gates, daily P&L progress, daily lock + reset, active exposure and sizing math.
- **Center:** candlestick chart with pivot/VWAP/EMA/OI-wall/pattern overlays, timeframe buttons, spot/futures, fib/classic/camarilla; below it the CE/PE OI wall visualizer, ΔOI mode, ±5/±8/±10 strikes, PCR, max pain, quadrant.
- **Right:** actionable card, confidence ring/anatomy, AI audit trail, engine candidates, Paper Trade, Copy Order Details, Skip (shadow tracker), paper book with live MTM and manual close.
- **Bottom drawer:** live headlines + event calendar; Signal Lab (win rate, expectancy, profit factor, Brier calibration, setup attribution, shadow counterfactual, refresh backtest); Replay/Backtest with date, timeframe, play/step, chart markers and per-signal outcomes.
- **Settings:** AI providers, read-only broker adapters, simulator scenario/time and alerts.

Buttons are intentionally explicit: every control maps to a backend action or a local chart/UI toggle.

---

## API (read-only / decision support)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/state` | snapshot + active signals + paper trades + daily lock |
| GET | `/api/feed/status` | Upstox V3 feed connection, subscriptions and last tick |
| POST | `/api/signals/scan` | run quant + optional AI audit |
| GET | `/api/signals` | signal history |
| POST | `/api/signals/{id}/paper` | send a paper market order for a signal |
| POST | `/api/signals/{id}/dismiss` | skip + shadow record |
| GET | `/api/paper/account` | cash, equity, realized, unrealized, deployed |
| GET | `/api/paper/positions` | open paper positions with live marks |
| GET/POST | `/api/paper/orders` | order ledger / manual paper order |
| POST | `/api/paper/positions/{id}/close` | close a paper position at bid |
| POST | `/api/paper/reset` | reset the paper account |
| GET | `/api/paper/session` | today's paper session + recent sessions |
| POST | `/api/paper/session/config` | manual/autonomous mode, scan and feed cadence |
| POST | `/api/paper/session/start` | continue the previous wallet or start a new fund |
| GET | `/api/paper/sessions` | day-wise session history |
| GET | `/api/paper/sessions/{day}/logs` | `feed` / `decisions` / `orders` / `events` for a day |
| POST | `/api/practice/run` | run causal historical paper practice |
| GET | `/api/practice/latest` | last practice result |
| GET | `/api/datasets` | imported past-day datasets |
| POST | `/api/datasets/import` | upload base64 CSV/JSON/ZIP chart/stats |
| POST | `/api/datasets/import-url` | import a direct CSV/JSON/table URL |
| POST | `/api/datasets/fetch-yahoo` | free Nifty 1m for last ~7 sessions |
| DELETE | `/api/datasets/{id}` | delete a dataset |
| GET | `/api/replay?dataset_id=...` | replay an imported session |
| GET | `/api/analytics` | paper stats, calibration, attribution |
| GET | `/api/replay?date=YYYY-MM-DD&tf=5m` | step-through replay |
| POST | `/api/backtest/refresh` | rebuild attribution replay |
| GET | `/api/news` | RSS aggregation |
| GET | `/api/sentiment` | deterministic news + PCR + VIX sentiment |
| GET/PUT | `/api/settings` | masked settings |
| POST | `/api/settings/test-ai` | connection + latency |
| GET | `/api/providers` | provider presets |
| GET | `/api/broker/status` | read-only broker status |
| GET | `/api/validation/lock` | locked strategy parameters |
| POST | `/api/validation/walkforward` | locked train/test walk-forward |
| GET | `/api/market/chain-archive` | local option-chain archive status |
| POST | `/api/market/capture-chain` | capture the current Upstox chain |
| WS | `/ws/live` | 1-second V3 ticks + rolling candles; 4-second REST fallback |
| WS | `/ws/scan/{id}` | scan node progress |

There is deliberately **no real-broker order endpoint**. `/api/paper/orders` only touches the simulated paper account.

---

## Verification

```bash
NIFTY_SIM=0 .venv/bin/python -m unittest discover -s tests -v
```

107 tests cover pivot formulas, lot/charge/net-target math, chain walls/PCR/max pain, candle patterns, IST session minutes, expiry Tuesdays, simulator determinism, indicator warm-up, paper-broker fills/charges/P&L, no-naked-short rejection, causal replay (only past candles, no future news, evolving OI), past-day dataset import/validation/replay, practice smoke tests, day-wise session logging, paper-engine entry gates (market open, stale feed, duplicate contract, position limit), wallet roll-over (continue vs new fund), the session-start route (holiday save + amount validation), SQLite connection lifecycle, feed-health labels, the pre-open gate, V3 candle aggregation / option-chain overlay, the fast-scan defaults/dedupe key, the 12-check WAIT readiness context, the 15m HTF warm-up fallback, trigger hypotheses, and the ephemeral latest-decision feed.

Manual end-to-end checks performed:
- Backend + frontend start with zero console errors.
- All REST endpoints exercised; WebSocket `/ws/live` returns ticks; scan progress streams.
- AI provider switch, test connection/latency, fallback, grounding discard and WAIT veto tested with a local OpenAI-compatible mock.
- Fibonacci values verified against manual arithmetic.
- Nifty lot size 65 and the full charge schedule verified.
- Every UI control exercised: scan, auto-scan arm, paper/signal mode, risk presets, apply recalculation, daily lock and reset, chart toggles, OI modes, copy, paper trade/close, paper account reset, skip, settings tabs, test connection, replay load/step/chart, backtest refresh, news tab, analytics tab, practice run and provenance.
- Paper broker end-to-end verified: buy fill → charge → mark → SL/TP close → cash/realized reconciliation.
- Practice verified with real Nifty 1m spot for 5 sessions and a 20-session causal simulator run.

### Trader audit
See [docs/TRADER_AUDIT.md](docs/TRADER_AUDIT.md) for the three-scenario review, concrete before/after findings, and the refinements implemented (ADX/whipsaw/chop filters, ATR-blended stops, pullback entries, closing-hour block, charge/premium/R:R gates, signal cooldown, slippage in replay).

For the full paper-account evaluation with fills, charges, SL/TP and cash accounting, see [docs/PAPER_EVALUATION.md](docs/PAPER_EVALUATION.md). The headline: real Nifty 1m spot over 5 sessions produced 8 trades, 50% win rate, +₹614.04 (+0.61%), PF 1.06 and a 7.2% max drawdown. These are illustrative results, not live performance and not a promise. The design goal is discipline: the range scenario produces **zero trades** rather than a whipsaw.

---

## Limitations

- NSE endpoints frequently block automated clients; the deterministic simulator is the fallback and is clearly labelled.
- The **paper** broker is fully simulated and functional. The external broker adapter remains a read-only configuration stub; live broker WebSocket/order-book feeds are a roadmap item.
- Replay/practice options are **causally reconstructed** (Black-Scholes + causal OI/IV); free intraday option-chain history is unavailable. Real Nifty 1m spot is used where available.
- Option stop-losses can gap through the stop. Two real-spot practice trades lost 17–19% against a nominal 12% stop; size for a 1.5× stop stress or skip expiry-eve/low-premium cards.
- Replay is not exchange tick data and has no historical option OI unless you import an intraday option-chain file. Use it to validate wiring, discipline and relative setup performance, not to claim a live backtest edge.
- Data Lab does not OCR chart screenshots. Import the site's CSV/JSON export or a direct data URL; a spot-only file uses reconstructed options. Wide option-chain tables must be reshaped to the long format.
- Option-chain OI when the NSE chain is unavailable is never fabricated onto real prices.
- AI keys are stored locally in SQLite (single-user, localhost-only). Do not expose this app to the internet without adding authentication and TLS.
- Confidence calibration is based on a small simulated sample; recalibrate against your own paper journal.

## Disclaimer

Educational and research use only. Options trading involves substantial risk of loss. Sanyam does not provide investment advice, does not guarantee outcomes, and never executes trades. You are responsible for every order you place.
