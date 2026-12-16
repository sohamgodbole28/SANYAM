// Tested scalp profiles. Evidence numbers come from the 78-session real Upstox
// walk-forward (one position, full charges, reconstructed options). The 55
// sessions added after the first 23-session screen are reported as holdout in
// each caveat. Profiles are screens, not a promise.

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
  scalp_windows: [["09:25", "15:20"]],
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
  scalp_itm_min_confidence: 60,
  scalp_itm_max_delta: 0.85,
  advisory_high_quality_min: 80,
  advisory_auto_min_quality: 55,
  scalp_orb_enabled: false,
  scalp_orb30_enabled: false,
  scalp_h2_enabled: false,
  scalp_dip_enabled: false,
  scalp_drive_enabled: false,
  scalp_dip_min_drop_pct: 0.3,
  scalp_dip_min_vwap_atr: 0,
  scalp_dip_entry_start: "09:45",
  scalp_dip_entry_end: "12:00",
  scalp_dip_target_points: 80,
  scalp_dip_sl_points: 40,
  scalp_drive_min_rise_pct: 0.4,
  scalp_drive_entry_start: "13:00",
  scalp_drive_entry_end: "14:30",
  scalp_drive_target_points: 80,
  scalp_drive_sl_points: 40,
  show_advisory_calls: true,
  advisory_min_confidence: 35,
  scalp_pm_enabled: false,
  scalp_pm_entry_start: "12:30",
  scalp_pm_entry_end: "14:30",
  scalp_pm_min_move_pct: 0.4,
  scalp_pm_vwap_margin_atr: 0.15,
  scalp_pm_target_points: 60,
  scalp_pm_sl_points: 40,
  scalp_ignition_enabled: true,
  scalp_ignition_min_move_pct: 0.35,
  scalp_ignition_min_body_pct: 0.6,
  scalp_ignition_min_range_atr: 1,
  scalp_ignition_target_points: 30,
  scalp_ignition_sl_points: 20,
  scalp_vwap_enabled: false,
  scalp_midday_box_enabled: false,
  scalp_allow_long: true,
  scalp_allow_short: true,
  scalp_breakout_enabled: true,
  scalp_pullback_enabled: true,
  scalp_htf_filter: true,
  min_confidence: 62,
  max_open_positions: 2,
  max_trades_per_day: 15,
  max_consecutive_losses: 5,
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

// Loose Pullback-only base used by the wide-target global presets validated on
// the 30-session Nov–Dec 2026 sample (1 lot, full charges, A/B-only auto gate).
const PULLBACK_ONLY_LOOSE: Record<string, any> = {
  ...BASE,
  scalp_min_adx: 14,
  scalp_min_atr: 10,
  scalp_rsi_bull: 55,
  scalp_rsi_bear: 45,
  scalp_ema_sep_min: 1,
  scalp_htf_filter: false,
  scalp_windows: [["09:25", "15:20"]],
  // Legacy metadata only: the engine's hard window is scalp_windows (09:25–15:20),
  // not these narrower Pullback preference times.
  scalp_pullback_windows: [["10:00", "11:30"], ["13:45", "15:20"]],
  scalp_pullback_enabled: true,
  scalp_breakout_enabled: false,
  scalp_orb_enabled: false,
  scalp_orb30_enabled: false,
  scalp_h2_enabled: false,
  scalp_dip_enabled: false,
  scalp_drive_enabled: false,
  scalp_pm_enabled: false,
  scalp_vwap_enabled: false,
  scalp_midday_box_enabled: false,
  scalp_ignition_enabled: false,
  min_confidence: 50,
  advisory_min_confidence: 25,
  advisory_auto_min_quality: 55,
  advisory_high_quality_min: 80,
  daily_max_loss: 4000,
  max_loss_per_trade: 3000,
  max_open_positions: 2,
  max_trades_per_day: 50,
  max_consecutive_losses: 5,
  decision_mode: "5m",
  decision_minutes: 5,
  decision_trigger: "instant",
  decision_scan_seconds: 5,
  auto_profile_switch: false,
  small_target_enabled: false,
};

