export type Num = number | null;

export interface FeedHealth {
  ok: boolean;
  severity: string;
  feed_label: string;
  reason: string;
  spot_age_s?: number | null;
  chain_age_s?: number | null;
}

export interface Candle {
  t: number;
  time: string;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
  bars?: number;
}

export interface Level {
  name: string;
  price: number;
  kind?: string;
}

export interface PivotSet {
  label: string;
  source_ohlc: { high: number; low: number; close: number };
  fib: Record<string, number>;
  classic: Record<string, number>;
  camarilla: Record<string, number>;
  cpr: Record<string, number | boolean>;
  levels: Level[];
}

export interface OptionLeg {
  oi: number;
  chg_oi: number;
  prev_oi: number;
  ltp: number;
  iv: number;
  volume: number;
  bid: number;
  ask: number;
  mid: number;
  spread_pct: number;
  bid_qty: number;
  ask_qty: number;
  change_pct: number;
  delta?: number;
}

export interface StrikeRow {
  strike: number;
  ce: OptionLeg;
  pe: OptionLeg;
}

export interface ChainAnalysis {
  available: boolean;
  expiry?: string;
  expiries?: string[];
  atm?: number;
  strikes: StrikeRow[];
  totals: {
    ce_oi?: number;
    pe_oi?: number;
    ce_chg_oi?: number;
    pe_chg_oi?: number;
    total_oi?: number;
  };
  pcr: Num;
  prev_pcr?: Num;
  pcr_change: Num;
  bias?: string;
  max_pain: Num;
  walls: {
    ce_oi?: { strike: number; value: number }[];
    pe_oi?: { strike: number; value: number }[];
    ce_fresh?: { strike: number; value: number }[];
    pe_fresh?: { strike: number; value: number }[];
    resistance_strike?: Num;
    resistance_oi?: number;
    support_strike?: Num;
    support_oi?: number;
  };
  skew?: { put_iv: Num; call_iv: Num; put_minus_call: Num };
  quadrants?: {
    counts: Record<string, number>;
    dominant: string | null;
    samples: Record<string, any[]>;
  };
}

export interface IndicatorSet {
  ltp: number;
  ema9: Num;
  ema21: Num;
  ema50: Num;
  ema_slope_pct: Num;
  ema_alignment: string;
  ema_alignment_basis?: string;
  vwap: { vwap: number; upper1: number; lower1: number; upper2: number; lower2: number; above: boolean } | null;
  rsi14: Num;
  macd: any;
  atr14: Num;
  atr_pct: Num;
  volume_z: number;
  opening_range: any;
  rsi_divergence: string | null;
  candle_count: number;
  last_close: number;
}

export interface Snapshot {
  meta: {
    source: string;
    source_label: string;
    simulated: boolean;
    stale?: boolean;
    scenario?: string;
    now_ist: string;
    real_ist?: string;
    trading_date: string;
    live_error?: string | null;
    feed_health: FeedHealth;
    feed_v3?: any;
    pivot_ref: string;
    data_note?: string;
    replay?: any;
  };
  spot: { price: number; change: number; change_pct: number; open: number; high: number; low: number; prev_close: number };
  futures: { price: number; change_pct: number; basis: number };
  vix: { level: Num; change_pct: Num; regime: Regime };
  session: Session;
  expiry: { date: string; kind: string; label: string } | null;
  expiries: { date: string; kind: string; label: string }[];
  candles: Record<string, Candle[]>;
  indicators: Record<string, IndicatorSet>;
  patterns: Record<string, PatternMarker[]>;
  pivots: { day: PivotSet | null; weekly: PivotSet | null; context: any };
  option_chain: ChainAnalysis;
  mtf_levels?: any;
  news: { items: NewsItem[]; source: string; fetched_at: string | null; event_risk: EventRisk };
  regime: Regime;
  event_risk: EventRisk;
  warnings: { level: string; text: string }[];
}

export interface Regime {
  regime: string;
  label: string;
  score: number;
  size_multiplier: number;
  level?: Num;
  change_pct?: Num;
}

export interface Session {
  phase: string;
  label: string;
  is_trading_day: boolean;
  is_expiry_day: boolean;
  expiry_kind: string | null;
  minutes_to_close: Num;
  ist_time: string;
  ist_date: string;
  market_open: boolean;
  theta_warning: boolean;
}

