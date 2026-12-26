# LuxAlgo SMC Mode

The Experimental terminal has two **independent** decision engines:

| Mode | Engine | Decision inputs |
|---|---|---|
| **Sanyam** (default) | Existing pivot + candlestick + OI + 9/21 EMA scalping engine | Unchanged |
| **LuxAlgo SMC** | Standalone Smart Money Concepts engine (`backend/quant/luxalgo.py`) | Completed candles + option quotes for contract execution only |

Switch with the **ENGINE** toggle in the main dashboard header: **SANYAM / LUXALGO SMC**.
The choice persists in `settings.engine.mode` and can also be changed with
`POST /api/engine/mode {"mode":"luxalgo"}` or `{"mode":"sanyam"}`.

## Video reference

Reference: *Best Smart Money Concepts Settings for LuxAlgo (2026 Update)* —
<https://www.youtube.com/watch?v=m_LOCTmJDfk>.

The engine implements every LuxAlgo SMC concept from the video:

| Video setting | Implementation |
|---|---|
| Historical mode / backtestable structure | All structure, order blocks, FVG and liquidity are computed causally from completed candles |
| Coloured candles | `colored_trend` derived from swing/internal structure |
| Internal structure: BOS + CHoCH | 5m internal structure (`internal_length: 2`) |
| Swing structure: BOS + CHoCH | 15m swing structure (`swing_length: 3`) |
| Confluence filter | 9-check weighted confluence score; needs ≥2 checks and score ≥60 to call (default) |
| Internal + swing order blocks | Built from BOS/CHoCH origin candles; active + recently mitigated blocks tracked |
| ATR order-block filter | Block range must be ≥0.35 × ATR (`ob_filter: "atr"`; cumulative mean range fallback supported in config) |
| High/low mitigation | Bullish OB invalidated below low; bearish OB above high (`ob_mitigation: "high_low"`, `"close"` supported) |
| Swing OB mitigation cap 3 | `swing_order_blocks_max: 3` |
| Equal highs/lows | Confirmed swing cluster, `equal_bar_confirm: 5`, `equal_sensitivity: 0.15` |
| Fair value gaps | 3-candle imbalance with `fvg_auto_threshold` ATR size filter, `fvg_extend_bars: 1` |
| Multi-timeframe highs/lows | Previous Day, Previous Week and Previous Month highs/lows (Upstox daily history extended to previous month) |
| Premium / discount zones | Dealing-range position with equilibrium, premium and discount zones |
| Risk/reward | Minimum 2:1 for internal/scalp setups; 3:1 for swing-structure setups, enforced on **net** P&L after charges |
| Swing points | Computed internally for structure; display is not required for decisions |
| Day-trading setup | Default `mode: "day"`; all modules enabled except display-only swing point labels |

## Decision playbook

Only completed bars are used. The engine emits **BUY_CE** (bullish SMC) or
**BUY_PE** (bearish SMC), never real orders. Candidate setups:

- Internal / swing **CHoCH** reversals
- Internal / swing **BOS** continuation retests
- Internal / swing **order-block** retests
- **Fair value gap** retests
- **Equal highs/lows liquidity sweeps**
- **Daily / weekly / monthly level** rejection, reclaim or breakout

Each candidate is scored on the LuxAlgo confluence checklist:
swing structure (16), internal structure (14), coloured trend (6),
premium/discount (12), order block (18), fair value gap (12),
equal highs/lows (5), MTF highs/lows (9), structural R:R room (8) = 100.

A candidate is confirmed when it has ≥2 passing checks and score ≥60.
Tier mapping (matches Sanyam): A ≥75, B ≥60, C ≥45, D below. Only confirmed A/B calls are
auto-eligible in autonomous paper mode.

## Independence guarantees

- **Sanyam untouched**: no changes to `backend/quant/engine.py`,
  `backend/quant/scalping.py`, Sanyam profiles, settings defaults or existing
  signals. Sanyam history rows default to `engine_mode='sanyam'`.
