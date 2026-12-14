// Tested scalp profiles. Evidence numbers come from the 23-session
// Upstox/yahoo walk-forward (one position, full charges, reconstructed options
// where the chain archive has no coverage). They are screens, not a promise.

export type PresetEvidence = {
  sessions: number;
  trades: number;
  win: number;
  net: number;
  pf: number | null;
  dd: number;
};

export type Preset = {
  id: string;
  name: string;
  tagline: string;
  patch: Record<string, any>;
  evidence: PresetEvidence;
  caveat: string;
};

const BASE: Record<string, any> = {
  strategy_mode: "scalp",
  scalp_timeframe: "5m",
  scalp_windows: [["09:25", "15:00"]],
  scalp_target_points: 20,
  scalp_sl_points: 12,
  scalp_max_lots: 1,
  scalp_min_adx: 20,
  scalp_min_atr: 12,
  scalp_rsi_bull: 60,
  scalp_rsi_bear: 40,
  scalp_ema_sep_min: 1.5,
  scalp_tight_range: 40,
  scalp_max_breakout_candle: 40,
  scalp_min_delta: 0.5,
  scalp_max_delta: 0.65,
  scalp_orb_enabled: false,
  scalp_vwap_enabled: false,
  scalp_midday_box_enabled: false,
  scalp_allow_long: true,
  scalp_allow_short: true,
  scalp_breakout_enabled: true,
  scalp_pullback_enabled: true,
  scalp_htf_filter: true,
  min_confidence: 62,
  max_open_positions: 1,
  max_trades_per_day: 10,
  profit_lock_trigger_pct: 0,
  profit_lock_giveback_pct: 0,
  breakeven_trigger_pct: 0,
  breakeven_lock_pct: 0,
  trail_pct: 0,
  max_hold_minutes: 0,
  momentum_exit: false,
  decision_mode: "5m",
  decision_trigger: "instant",
  decision_scan_seconds: 5,
  min_premium: 55,
  max_spread_pct: 1.5,
};

export const PRESETS: Preset[] = [
  {
    id: "lab_best",
    name: "Lab Best",
    tagline: "5m · all day · HTF · +20 / −12",
    patch: { ...BASE, scalp_sl_points: 12 },
    evidence: { sessions: 23, trades: 11, win: 54.5, net: 4298, pf: 2.07, dd: 1621 },
    caveat: "Short-side led; profit concentrated in Sep 2026. Reconstructed options. Not proven live.",
  },
  {
    id: "lab_wide",
    name: "Lab Wide Stop",
    tagline: "5m · all day · HTF · +20 / −15",
    patch: { ...BASE, scalp_sl_points: 15 },
    evidence: { sessions: 23, trades: 10, win: 60.0, net: 4167, pf: 2.10, dd: 1803 },
    caveat: "Fewer trades, slightly better PF, wider stop. Same Sep concentration caveat.",
  },
  {
    id: "pullback_only",
    name: "Pullback Only",
    tagline: "5m · all day · +20 / −15 · no HTF",
    patch: { ...BASE, scalp_sl_points: 15, scalp_htf_filter: false, scalp_breakout_enabled: false },
    evidence: { sessions: 23, trades: 14, win: 57.1, net: 4520, pf: 1.73, dd: 3105 },
    caveat: "More trades and a larger drawdown; no higher-timeframe filter.",
  },
  {
    id: "doc_17_9",
    name: "Document 17/9",
    tagline: "5m · two windows · +17 / −9 · baseline",
    patch: {
      ...BASE,
      scalp_windows: [["09:25", "11:15"], ["13:30", "15:00"]],
      scalp_target_points: 17,
      scalp_sl_points: 9,
      scalp_htf_filter: false,
    },
    evidence: { sessions: 23, trades: 8, win: 25.0, net: -1623, pf: 0.61, dd: 2867 },
    caveat: "The scalping document's baseline. Negative in the 23-session test; kept for comparison.",
  },
  {
    id: "short_pullback",
    name: "Short Pullback · research",
    tagline: "5m · all day · HTF · short only · +20 / −15",
    patch: { ...BASE, scalp_sl_points: 15, scalp_allow_long: false },
    evidence: { sessions: 23, trades: 7, win: 71.4, net: 4429, pf: 2.93, dd: 2290 },
    caveat: "Directional research profile. Will underperform in a bullish regime; do not treat as general edge.",
  },
];

export function activePreset(risk: any): Preset | null {
  if (!risk) return null;
  for (const p of PRESETS) {
    const ok = Object.entries(p.patch).every(([k, v]) => {
      const cur = risk[k];
      if (typeof v === "object") return JSON.stringify(cur) === JSON.stringify(v);
      return cur === v || Number(cur) === Number(v);
    });
    if (ok) return p;
  }
  return null;
}
