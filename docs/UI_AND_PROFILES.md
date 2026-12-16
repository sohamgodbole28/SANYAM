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
| **Second-Half Setup Finder** | 5m, 12:30–14:30, PM drive / VWAP reclaim, +60 / −40, 90m hold | 189-session actual test: 74 trades · 45.9% win · +₹24,468 · PF 1.36 · DD ₹11,629 (both halves positive) |
| **Document 17/9** | 5m, two windows, +17 / −9, no HTF, breakout + pullback | 49 trades · 30.6% win · −₹2,364 · PF 0.86 · DD ₹6,829 |

The earlier 23-session numbers were overfit: the 55 sessions imported later
changed the ranking and are reported in `docs/SCALPING_STRESS_TEST.md`. Evidence
is a screen, not a promise: options are reconstructed for sessions without an
archived chain, the lead profile is flat on those 54 unseen sessions, and
October 2026 carries the positive result. The header shows **Custom** when
settings diverge from all profiles.

## Settings

Four tabs:
- **Strategy & Risk** — tested profile cards; scalp engine (timeframe, window,
  target/stop points, ADX/ATR, RSI, delta band, lots, HTF/long/short/pullback/
  breakout switches, research setups including SANYAM dip reversal and
  afternoon drive with editable threshold/stop/target/max-hold fields); risk &
  sizing; fast scan.
- **Data & Feed** — Upstox token connect/test, feed status, chain archive.
- **Persona** — AI persona provider/model/API key, interval, daily call cap, max tokens, test and load models (see `docs/AI_PERSONA.md`).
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


## 15 Dec — multi-confidence calls, advisory manual entries, persona, second-half finder

- **Call tiers**: confirmed calls keep the existing two-probe persistence,
  full-screen alert/sound and autonomous paper entry. Lower-confidence
  candidates are returned as **advisory BUY calls** with `confirmed: false`,
  `call_tier: "advisory"`, real score, `confidence_level`
  (`HIGH/MEDIUM/LOW/SPECULATIVE`) and the failed-filter list. Advisory calls
  never alert and were initially never auto-traded (superseded for qualified
  quality advisories by the later auto-entry rule), but the call card still
  enables **Paper Trade (Manual)** even while Autonomous paper is ON. The backend
  endpoint still accepts the manual paper entry, gated by the same risk,
  freshness, spread and max-position checks.
- **Second-half setup finder** (`scalp_pm_enabled`, Settings toggle): evaluates
  afternoon **PM Momentum Drive** and **PM VWAP Reclaim/Breakdown** on completed
  5m bars between 12:30–14:30 with its own score, stop/target and 90-minute hold.
- **AI Persona card** on the Signals dashboard: custom SVG character, name,
  status, independent call/advice, risks/invalidation, token/call usage. New
  **Settings → Persona** tab wires provider/model/API key, interval, call cap
  and token cap with Test/Load models. See `docs/AI_PERSONA.md`.
- **Settings → Strategy & Risk** research panel now includes second-half
  threshold/stop/target, advisory floor and the advisory-calls toggle.

## 15 Dec — target/stop plans, exit protection, auto profile schedule

- **TARGET dropdown next to PROFILE** lets you pick a point plan applied to every
  strategy: Quick +10/−8, Tight +15/−10, Balanced +20/−12, Lab +20/−15,
  Wide +30/−18, Runner +40/−15, Research +60/−40. Applying a profile resets the
  plan to that profile's default; changing the plan keeps the selected profile
  and logs the exact values on every decision. Existing open positions keep their
  original SL/TP.
- **Exit protection** in Settings → Strategy & Risk: optional **Reversal exit
  after profit** (`momentum_exit`, checks completed 1m/3m micro-momentum after
  min open profit — not tick-by-tick), **Trail from peak %**, **Breakeven
  trigger/lock %**. Defaults are off/0 to avoid churn; hard SL/TP/time exits
  remain active regardless.