- **No cross-engine inputs**: `luxalgo.py` never imports the Sanyam pivot/EMA/scalp
  engine, readiness score, strategy board or AI pipeline.
- **Separate signal stream**: `signals.engine_mode` isolates history, latest
  decisions, cooldowns, duplicate checks and `latest_decision` cache per mode.
- **AI disabled in Lux mode**: the Sanyam AI audit layer is skipped; the LuxAlgo
  SMC engine is final and deterministic.
- **Sanyam persona paused in Lux mode**: the dashboard shows the LuxAlgo SMC
  analysis panel instead; persona background calls pause in Lux mode.
- **Independent exits**: paper positions tagged `engine_mode="luxalgo"` keep
  their own structural stop and 2R/3R target; Sanyam's trailing/breakeven/
  profit-ratchet/momentum exits do not modify Lux positions (and vice versa).
- **Shared infrastructure only**: snapshot feed, option pricing, paper broker,
  budget/loss caps and session logs are shared infrastructure, not decision
  logic.
- **API keys, tokens, datasets, chain archive and paper history** are preserved
  when switching modes.

## Dashboard

- **Header**: `ENGINE [SANYAM | LUXALGO SMC]` toggle; Sanyam-only profile/target/
  small-target controls hide in Lux mode and a `LUX SMC · 2R/3R` chip appears.
- **Chart**: in Lux mode Sanyam pivots/EMA/VWAP/OI overlays hide; SMC overlay
  draws premium/discount/EQ, daily/weekly/monthly highs/lows, active order
  blocks, FVGs and equal highs/lows. Toggle with `SMC LEVELS`.
- **Signals layout**: in Lux mode the **candle chart and compact tabbed analytics panel sit
  side by side** on top (Structure / Confluence / Zones & Gaps / MTF tabs), and
  **Today's Lux Call runs horizontally across the bottom** (call card, confluence,
  rationale, paper execution columns) with its own internal scroll instead of long page scroll.
- **Guide button**: top-right **Guide** button in Lux mode opens a sorted user manual modal
  (metric glossary A–Z, structure, order blocks, FVG/equal liquidity, MTF/premium-discount,
  confluence checks & weights, call eligibility, auto-trade rules, UI statuses and replay steps).
- **Analysis panel**: top metrics + premium/discount gauge are always visible; tabbed
  sections show structure, confluence checks with pass/fail detail, active order blocks/FVGs/equal
  highs-lows, and MTF levels.
- **Today's Call**: horizontal panel shows the LuxAlgo SMC confluence score, setup, entry/stop/
  target plan, checklist, rationale, invalidation and paper controls. A small History toggle
  shows Lux-only decision history.

Paper mode, daily lock, token status and App Update remain shared and unchanged.

## Minimum conditions for a LuxAlgo call

The engine returns **WAIT / NO_TRADE** unless every gate below passes.

### 1. Market / timing gates
- Market open (or simulated snapshot), trading day active.
- Inside Lux entry window **09:25–15:20 IST** (default `entry_windows`).
- Daily lock not active (max daily loss / max trades / loss streak / manual lock).
- Completed candles only (`5m` internal, `15m` swing); the forming candle is dropped.

### 2. SMC trigger (at least one)
- Recent internal/swing **CHoCH** (internal within 4 × 5m bars; swing within 2 × 15m bars), or
- Recent internal/swing **BOS** continuation near the broken level (not chasing > 1.15 ATR away), or
- Active **order block** retest (internal or swing OB, ATR-filtered ≥ 0.35 ATR, high/low mitigation), or
- Active **fair value gap** retest (auto threshold ≥ 0.20 ATR), or
- **Equal highs/lows** liquidity sweep + reclaim/rejection, or
- **Daily/weekly/monthly** high/low rejection, reclaim or breakout hold.