export interface NewsItem {
  title: string;
  source: string;
  sentiment: string;
  impact: string;
  published: string;
  summary?: string;
  link?: string;
  category?: string;
}

export interface EventRisk {
  level: "GREEN" | "AMBER" | "RED";
  label: string;
  size_multiplier: number;
  reasons: string[];
  events?: { date: string; event: string; risk: string; days_away: number }[];
}

export interface PatternMarker {
  index: number;
  name: string;
  bias: string;
  strength: number;
  description?: string;
}

export interface Contract {
  symbol: string;
  expiry: string;
  strike: number;
  option_type: "CE" | "PE";
  contract_label: string;
  moneyness?: string;
  premium: number;
  premium_range: [number, number];
  bid: number;
  ask: number;
  spread_pct: number;
  iv: number;
  delta: number;
  gamma: number;
  theta: number;
  days_to_expiry: number;
  oi: number;
  chg_oi: number;
  lots: number;
  quantity: number;
  deployed_capital: number;
  max_loss: number;
  sizing: any;
  stop_loss: { premium: number; points: number; pct: number; source: string; note: string };
  target: {
    premium: number;
    points: number;
    gross_pct: number;
    net_pct: number;
    gross_profit: number;
    net_profit: number;
    charges: Record<string, number>;
    requested_net_pct: number;
    target_rr?: number | null;
    note: string;
    runner?: { level: string; spot: number; note: string } | null;
  };
  friction: { ok: boolean; severity: string; pct: number; charges: number; reason: string };
  small_target?: any;
  fair_rr?: number | null;
  luxalgo?: any;
  evaluated_strikes: any[];
}

export interface Signal {
  id?: number;
  created_at?: string;
  generated_at?: string;
  engine_mode?: "sanyam" | "luxalgo" | string;
  engine_label?: string;
  luxalgo?: any;
  confidence_kind?: "setup" | "setup_wait" | "readiness" | "preopen" | string;
  hypothesis?: any;
  status?: string;
  validity?: PersonaValidity | null;
  action: "BUY_CE" | "BUY_PE" | "NO_TRADE" | string;
  direction: string | null;
  confidence: number;
  confidence_raw?: number;
  confidence_level?: "HIGH" | "MEDIUM" | "LOW" | "SPECULATIVE" | "NONE" | string;
  confirmed?: boolean;
  call_tier?: "confirmed" | "advisory" | "no_trade" | string;
  raw_score?: number;
  quality_score?: number;
  quality_tier?: string | null;
  quality_passed?: number | null;
  quality_total?: number | null;
  high_quality_advisory?: boolean;
  auto_eligible?: boolean;
  advisory_auto_eligible?: boolean;
  auto_eligibility_reason?: string;
  small_target_enabled?: boolean;
  small_target?: any;
  advisory_reasons?: string[];
  duplicate_of?: number;
  cooldown_note?: string;
  confidence_breakdown?: Record<string, { points: number; max: number; note: string }>;
  confluence?: { score: number; tier: string; passed: number; total: number; failed?: string[] } | null;
  context?: {
    version?: number;
    score?: number;
    tier?: string;
    passed?: number;
    total?: number;
    failed?: string[];
    checks?: Array<{ name: string; ok: boolean; weight: number; detail: string }>;
    htf?: { ema?: string | null; rsi?: number | null; macd_bullish?: boolean | null };
    sentiment?: { score?: number; label?: string; aligned?: number; confidence?: number };
    volume_profile?: any;
    opening_range?: any;
    volatility?: any;
    micro?: any;
    ignition?: any;
    bias?: string;
    bias_label?: string;
    market_scan?: boolean;
    target_distance?: number;
    bull_score?: number;
    bear_score?: number;
    note?: string;
  } | null;
  setup: any | null;
  contract: Contract | null;
  rationale?: string[];
  invalidation?: string;
  entry_window?: { start: string; end: string; label: string };
  entry_validity?: string;
  entry_zone?: { low: number; high: number; suggested: number };
  no_trade_reasons?: string[];
  warnings?: string[];
  candidates?: any[];
  constraints?: any;
  event_risk?: EventRisk;
  ai?: {
    enabled?: boolean;
    verdict?: string;
    model_deep?: string;
    provider_deep?: string;
    model_fast?: string;
    provider_fast?: string;
    confidence_adjustment?: number;
    confidence_before?: number;
    confidence_after?: number;
    grounded?: boolean;
    error?: string | null;
    note?: string;
    veto?: boolean;
    warnings?: string[];
    nodes?: any[];
    event_risk?: string | null;
    key_risk?: string;
  };
  risk_gate?: any;
  market?: any;
  scan_meta?: any;
  original_action?: string;
  ai_veto?: boolean;
}