export const PRESETS: Preset[] = [
  {
    id: "lab_best",
    name: "Lab Best",
    tagline: "5m · all day · HTF · pullback only · +20 / −15",
    patch: { ...BASE, scalp_sl_points: 15, scalp_breakout_enabled: false },
    evidence: { sessions: 78, trades: 75, win: 41.3, net: 5170, pf: 1.14, dd: 8790 },
    caveat: "Least-fragile 78-session cell: CE +₹1,151 and PE +₹4,019, but 54 unseen sessions net −₹225 and October carries the result. Reconstructed options. Not a guarantee.",
  },
  {
    id: "lab_tight",
    name: "Tight Stop",
    tagline: "5m · all day · HTF · pullback only · +20 / −12",
    patch: { ...BASE, scalp_sl_points: 12, scalp_breakout_enabled: false },
    evidence: { sessions: 78, trades: 79, win: 36.7, net: 4567, pf: 1.13, dd: 8532 },
    caveat: "Lower drawdown than Lab Best, but 55 unseen sessions were −₹1,819 / PF 0.93. Do not judge it on the original 23 sessions.",
  },
  {
    id: "pullback_long",
    name: "Long Pullback · research",
    tagline: "5m · all day · HTF · long only · +20 / −12",
    patch: { ...BASE, scalp_sl_points: 12, scalp_breakout_enabled: false, scalp_allow_short: false },
    evidence: { sessions: 78, trades: 35, win: 37.1, net: 2071, pf: 1.13, dd: 7805 },
    caveat: "Directional research profile. September 2026 lost −₹3,452; larger drawdown than shorts. Not a general edge.",
  },
  {
    id: "pullback_short",
    name: "Short Pullback · research",
    tagline: "5m · all day · HTF · short only · +20 / −12",
    patch: { ...BASE, scalp_sl_points: 12, scalp_breakout_enabled: false, scalp_allow_long: false },
    evidence: { sessions: 78, trades: 44, win: 36.4, net: 2496, pf: 1.13, dd: 3865 },
    caveat: "Smaller drawdown, but 55 unseen sessions were −₹2,419 / PF 0.86. Will underperform in a bullish regime.",
  },
  {
    id: "pm_finder",
    name: "Second-Half Setup Finder",
    tagline: "Afternoon 12:30–14:30 · PM drive / VWAP reclaim · +60 / −40 · 90m hold",
    patch: {
      ...BASE,
      scalp_sl_points: 40,
      scalp_target_points: 60,
      scalp_breakout_enabled: false,
      scalp_pullback_enabled: false,
      scalp_pm_enabled: true,
      max_hold_minutes: 90,
      max_loss_per_trade: 3000,
      max_trades_per_day: 15,
    },
    evidence: { sessions: 189, trades: 74, win: 45.9, net: 24468, pf: 1.36, dd: 11629 },
    caveat: "Actual option-engine test on 189 sessions in 2026: both halves positive. New research profile — not yet validated on the full multi-year sample; paper only.",
  },
  {
    id: "doc_17_9",
    name: "Document 17/9",
    tagline: "5m · two windows · +17 / −9 · baseline",
    patch: {
      ...BASE,
      scalp_windows: [["09:25", "11:15"], ["13:30", "15:20"]],
      scalp_target_points: 17,
      scalp_sl_points: 9,
      scalp_htf_filter: false,
    },
    evidence: { sessions: 78, trades: 49, win: 30.6, net: -2364, pf: 0.86, dd: 6829 },
    caveat: "The scalping document's baseline. Negative on 78 sessions; kept as a comparison reference only.",
  },
  {
    id: "pb_70_40_max_days",
    name: "Pullback 70/40 · Max Days",
    tagline: "Pullback only · loose filters · +70 / −40 · most profitable days",
    patch: {
      ...PULLBACK_ONLY_LOOSE,
      scalp_target_points: 70,
      scalp_sl_points: 40,
    },
    evidence: { sessions: 30, trades: 90, win: 41.1, net: 58215, pf: 1.72, dd: 9630 },
    caveat: "Nov–Dec 2026 30-session screen: 18/30 profitable days, net +₹58,215, but November +₹60,808 and December −₹2,593. Paper only; not a guarantee.",
  },
  {
    id: "pb_75_35_max_net",
    name: "Pullback 75/35 · Max Net",
    tagline: "Pullback only · loose filters · +75 / −35 · highest net & average",
    patch: {
      ...PULLBACK_ONLY_LOOSE,
      scalp_target_points: 75,
      scalp_sl_points: 35,
    },
    evidence: { sessions: 30, trades: 91, win: 41.8, net: 70944, pf: 1.93, dd: 13680 },
    caveat: "Nov–Dec 2026 30-session screen: 17/30 profitable days, net +₹70,944, but max drawdown ₹13,680 and 13-trade losing streak. Aggressive; paper only.",
  },
  {
    id: "pb_50_25_balanced",
    name: "Pullback 50/25 · Balanced",
    tagline: "Pullback only · loose filters · +50 / −25 · positive both months",
    patch: {
      ...PULLBACK_ONLY_LOOSE,
      scalp_target_points: 50,
      scalp_sl_points: 25,
    },
    evidence: { sessions: 30, trades: 119, win: 39.5, net: 42123, pf: 1.46, dd: 14156 },
    caveat: "Nov–Dec 2026 30-session screen: positive in both months (Nov +₹34,930, Dec +₹7,193), 16/30 profitable days, but high drawdown. Paper only.",
  },
];