### 3. Candidate geometry / confirmation gates
- Last completed 5m candle confirms the side (bullish candle/mid-close for CE; bearish for PE).
- Structural risk between **0.35 ATR and 2.6 ATR** (stop beyond structure/OB/FVG/sweep).
- Structural room to next opposing level ≥ **0.75 × required R:R × risk**.
- Premium/discount veto: bullish rejected only if both major range > 88% and recent ~1-hour leg > 55% (premium); bearish rejected only if major < 12% and recent leg < 45% (discount).
- Required reward:risk: internal setups **≥ 2.0R net**, swing setups **≥ 3.0R net** (after charges and slippage).

### 4. Confluence score gate (weighted 0–100)
Needs at least **2 of 9 checks passing** AND final candidate score **≥ 60** (tier A/B):
A ≥ 75, B ≥ 60. Candidate score = side confluence score + setup bonus (CHoCH/BOS/OB/FVG/sweep/MTF), capped 98, minus chase penalty.

| # | Check | Weight | Pass condition |
|---|---|---|---|
| 1 | Swing structure | 16 | 15m/HFT trend aligned with the side, or recent swing BOS/CHoCH in that side |
| 2 | Internal structure | 14 | 5m trend aligned, or recent internal BOS/CHoCH in that side |
| 3 | Coloured trend | 6 | Structure-coloured candle trend agrees |
| 4 | Premium / discount | 12 | Long in discount/equilibrium or short in premium/equilibrium on the major range **or** the recent ~1-hour leg |
| 5 | Order block | 18 | Active side-aligned internal/swing OB nearby (inside or within ATR proximity window) |
| 6 | Fair value gap | 12 | Active side-aligned FVG nearby (inside or within ATR proximity window) |
| 7 | Equal highs/lows | 5 | Supportive/swept/broken equal levels, or no opposing pool immediately overhead |
| 8 | MTF highs/lows | 9 | Defended/broken daily/weekly/monthly level or clear room from opposing level |
| 9 | R:R room | 8 | Structural room to next opposing level meets the R:R minimum (side check uses 0.5 × ATR reference risk; exact candidate gate uses actual structural stop) |

### 5. Contract / risk gates
- Option chain real/live (synthetic chain blocked); expiry available.
- **ATM or 1-strike ITM only** (after 13:00 on expiry day: ITM only).
- Abs delta **0.45–0.70**, premium **≥ ₹55**, spread **≤ 1.5%**.
- Structural premium stop **≤ 60 premium points**; budget and per-trade max-loss sizing must fit **1 lot (65 qty)**.
- Charge gate must not fail; expiry/theta gate must pass.
- Net target solved until **net R:R ≥ 2.0R** (internal/FVG/OB/sweep/MTF) or **≥ 3.0R** (swing CHoCH/BOS/OB).

## Minimum conditions for an automatic LuxAlgo paper trade

In addition to the call gates above, an autonomous paper entry requires all of:

1. **Paper mode = Autonomous** (`settings.paper.mode === "autonomous"`).
2. A **confirmed LuxAlgo BUY call** (LuxAlgo never issues an auto-tradable advisory; WAIT is never traded).
3. **Tier A or B** and quality score **> Lux `auto_min_quality`** (default **55**, configurable in Settings → LuxAlgo SMC; current Lux calls are ≥ 60 so they pass unless you raise that floor).
4. Engine mode still `luxalgo` when the entry executes, and Lux config/shared risk limits unchanged during the scan.
5. Daily lock not active; market open; not at `max_open_positions` (default **2**); same contract not already open.
6. Paper service quote gates: two-sided live bid/ask, spread ≤ 1.5%, ask inside the signal entry zone (does not chase > 1% above zone).
7. Fast-scan mode (default instant / 5s): the **same call must repeat on two consecutive scans** before it is persisted and auto-entered; candle-close mode enters on the completed-candle scan.
8. No AI approval is involved in LuxAlgo mode.

Lux paper positions are tagged `luxalgo` and managed only by their own structural stop and 2R/3R target (plus session square-off); Sanyam trailing/breakeven/profit-ratchet/momentum exits do not touch them.

## Targets & stops (vs Sanyam 50/25)