export interface PaperTrade {
  id: number;
  signal_id: number;
  created_at: string;
  entry_time: string;
  entry_price: number;
  lots: number;
  qty: number;
  sl: number;
  target: number;
  status: string;
  exit_time?: string;
  exit_price?: number;
  pnl?: number;
  charges?: number;
  payload?: any;
  ltp?: number;
  mtm?: number;
  mtm_pct?: number;
}

export interface PaperAccount {
  book: string;
  starting_cash: number;
  cash: number;
  equity: number;
  realized_pnl: number;
  unrealized_pnl: number;
  deployed_premium: number;
  market_value: number;
  estimated_exit_charges: number;
  open_positions: number;
  return_pct: number;
  updated_at?: string;
}

export interface PaperPosition {
  id: number;
  book: string;
  symbol: string;
  strike: number;
  option_type: "CE" | "PE";
  expiry?: string;
  qty: number;
  lots: number;
  avg_price: number;
  sl: number | null;
  tp: number | null;
  status: string;
  entry_ts: string;
  exit_ts?: string;
  exit_price?: number;
  entry_charges: number;
  exit_charges: number;
  realized_pnl?: number;
  tag?: string;
  signal_id?: number;
  meta?: any;
  mfe_premium?: number;
  mae_premium?: number;
  ltp?: number;
  bid?: number;
  ask?: number;
  mtm?: number;
  mtm_pct?: number;
  deployed?: number;
  planned_risk?: number;
  r_multiple?: number;
  contract?: string;
  exit_reason?: string;
}

export interface PaperOrder {
  id: number;
  ts: string;
  symbol: string;
  side: "BUY" | "SELL" | string;
  qty: number;
  order_type: string;
  limit_price?: number | null;
  status: string;
  fill_price?: number | null;
  fill_ts?: string | null;
  charges?: number | null;
  position_id?: number | null;
  tag?: string | null;
  reason?: string | null;
  meta?: any;
}

export interface PracticeTrade {
  id: number;
  date: string;
  entry_time: string;
  exit_time: string;
  decision_ts?: string | null;
  decision_time?: string | null;
  analysis_to_fill_seconds?: number | null;
  entry_ts?: string;
  exit_ts?: string;
  hold_minutes: number;
  contract: string;
  strike: number;
  option_type: string;
  qty: number;
  lots: number;
  entry: number;
  exit: number;
  sl: number;
  tp: number;
  reason: string;
  net_pnl: number;
  net_pct: number;
  r_multiple: number;
  mfe_pct: number;
  mae_pct: number;
  capture_ratio: number | null;
  entry_charges: number;
  exit_charges: number;
  confidence: number;
  setup_name: string;
  setup_id: string;
  action: string;
  signal_premium: number;
  fill_slippage: number;
  decision_info?: any;
  confluence?: { score: number; tier: string; passed: number; total: number; failed?: string[] } | null;
  context?: any;
  rationale?: string[];
  source: string;
  scenario?: string;
}

export interface PracticeDaily {
  date: string;
  source: string;
  scenario?: string;
  bars: number;
  signals: number;
  taken: number;
  trades: number;
  net_pnl: number;
  equity_end: number;
  spot_open: number;
  spot_close: number;
  spot_move_pct: number;
  skip_reasons?: Record<string, number>;
  data_note?: string;
}

export interface Dataset {
  id: string;
  name: string;
  date: string;
  source: string;
  filename?: string;
  imported_at: string;
  prior?: { high: number; low: number; close: number; date: string } | null;
  vix?: number | null;
  expiry?: any;
  option_intraday?: boolean;
  eod_chain?: boolean;
  quality?: {
    score?: number;
    candles?: number;
    option_rows?: number;
    option_snapshots?: number;
    strikes?: number;
    warnings?: string[];
  };
  candles_count?: number;
  option_rows_count?: number;
  notes?: string;
}