export type TradePlan = {
  id: string;
  name: string;
  target: number;
  stop: number;
  tagline: string;
  mode?: "points" | "small_target";
  net_target?: number;
  net_loss?: number;
};

export const SMALL_TARGET_PLAN: TradePlan = {
  id: "small_target",
  name: "Small-target",
  target: 0,
  stop: 0,
  mode: "small_target",
  net_target: 350,
  net_loss: 100,
  tagline: "Charge-aware net ₹350 target · max ₹100 net loss",
};

export const TRADE_PLANS: TradePlan[] = [
  SMALL_TARGET_PLAN,
  { id: "quick", name: "Quick", target: 10, stop: 8, tagline: "Low target · low loss" },
  { id: "tight", name: "Tight", target: 15, stop: 10, tagline: "Small target · tight stop" },
  { id: "balanced", name: "Balanced", target: 20, stop: 12, tagline: "Balanced 20 / 12" },
  { id: "lab", name: "Lab", target: 20, stop: 15, tagline: "Current Lab Best 20 / 15" },
  { id: "wide", name: "Wide", target: 30, stop: 18, tagline: "Larger target · wider stop" },
  { id: "runner", name: "Runner", target: 40, stop: 15, tagline: "High target · low loss" },
  { id: "research", name: "Research", target: 60, stop: 40, tagline: "PM research 60 / 40" },
];

const TARGET_STOP_FIELDS = [
  ["scalp_target_points", "scalp_sl_points"],
  ["scalp_pm_target_points", "scalp_pm_sl_points"],
  ["scalp_dip_target_points", "scalp_dip_sl_points"],
  ["scalp_drive_target_points", "scalp_drive_sl_points"],
  ["scalp_ignition_target_points", "scalp_ignition_sl_points"],
] as const;

export function applyTradePlanToRisk(risk: any, plan: TradePlan): Record<string, any> {
  const out = { ...(risk || {}) };
  if (plan.mode === "small_target" || plan.id === "small_target") {
    out.small_target_enabled = true;
    // Re-enabling keeps the user's saved small-target values; the static plan
    // values (350/100) are only first-run defaults.
    out.small_target_net_profit = Number(out.small_target_net_profit ?? plan.net_target ?? 350);
    out.small_target_max_loss = Number(out.small_target_max_loss ?? plan.net_loss ?? 100);
    return out;
  }
  out.small_target_enabled = false;
  for (const [t, s] of TARGET_STOP_FIELDS) {
    out[t] = plan.target;
    out[s] = plan.stop;
  }
  out.trade_plan_id = plan.id;
  return out;
}

const PLAN_FIELD_SET = new Set<string>(TARGET_STOP_FIELDS.flatMap(([t, s]) => [t, s]));

export function activeTradePlan(risk: any): TradePlan | null {
  if (!risk) return null;
  if (risk.small_target_enabled) {
    return {
      ...SMALL_TARGET_PLAN,
      net_target: Number(risk.small_target_net_profit ?? SMALL_TARGET_PLAN.net_target ?? 350),
      net_loss: Number(risk.small_target_max_loss ?? SMALL_TARGET_PLAN.net_loss ?? 100),
    };
  }
  const matches = (plan: TradePlan) =>
    TARGET_STOP_FIELDS.every(([t, s]) => Number(risk[t]) === plan.target && Number(risk[s]) === plan.stop);
  if (risk.trade_plan_id) {
    const byId = TRADE_PLANS.find((p) => p.id === risk.trade_plan_id);
    if (byId && matches(byId)) return byId;
  }
  return TRADE_PLANS.find(matches) || null;
}

export function activePreset(risk: any): Preset | null {
  if (!risk) return null;
  const check = (p: Preset, ignorePlanFields = false) =>
    Object.entries(p.patch).every(([k, v]) => {
      if (ignorePlanFields && PLAN_FIELD_SET.has(k)) return true;
      if (k === "profile_id" || k === "trade_plan_id") return true;
      const cur = risk[k];
      if (typeof v === "object") return JSON.stringify(cur) === JSON.stringify(v);
      return cur === v || Number(cur) === Number(v);
    });
  if (risk.profile_id) {
    const named = PRESETS.find((p) => p.id === risk.profile_id);
    if (named && check(named, true)) return named;
  }
  for (const p of PRESETS) {
    if (check(p, false)) return p;
  }
  // Older saved settings may predate profile_id/target-plan separation.
  // Match the strategy shape while ignoring only the target/stop plan fields.
  for (const p of PRESETS) {
    if (check(p, true)) return p;
  }
  return null;
}