- **Sanyam normal mode** uses the selected premium-points plan, e.g. **+50 / −25 premium points** (or Small-target rupee mode). Those controls are hidden in Lux mode.
- **LuxAlgo mode** does not use a fixed 50/25 point target. It computes a **structural stop** from the SMC invalidation (spot stop distance × option delta, capped at 60 premium points) and solves the target until **net R:R after charges is ≥ 2.0R for internal setups or ≥ 3.0R for swing setups**.
- The resulting option **Entry / Stop / Target** premiums are shown on each Lux call. Fixed 50/25 points are Sanyam-only and do not influence Lux decisions.

## LuxAlgo SMC settings (all parameters adjustable)

In Lux mode, **Settings → LuxAlgo SMC** exposes every engine parameter and minimum level. Sanyam’s strategy controls are hidden and untouched. Saved under `settings.engine.luxalgo`; click **Save settings** to apply and trigger a fresh scan. **Reset Lux defaults** restores defaults without touching Sanyam, secrets, tokens or history.

- **Call / auto minimums:** `min_confidence` (60), `min_confluence_checks` (2), `confluence_filter`, `tier_a_min` (75), `tier_b_min` (60), `tier_c_min` (45), `auto_min_quality` (55, Lux-specific auto-entry floor), `min_rr` (2.0), `swing_min_rr` (3.0).
- **Confluence weights:** editable weights for all 9 checks (defaults 16/14/6/12/18/12/5/9/8 = 100; score is normalised by current total).
- **Structure / timing:** `timeframe`, `htf`, `internal_length`, `swing_length`, `atr_period`, `event_recent_bars`; internal/swing structure, BOS & CHoCH toggles; multiple editable `entry_windows` (IST).
- **Order blocks:** internal/swing OB toggles, `swing_order_blocks_max`, `ob_filter` (ATR / cumulative mean range), `ob_atr_min`, `ob_mitigation` (high/low or close), `ob_max_age_bars`.
- **FVG / equal liquidity:** `fvg`, `fvg_auto_threshold`, `fvg_atr_min`, `fvg_extend_bars`; `equal_highs_lows`, `equal_bar_confirm`, `equal_sensitivity`.
- **MTF / zones:** `mtf_highs_lows`, `mtf_include` (daily/weekly/monthly), `premium_discount`.
- **Geometry / contract:** `mode` (day/swing), `min_stop_atr`, `max_stop_atr`, `max_stop_points`, `max_spread_pct`, `min_premium`, `delta_min`, `delta_max`, `target_expiry_itm_after`.
- **Shared paper risk:** capital, budget, max loss/trade, daily max loss, max open positions, max lots (Lux `scalp_max_lots`), max trades/day, max consecutive losses. These live in shared risk settings and also affect Sanyam paper sizing, while decision engines stay independent.
- Disabled modules count as neutral confluence checks. Existing stored configs are merged with new defaults; the one-time migration (`lux_defaults_version = 1`) updates old default thresholds 70/3 to 60/2 without overwriting custom values.

## Replay / practice with LuxAlgo SMC

Replay Studio supports LuxAlgo mode. The active dashboard engine is used by
`POST /api/practice/run` and `GET /api/replay` (also accepts an explicit
`engine_mode=sanyam|luxalgo`):

1. In **Settings → Data & Feed**, generate/reconnect the read-only Upstox token
   (the token expires at **03:30 IST the next calendar day**).
2. Keep the header engine toggle on **LUXALGO SMC**.
3. Open **Replay**. Pick a date and click **Fetch & run** — if that date is not
   imported, it fetches the Upstox 1-minute dataset using the saved token
   (Yahoo fallback for recent dates), then runs the causal LuxAlgo SMC replay.
4. Replay decisions carry `engine_mode: "luxalgo"`, use the same Lux confluence
   gates/contract sizing/PaperBroker as live Lux mode, and never run the
   Sanyam engine or AI audit.

Setup/profile dropdowns on Replay are hidden in Lux mode; capital, max loss and
daily loss limits still apply. Existing Sanyam replay behavior remains the
default whenever the active engine is Sanyam.