- **Auto-switch profile by time** (optional, default OFF): server-side scheduler
  switches Lab Best (09:00–12:29 IST) → Second-Half Setup Finder
  (12:30–15:30 IST), including target-plan values and profile ids, even with the
  browser closed. Logs `auto_profile_switch` events.

## 15 Dec — rule-call history validity, higher trade cap, persistent candle chart

- **Today's Call → History** now enriches every rule-based BUY signal with a
  live validity check against the current option chain/spot:
  `Valid now`, `Price ran away` (above entry-zone high / +12% / 40% to target),
  `Stop hit — invalid`, `Spot stop hit — invalid`, `Target reached`,
  `Entry window passed`, `Stale call`, `Old session`, `Expired contract`,
  `Market closed`, `Feed stale`, `No live quote`. Each row shows live premium,
  % vs entry, the brief reason, and a direct Paper Trade button when still
  allowed (stale/window-passed shows `Trade anyway`; ran-away/invalid disabled).
  Uses the existing deterministic paper entry gate (1 lot, original SL/TP,
  max-open/duplicate checks).
- **Max trades / day raised from 4–6–10 to 15** across defaults, presets and
  the auto time-switch patches; active live setting set to 15. Daily loss cap
  (₹4,000) and 3-loss streak guard continue to cap downside.
- **Candle chart stability/perf** (`ChartPanel.tsx`): the lightweight-charts
  instance, candlestick series, EMA/VWAP line series and marker plugin are now
  created once and updated in place (`setData` / `setMarkers`), instead of
  removing/recreating the chart on every live tick/6s state refresh. Price-line
  overlays are cleanly replaced, EMA arrays computed once per period, and
  ResizeObserver updates are coalesced through `requestAnimationFrame`.

## 15 Dec — chart/layout de-congestion, global call popup, live scalping settings

- **Signals layout fixed**: chart gets a dedicated `h-[56vh] min-h-[420px]`
  area on narrow screens and `flex-1 min-h-[340px]` on desktop; PersonaCard
  no longer crushes the chart (capped to 38% and internally scrollable on
  desktop). Header labels/buttons compact on mobile; ChartPanel controls and
  OHLC overlay tightened. Verified chart box ~336px (was 180px) with no
  horizontal overflow or console errors.
- **Global call popup** (`CallOfferPopup.tsx`, mounted in root page on every
  view): bottom-right actionable card for both **ENGINE** and **AARAV** BUY
  calls with contract, entry/stop/target, confidence/conviction, setup/advice,
  validity chip/live premium, **Paper Buy** button (1 lot/65 qty, engine uses
  `takePaper`, persona uses manual persona order) and dismiss. Queue keeps up
  to 4; engine confirmed calls under Autonomous show `Auto-managed`. Persona
  calls are detected from new history ids on state polls/manual refresh; engine
  calls from new BUY signal ids. Replaces full-screen BUY alert (SELL/position
  alerts remain full-screen).
- **Live engine eased settings** (stored risk): `max_open_positions 2`,
  `max_trades_per_day 15`, `max_consecutive_losses 5`,
  `min_confidence 50`, `advisory_min_confidence 25`, decision cadence 2m,
  enabled pullback + H2 + dip + drive + PM + ignition + VWAP reclaim, filters
  `min_adx 14`, `ema_sep_min 1.0`, `RSI 55/45`, `min_atr 10`, `htf_filter off`.
  Defaults updated: store/engine loss-streak 5; presets/auto-switch max_open 2,
  loss-streak 5, 15 trades/day. Daily loss cap stays ₹4,000.

## 15 Dec — ITM policy + moneyness labels

- Engine contract selection: when setup score/confidence is **≥60**, only a
  1-strike ITM option is accepted (ATM is rejected with
  `confidence X ≥ 60 requires 1-strike ITM`). ITM delta cap is relaxed to
  `scalp_itm_max_delta = 0.85` (while ATM stays 0.50–0.65); expiry-afternoon
  already required 1-strike ITM, and the old 0.65 cap was blocking it when
  1-ITM delta was ~0.76. Rationale includes a `CONTRACT: ITM/ATM ...` line.