export interface PracticeResult {
  generated_at: string;
  source_requested: string;
  engine_mode?: "sanyam" | "luxalgo" | string;
  engine_label?: string;
  sources: Record<string, number>;
  sessions: number;
  days: number;
  starting_cash: number;
  ending_equity: number;
  metrics: any;
  daily: PracticeDaily[];
  trades: PracticeTrade[];
  decisions: any[];
  equity_curve: { ts: string; date: string; time: string; equity: number; cash: number; realized: number; unrealized: number; open_positions: number }[];
  data_quality: any[];
  execution_model: Record<string, any>;
  constraints: any;
  ai?: {
    requested: boolean;
    enabled: boolean;
    provider?: string | null;
    model?: string | null;
    verdicts?: Record<string, number>;
    errors?: number;
    policy?: string;
    ready?: boolean;
    error?: string | null;
    audits?: number;
    max_calls?: number;
    budget_seconds?: number;
    budget_exhausted?: boolean;
  };
  label: string;
}

export interface RiskSettings {
  capital: number;
  budget: number;
  max_loss_per_trade: number;
  daily_max_loss: number;
  target_pct: number;
  sl_pct: number;
  min_confidence: number;
  advisory_min_confidence?: number;
  advisory_high_quality_min?: number;
  advisory_auto_min_quality?: number;
  small_target_enabled?: boolean;
  small_target_net_profit?: number;
  small_target_max_loss?: number;
  small_target_max_spread_ratio?: number;
  small_target_min_stop_points?: number;
  small_target_cooldown_minutes?: number;
  proximity_points: number;
  max_spread_pct: number;
  min_premium: number;
  max_lots: number;
  allow_opening_range: boolean;
  mode: string;
  decision_mode?: "5m" | "1m" | "hybrid" | "custom";
  profile_id?: string;
  trade_plan_id?: string;
  decision_minutes?: number;
  decision_trigger?: "instant" | "candle_close";
  decision_scan_seconds?: number;
  entry_confirmation?: "none" | "1m";
  ai_policy?: "advisory" | "veto_downgrade" | "half_size";
  rr_ratio?: number;
  ai_max_calls?: number;
  ai_budget_seconds?: number;
  profit_lock_trigger_pct?: number;
  profit_lock_giveback_pct?: number;
  momentum_exit?: boolean;
  momentum_min_profit_pct?: number;
  momentum_score_min?: number;
  momentum_minutes?: number;
  exit_monitor_seconds?: number;
  max_trades_per_day?: number;
  max_consecutive_losses?: number;
  max_open_positions?: number;
  breakeven_trigger_pct?: number;
  breakeven_lock_pct?: number;
  trail_pct?: number;
  max_hold_minutes?: number;
  min_confluence?: number;
  context_mode?: boolean;
}

export interface AiRole {
  provider: string;
  model: string;
  base_url: string;
  api_key: string;
  temperature: number;
  max_tokens: number;
  has_key?: boolean;
}

export interface PersonaSettings {
  enabled: boolean;
  name: string;
  provider: string;
  model: string;
  base_url: string;
  api_key: string;
  temperature: number;
  max_tokens: number;
  interval_seconds: number;
  max_calls_per_day: number;
  only_market_hours: boolean;
  has_key?: boolean;
}

export interface PersonaValidity {
  status: string;
  moneyness?: string | null;
  label: string;
  tone: string;
  allow_trade: boolean;
  reason: string;
  entry?: number | null;
  stop?: number | null;
  target?: number | null;
  ltp?: number | null;
  bid?: number | null;
  ask?: number | null;
  change_pct?: number | null;
  age_minutes?: number | null;
  suggested_sl?: number | null;
  suggested_tp?: number | null;
  expiry?: string | null;
  spot?: number | null;
  spot_at_read?: number | null;
  checked_at?: string | null;
}

export interface PersonaCall {
  call: "BUY_CE" | "BUY_PE" | "WAIT" | string;
  option_type?: "CE" | "PE" | null;
  strike?: number | null;
  moneyness?: "ITM" | "ATM" | "OTM" | string | null;
  bias?: string;
  conviction?: number;
  setup?: string;
  entry?: number | null;
  stop?: number | null;
  target?: number | null;
  advice?: string;
  risks?: string[];
  invalidation?: string;
  watch_levels?: { support?: number | null; resistance?: number | null };
  spot_at_read?: number | null;
  expiry?: string | null;
  validity?: PersonaValidity | null;
}

