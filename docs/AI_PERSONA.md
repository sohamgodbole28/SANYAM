# AI Persona — Aarav (independent senior-scalper voice)

## What it is

Aarav is a dashboard-only advisory persona. It is **not** the deterministic
engine, **not** an alert source, and **not** connected to autonomous paper
trading. It reads a compact verified JSON market status and writes a short,
experienced human-style read on its own card.

- Dashboard card: `Aarav` + custom SVG character, role **Head Scalper · 18Y
  Nifty Options Desk**, live/watching/offline status, call, conviction, setup,
  entry/stop/target, advice, risks, invalidation, S/R and token/call usage.
- Settings: **Settings → Persona** wires provider, model, base URL, API key,
  interval (default 120s), max calls/day (default 120), max tokens (default
  420), temperature and market-hours-only mode, with Test/Load models.
- `POST /api/persona/run` gives a manual one-call refresh; `GET /api/persona`
  returns cached state. The UI polls `/api/state` and never causes an API call.
- `POST /api/persona/test` and `/api/settings/test-ai` with `role="persona"`
  test the connection.

## System prompt (stored in `backend/ai/persona.py`)

The full prompt defines:

1. **Identity** — veteran Indian index-options scalper, 18+ years on Nifty 50,
   calm/numerate/honest mentor, not a cheerleader.
2. **Mission** — independent intraday read: context, option positioning, best
   opportunity or WAIT, invalidation; explicit advisory-only boundary.
3. **Verified-data rules** — use only payload numbers; never invent quotes,
   strikes, OI, levels, headlines, VIX or time; stale feed/closed market means
   WAIT; no repetition of instructions; JSON only.
4. **Senior-scalper framework** — regime first (session phase/time left, spot
   vs VWAP, EMA 9/21, ADX, RSI, ATR, VIX, gap), then option positioning (ATM,
   PCR, max pain, OI walls, expiry theta after 13:30), morning vs afternoon
   behaviour, asymmetry/trigger/invalidation, professional WAIT.
5. **Risk discipline** — 1 lot default, max 1 open, hard stop, no averaging
   down, no revenge/late trades, no stale-feed trades.
6. **Honest conviction bands** — 80+ multiple independent facts agree, 60–79
   reasonable with caveats, below 60 speculative/WATCH, below 50 WAIT.
7. **Strict compact output schema** — `call` (`BUY_CE|BUY_PE|WAIT`),
   `option_type`, `strike`, `bias`, `conviction`, `setup`, `entry`, `stop`,
   `target`, `advice` (max 2 sentences with payload levels), `risks` (max 2),
   `invalidation`, `watch_levels`.
8. **Token discipline** — no preamble/markdown/tables; concise advice/risks;
   WAIT sets trade fields null.

## Token-efficiency design

- **Compact payload builder** (`build_persona_payload`): only selected spot,
  futures, VIX, 5m/15m indicator block, session/feed, levels, PCR/max-pain/walls,
  five nearest strikes, strategy board and latest engine call. No candle arrays,
  no full option chain, no raw news dumps.
- **Fixed system prompt** (~1.1k chars / few hundred tokens) + **max_tokens 420**
  completion cap, temperature 0.25.
- **Background loop**: checks every 20s, calls only when market is open and at
  least `interval_seconds` (default 120s) since the last call.
- **Hard daily cap**: `max_calls_per_day` default 120; state shows calls and
  tokens used; provider usage is read when returned, otherwise estimated.
- **Cache/persist**: latest state in `data/persona_state.json`; polling the
  dashboard reads the cached state only. No call is made when the market is
  closed unless the user manually clicks Refresh.
- **Error safe**: provider errors show on the card and never affect signals.

## Independence guarantee

`backend/ai/persona.py` has no import/path into `signals.py`, `autonomous.py`,
`paper_service.py`, order endpoints or alerts. Its output exists only in
`state["persona"]` → `PersonaCard`. It cannot change deterministic confidence,
place paper trades, or trigger CallAlert/sound.

## Decision-bias tuning (15 Dec)

After live test feedback, the persona prompt was tuned to act like an
experienced discretionary desk rather than defaulting to WAIT:
- default to an actionable **BUY_CE / BUY_PE** on live fresh data; WAIT only for
  stale/closed feed, RED event risk, or no definable level/invalidation;