- Persona: prompt includes MONEYNESS POLICY; normalised call carries
  `moneyness`; `_apply_itm_policy` switches a conviction ≥60 ATM/OTM pick to
  the 1-strike ITM strike (re-deriving premium/SL/TP from the near-strike quote),
  or WAIT if no ITM quote exists. Below 60 ATM/ITM remain allowed.
- Moneyness is explicitly shown on: engine call card + history rows, persona
  latest/history/trace, global bottom-right call popup, full-screen CallAlert,
  toasts and browser notifications (`ITM` / `ATM`).

## 15 Dec 14:10 — engine silence audit + deeper ITM fallback

- Engine was running normally (~113 raw scans in 20 min, live feed <2s); all
  decisions were NO_TRADE because every enabled strategy was IDLE with **zero
  patterned candidates** on the completed 5m bars. Readiness confidence 41–54
  is not a trade signal. WAIT was correct on expiry-afternoon chop at max pain
  25950 under the 26000 CE wall (3m/5m ADX 18–19, 5m neutral/choppy).
- Found an ITM contract gap on PE: 1-strike ITM 26000 PE premium ~₹45 failed
  the ₹55 min-premium/charge gate, while deeper ITM was rejected with "not ATM
  or 1-strike ITM". When ITM is required (confidence ≥60 or expiry afternoon),
  contract selection now allows deeper ITM strikes (offset ≥1) that pass delta
  (ITM cap 0.85), premium, charge, spread and expiry gates; nearest qualifying
  ITM is preferred. Verified on live chain: CE score 62 → 25900 CE ITM ₹70.45;
  PE score 62 → 26050 PE ITM ₹88.70.
- Replaced the stale hardcoded WAIT text ("ADX > 20, RSI 60/40") with a dynamic
  reason listing the actually enabled strategies and current filters.

## 15 Dec 15:13 — entry window extended to 15:20 IST

- `scalp_windows` and `scalp_pullback_windows` afternoon end moved from 15:00
  to **15:20 IST** in defaults, presets, auto-profile schedule, Settings UI
  labels and live settings. The existing last-10-minutes-to-close guard still
  blocks fresh entries from 15:20 onward; square-off remains before close.
- Live effect: at 15:13 #848's "Outside scalp windows" block cleared and the
  engine issued **BUY_PE 87/100 · 26000 PE · ITM** (confirmed, paper position
  auto-opened), followed by VWAP Reclaim advisory BUY_CE 45.

## 15 Dec — advisory setup-quality separation

- Blocked candidates still have confidence capped at 45, but now preserve the
  pre-cap `quality_score` / `raw_score`, `quality_tier` (A–D),
  `quality_passed/total` checks and `high_quality_advisory` flag
  (`quality_score >= 80` or Tier A with ≥7/8 checks, configurable via
  `advisory_high_quality_min`).
- High-quality blocked candidates now rank above weak blocked candidates
  (`out_of` sorting by raw/quality score), so they are not buried behind weaker
  advisory setups.
- UI: call card banner/chip, decision history, popup, toast and warnings show
  **HQ ADVISORY · Q89 · A · 8/8** vs ordinary advisory quality. Verified on
  today's 13:15 replay snapshot: 45 confidence but quality 89 A 8/8 → HQ;
  11:25 quality 69 B 6/8; 14:40 quality 60 C 5/8.


## 15 Dec — quality-gated auto-entry for advisory setups

- Advisory calls remain confidence-capped at 45 and keep `call_tier: "advisory"`,
  but now carry `auto_eligible`, `advisory_auto_eligible` and
  `auto_eligibility_reason`.
- New policy: an advisory setup becomes auto-tradable only when **both**
  `quality_score > advisory_auto_min_quality` (default **55**, strict) **and**
  `quality_tier` is **C or better (A/B/C)**. Confirmed calls stay auto-tradable
  as before. Early Momentum Ignition stays manual-only even above the floor.