export interface PersonaHistoryEntry {
  id?: string;
  ts?: string;
  origin?: string;
  call?: PersonaCall;
  option_expiry?: string | null;
  validity?: PersonaValidity | null;
  model?: string | null;
  provider?: string | null;
  tokens?: number;
  latency_ms?: number | null;
  market?: {
    spot?: number | null; vix?: number | null; feed_ok?: boolean;
    engine_action?: string | null; engine_confidence?: number | null; session?: string | null;
  };
}

export interface PersonaState {
  configured: boolean;
  enabled: boolean;
  name: string;
  role: string;
  avatar: string;
  model?: string | null;
  provider?: string | null;
  state: string;
  last_error?: string | null;
  last_updated?: string | null;
  next_update_at?: string | null;
  call?: PersonaCall | null;
  call_validity?: PersonaValidity | null;
  history?: PersonaHistoryEntry[];
  usage?: { calls_today?: number; tokens_today?: number; last_tokens?: number; last_latency_ms?: number | null };
  calls_cap?: number;
  interval_seconds?: number;
  market_open?: boolean;
  session_phase?: string;
  advisory_only?: boolean;
}

export interface PaperSettings {
  mode: "manual" | "autonomous";
  wallet_mode: "continue" | "new";
  starting_cash: number;
  autonomous_scan_seconds: number;
  autonomous_use_ai: boolean;
  feed_log_seconds: number;
  log_feed: boolean;
}

export interface PaperSession {
  date: string;
  mode: string;
  wallet_mode: string;
  starting_cash: number;
  ending_cash?: number | null;
  ending_equity?: number | null;
  realized_pnl?: number | null;
  trades?: number | null;
  today_trades?: number;
  status: "open" | "closed" | string;
  created_at?: string;
  closed_at?: string | null;
  current_cash?: number;
  current_equity?: number;
  current_realized?: number;
  day_pnl?: number;
  open_positions?: number;
  day_return_pct?: number;
  logs_dir?: string;
}

export interface Settings {
  risk: RiskSettings;
  paper?: PaperSettings;
  ai: {
    enabled: boolean;
    fallback_to_fast: boolean;
    fast: AiRole;
    deep: AiRole;
  };
  persona?: PersonaSettings;
  engine?: { mode: "sanyam" | "luxalgo" | string; luxalgo?: Record<string, any> };
  broker: { provider: string; api_key: string; api_secret: string; access_token: string; read_only: boolean; status: string };
  ui: {
    pivot_ref: string;
    pivot_overlay: string;
    show_vwap: boolean;
    show_ema: boolean;
    show_oi_walls: boolean;
    sound_alerts: boolean;
    auto_scan: string;
    scenario: string;
    theme: string;
    sim_time?: string;
  };
  daily: { reset_date: string | null; locked: boolean };
}

export interface DailyState {
  pnl_today: number;
  locked: boolean;
  auto_locked: boolean;
  reason?: "daily_loss" | "max_trades" | "loss_streak" | "manual" | null;
  reason_label?: string | null;
  reset_date: string | null;
  manual_lock_date?: string | null;
  manual_locked?: boolean;
  daily_max_loss: number;
  trades_today?: number;
  max_trades_per_day?: number;
  consecutive_losses?: number;
  max_consecutive_losses?: number;
}

export interface ReplaySignal {
  date: string;
  scenario: string;
  entry_time: string;
  exit_time?: string;
  outcome: string;
  reason: string;
  entry_premium: number;
  exit_premium: number;
  net_pnl: number;
  net_pct: number;
  confidence: number;
  setup_name: string;
  setup_id: string;
  action: string;
  strike: number;
  option_type: string;
  spot: number;
  chart_time: number;
  trigger?: string;
  reasons?: string[];
}

export interface ReplayData {
  date: string;
  scenario: string;
  source?: string;
  data_note?: string;
  dataset_id?: string;
  timeframe: string;
  prior: { high: number; low: number; close: number };
  pivots: Record<string, number>;
  candles: Candle[];
  signals: ReplaySignal[];
  stats: any;
  label: string;
  note: string;
}

export interface AnalyticsData {
  live: any;
  shadow: any;
  calibration: { buckets: any[]; brier: Num; samples: number; note: string };
  attribution: any;
  recent_trades: PaperTrade[];
  updated_at: string;
}

export interface ProviderInfo {
  name: string;
  base_url: string;
  key_env: string;
  key_hint: string;
  models: string[];
  docs: string;
  kind: string;
}