- in range/chop, give the range plan with a trigger and defined risk instead of
  a generic "no clean edge";
- conviction bands: 60–75 normal tradeable discretionary scalp, 75–90 high
  conviction, 50–59 speculative actionable; avoid low-conviction WAIT noise;
- `entry/stop/target` are **option premium levels** from `near_strikes`, not
  spot levels; spot triggers/invalidation go in advice and watch levels;
- temperature set to `0.35` for the live lab persona.
The verified-data rules and advisory-only isolation are unchanged.

## Persona calls → direct paper trade + live validity (15 Dec)

- Every persona call (latest card, each history row, and the trace modal) now
  carries a **live validity check** against the current option premium and spot:
  `tradeable` (Valid now), `ran_away` (price ran away — premium > +12% or >40%
  of the move to target), `stale` (>30 min old), `invalid` (call stop hit, or
  spot broke the call support/resistance), `target_hit`, `expired`, `market
  closed`, `feed stale`, `unavailable` / `wait`.
- Validity is attached server-side in `/api/state`, `/api/persona`, and
  `/api/persona/history`; it never mutates the saved call and never places an
  order.
- Direct **Paper Trade** button: buys 1 lot (65 qty) of the persona's strike /
  CE-PE at live ask in the paper book, with suggested SL/TP (call levels when
  still valid around live premium, otherwise the active target plan points).
  Ran-away/stale calls show **Trade anyway** with a warning; invalid/expired/
  closed calls have the direct button disabled.
- Orders opened this way are still `tag=MANUAL` paper positions but logged with
  `origin=persona`, `reason=PERSONA_PAPER`, `persona_call_id` metadata, a
  `persona_paper_order` session event, and the normal auto SL/TP/reversal
  monitor. All paper-only; no real broker orders.
- Verified live: latest call validity + history badges + trace modal Paper Trade
  button present in browser; 130 backend tests pass.

## Quality tune + trend guard (15 Dec)

After live feedback that Aarav was issuing almost only BUY calls while the 5m
chart was red/down:
- Prompt now uses **QUALITY OVER FREQUENCY — TREND-FIRST DISCRETION**: WAIT is
  normal; BUY_CE/BUY_PE must align with 5m/15m EMA, spot vs VWAP and recent
  candle direction; no CE call in a bearish red tape, no PE in a bullish green
  tape; do not flip sides every read; conviction 60+ for tradeable calls.
- Payload now includes `previous_call` for consistency across reads.
- Deterministic post-check `_apply_trend_guard` downgrades a counter-trend
  persona call to WAIT with the exact conflict reason (5m EMA, red/green
  candles, VWAP) before saving. WAIT clears strike/entry/stop/target.
- Live persona temperature set to 0.20. Verified live: persona now returns WAIT
  on pinned expiry chop instead of forcing a fresh BUY.

## Directionality audit + balanced prompt (15 Dec)

- Checked today's 33 engine BUY signals: 32 CE, 1 PE (10:30 morning selloff).
  From 11:26 onward spot recovered from the 25,815 low and held above VWAP
  (~25,903) with 5m/15m EMAs stacked bullish; the 13:29 tape was 25,971 with
  both EMAs bullish, so CE pullback calls were trend-aligned. Engine gate code
  is symmetric for pullback/H2/PM/VWAP/ignition; Dip Reversal and Afternoon
  Drive are deliberately long-only research setups. The only inherent ordering
  quirk is bullish candidates precede bearish on exact score ties.
- Persona prompt updated after over-WAIT feedback: in a clearly aligned trend it
  should issue a tradeable directional call even near an OI wall/expiry pin;
  WAIT remains for mixed/conflicting tape, never for counter-trend guesses.
  Added explicit "no long bias" instruction: evaluate CE and PE equally, and
  when EMA/VWAP/candles flip bearish actively prefer BUY_PE on breakdown
  instead of anchoring to a prior CE. Added compact `trend_check` block to the
  payload (EMA 5m/15m, VWAP side, last 3 candle up/down, aligned side).
  Verified live persona now issues aligned BUY_CE 63/100 (25950 CE) on a
  bullish ~25,972 tape above VWAP — not a WAIT.