- Autonomous fast-scan path now applies the same two-probe gate to qualified
  advisories; non-qualified advisories still persist immediately as manual-only.
  Cooldown/dedup distinguishes auto-eligible vs manual-only cards so a newly
  qualifying setup is not swallowed by an older advisory card. Config threshold
  `advisory_auto_min_quality` is editable in Settings and included in profile
  change detection and practice overrides.
- UI labels qualified advisories **AUTO-ELIGIBLE / AUTO-ADVISORY** on call card,
  chips, history, popup, toast, trace, and updates autonomous banners. In
  Autonomous mode the manual button becomes **Auto-managed**.
- Practice replay now mirrors autonomous execution: decisions include the
  quality/auto fields and non-qualified advisories are skipped with
  `advisory_not_auto_eligible`. Replaying 15 Dec 2026 live-settings dataset now
  takes **8 of 9** prior trades (all except 14:45 Q54/C) and nets **+₹8,200.39**
  instead of +₹8,788.26 (the excluded trade was +₹587.87 in the old run).
  On the 9 decisions: auto-eligible = 09:55 confirmed Q87, 10:30 Q70/B,
  11:25 Q69/B, 12:20 Q66/B, 12:50 confirmed Q83, 13:15 Q89/A/HQ, 14:40 Q60/C,
  15:05 Q67/B; manual-only = 14:45 Q54/C.

## 16 Dec — Small-target mode (charge-aware net rupee scalping)

- Added **Small-target mode** as a first-class target plan and dashboard button
  (`SMALL-TARGET` in the global header; also selectable in the TARGET dropdown
  and editable in Settings). It is stored in `risk.small_target_enabled` with
  defaults `small_target_net_profit=350`, `small_target_max_loss=100`,
  `small_target_max_spread_ratio=0.6`, `small_target_min_stop_points=0.10`,
  `small_target_cooldown_minutes=3`.
- `size_small_target_position()` solves target and stop using full round-trip
  charges **and the paper broker's two-tick round-trip slippage**:
  target exit level gives at least the requested net rupee profit; stop level
  caps net loss at the requested net loss. If charges alone exceed the loss
  budget, or spread > 60% of stop room, the strike is rejected instead of
  widening risk. Signals/contracts carry `small_target` metadata with net
  target/max loss, charges, fill estimates, spread points and stop room.
- Engine hypothesis/rationale/contract notes show net target and net loss;
  call card shows a `SMALL-TARGET · NET +₹… / −₹…` chip. Exit monitor minimum
  cadence drops to 1s while active (if `exit_monitor_seconds` is set lower),
  and practice replay uses a 3-minute re-entry cooldown.
- Validation (real recent Upstox datasets, current live settings, 50 sessions
  from 2026-10-01 to 2026-12-15, 1 lot, full charges/slippage):
  - 106 trades, 20W/86L (**18.9% win rate**), net **−₹3,368.40**,
    PF 0.67, charges ₹6,163.40, avg winner ₹342.48, avg loser −₹118.81.
  - **48/106 (45.3%) losing trades lost more than ₹100 net** due to
    gap-through/next-minute stop fills; worst −₹371.67. This confirms the
    tight net-stop assumption is fragile in practice.
  - Today 15 Dec 2026 replay: 8 trades, 2W/6L, net **+₹1,583.94** (one
    gap-fill outlier winner +₹2,384.37; 6 small stop-outs). The mode is
    implemented and honest, but the 350/100 net configuration is not yet a
    validated profitable edge on the 50-session sample.

## 16 Dec — C/D tiers removed from auto-entry (A/B only)

- Tightened the auto-entry quality gate: **only tier A or B** setups with
  `quality_score > advisory_auto_min_quality` (default 55) may auto-trade.
  **C and D tiers are now manual-only for both confirmed and advisory calls.**
  Early ignition remains manual-only. Confirmed C/D signals show a
  `CONFIRMED BUT MANUAL-ONLY` banner/chip and are not auto-entered.
- Today 15 Dec replay with live `small_target_enabled=true`, net target 650 /
  net loss 350 and the new A/B-only gate:
  - **7 trades, 4W/3L, 57.1% win, net +₹4,475.82, PF 3.51, charges ₹402.43.**
  - Skipped 3 D-tier confirmed Dip Reversal entries and 2 C-tier advisories;
    skipped 2 A/B signals for price-ran-away. All 7 taken trades qualified.
  - The removed D-tier Dip Reversal sequence was net −₹578.70; removed C tier
    was −₹350.72.
- Broader check (30 recent Upstox sessions, 650/350, A/B only): 134 trades,
  35W/99L (26.1% win), net **−₹2,183.96**, PF 0.92, expectancy −₹16.30,
  34/134 losses worse than −₹350, worst −₹771.07. 85 practice entries were
  broker-rejected (mostly insufficient cash for two simultaneous high-premium
  lots at ₹20k starting cash). Today's +₹4,475.82 is an outlier, not a
  validated daily edge. Recommendation: paper-only, A/B-only, 650/350 at most,
  tighter spread/stop ratio (~0.25), 15-min/post-SL re-entry lockout,
  `max_open_positions=1` (or capital ≥ ₹30k), and 2s exit monitor while
  collecting more forward paper evidence.

## 16 Dec — new built-in default risk configuration

- Built-in defaults now use the loose all-strategy Quick configuration:
  - `trade_plan_id=quick` (+10 / −8 points across all strategies),
    `small_target_enabled=false`, `profile_id=""` (shows **Custom** because it
    no longer matches a tested preset).
  - All strategies enabled: Pullback, Breakout, ORB 15, ORB 30, H2/L2,
    SANYAM Dip Reversal, Afternoon Drive, Second-Half Setup Finder, Early
    Ignition (advisory), VWAP Reclaim, Midday Box.
  - Filters: `min_confidence=50`, `advisory_min_confidence=25`,
    `scalp_min_adx=14`, `scalp_min_atr=10`, RSI 55/45, EMA sep 1,
    `scalp_htf_filter=false`, all-day enforced window 09:25–15:20 (the stored
    pullback preference times 10:00–11:30 and 13:45–15:20 are legacy metadata
    and are not enforced by the engine).
  - Risk guards: `max_open_positions=2`, `max_trades_per_day=50`,
    `max_consecutive_losses=5`, `daily_max_loss=4000`,
    `auto_profile_switch=false`, decision cadence 5m/instant 5s.
- Both `backend/store.py` DEFAULT_SETTINGS and `backend/quant/scalping.py`
  SCALP_DEFAULTS were updated; current live saved settings were patched to the
  same values. Tests updated for the new defaults (147 pass).

## 16 Dec — three global wide-target Pullback presets

- Added three global profiles in `PRESETS` (available in the header Profile
  picker, Settings, Paper, Data and Replay Studio), all using Pullback-only +
  loose filters + Small-target OFF:
  - `pb_70_40_max_days` — **Pullback 70/40 · Max Days**: 30-session evidence
    18/30 profitable days, net +₹58,215, PF 1.72, DD ₹9,630; Dec negative.
  - `pb_75_35_max_net` — **Pullback 75/35 · Max Net**: 17/30 profitable days,
    net +₹70,944, avg +₹2,365/day, PF 1.93, DD ₹13,680, 13-loss streak.
  - `pb_50_25_balanced` — **Pullback 50/25 · Balanced**: positive both months
    (Nov +₹34,930 / Dec +₹7,193), 16/30 profitable days, net +₹42,123, PF 1.46,
    DD ₹14,156.
- Replay Studio preset selection now respects a preset's `small_target_enabled`
  field (these three force Small-target OFF even if the live switch is on);
  the Custom/live option still inherits the live switch.
- Yesterday 15 Dec 2026 replay:
  - 70/40 and 75/35 each: 2W/2L, net **+₹1,583.26**, 4 trades.
  - 50/25: 3W/1L, net **+₹4,471.65**, PF 3.11.
    All taken trades were A/B auto-eligible; C-tier advisories were skipped.
