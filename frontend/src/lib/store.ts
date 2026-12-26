"use client";

import { create } from "zustand";
import { toast } from "sonner";
import { api, WS_BASE } from "./api";
import { applyTradePlanToRisk, activePreset, activeTradePlan, SMALL_TARGET_PLAN, TRADE_PLANS, type TradePlan } from "./presets";
import { isAutoEligibleEngineSignal, isConfirmedEngineSignal } from "./autoEligibility";
import type {
  AnalyticsData, DailyState, Dataset, PaperAccount, PaperOrder, PaperPosition, PaperSession, PaperTrade, PracticeResult,
  PersonaState, ProviderInfo, ReplayData, Settings, Signal, Snapshot,
} from "./types";

type AutoScan = "off" | "1m" | "2m" | "3m" | "4m" | "5m" | "6m" | "7m" | "10m" | "15m";

interface ScanEvent {
  event: string;
  node?: string;
  message?: string;
  ts?: string;
  latency_ms?: number;
  model?: string;
  grounded?: boolean;
}

export interface CallAlert {
  id: string;
  kind: "BUY" | "SELL";
  side: "CALL" | "PUT" | "EXIT";
  title: string;
  contract?: string;
  entry?: number;
  sl?: number;
  tp?: number;
  ltp?: number;
  pnl?: number;
  reason?: string;
  confidence?: number;
  moneyness?: string | null;
  note?: string;
  at: number;
}

export interface CallOffer {
  id: string;
  source: "engine" | "persona";
  action: "BUY_CE" | "BUY_PE";
  title: string;
  contract: string;
  strike: number;
  option_type: "CE" | "PE";
  moneyness?: string | null;
  expiry?: string | null;
  entry?: number | null;
  sl?: number | null;
  tp?: number | null;
  ltp?: number | null;
  confidence?: number | null;
  conviction?: number | null;
  tier?: string | null;
  quality_score?: number | null;
  quality_tier?: string | null;
  quality_passed?: number | null;
  quality_total?: number | null;
  high_quality_advisory?: boolean;
  auto_eligible?: boolean;
  advisory_auto_eligible?: boolean;
  auto_eligibility_reason?: string | null;
  setup?: string;
  advice?: string;
  note?: string;
  validity?: any;
  signal_id?: number | null;
  persona_id?: string | null;
  persona_ts?: string | null;
  can_trade?: boolean;
  auto_managed?: boolean;
  at: number;
}

export type CallOfferInput = Omit<CallOffer, "id" | "at"> & { id?: string };

interface State {
  snapshot: Snapshot | null;
  signals: Signal[];
  signalHistory: Signal[];
  latestSignal: Signal | null;
  liveConnected: boolean;
  paperTrades: PaperTrade[];
  paperAccount: PaperAccount | null;
  paperPositions: PaperPosition[];
  paperOrders: PaperOrder[];
  paperHistory: any[];
  paperSession: PaperSession | null;
  paperSessions: PaperSession[];
  practice: PracticeResult | null;
  loadingPractice: boolean;
  datasets: Dataset[];
  loadingDatasets: boolean;
  importingDataset: boolean;
  daily: DailyState | null;
  settings: Settings | null;
  settingsTab: "strategy" | "data" | "persona" | "paper" | "update";
  providers: Record<string, ProviderInfo>;
  persona: PersonaState | null;
  personaLoading: boolean;
  engineMode: "sanyam" | "luxalgo";
  engineSwitching: boolean;
  luxalgoAnalysis: any;
  guideOpen: boolean;
  analytics: AnalyticsData | null;
  replay: ReplayData | null;
  replayMode: boolean;
  replayStep: number;
  scanning: boolean;
  scanEvents: ScanEvent[];
  loadingAnalytics: boolean;
  loadingReplay: boolean;
  error: string | null;
  booted: boolean;
  callAlert: CallAlert | null;
  callOffers: CallOffer[];
  applyLiveTick: (tick: any) => void;
  pushCallAlert: (alert: Omit<CallAlert, "id" | "at">) => void;
  clearCallAlert: () => void;
  pushCallOffer: (offer: CallOfferInput) => void;
  dismissCallOffer: (id: string) => void;
  executeCallOffer: (offer: CallOffer) => Promise<boolean>;

  chartTf: string;
  showPivots: boolean;
  showVwap: boolean;
  showEma: boolean;
  showOiWalls: boolean;
  pivotRef: "spot" | "futures";
  overlay: "fib" | "classic" | "camarilla" | "weekly";
  autoScan: AutoScan;
  scenario: string;
  simTime: string;

  settingsOpen: boolean;
  riskOpen: boolean;
  drawerOpen: boolean;
  drawerTab: "news" | "lab" | "replay" | "practice" | "data";
  view: "signals" | "replay" | "paper";

  hydrate: () => Promise<void>;
  fetchState: (opts?: { silent?: boolean }) => Promise<void>;
  scan: (ai?: boolean, silent?: boolean) => Promise<void>;
  takePaper: (id: number) => Promise<boolean>;
  placePaperOrder: (body: any) => Promise<any>;
  dismiss: (id: number) => Promise<void>;
  closeTrade: (id: number, reason?: string) => Promise<void>;
  resetPaper: (startingCash?: number) => Promise<void>;
  fetchPaperSession: () => Promise<void>;
  configurePaperSession: (patch: any) => Promise<void>;
  setPaperMode: (mode: "manual" | "autonomous") => Promise<void>;
  startPaperSession: (walletMode: "continue" | "new", startingCash: number) => Promise<void>;
  runPractice: (source?: string, days?: number, startingCash?: number, useAi?: boolean) => Promise<PracticeResult | null>;
  fetchPractice: () => Promise<void>;
  fetchDatasets: () => Promise<void>;
  importDataset: (body: any) => Promise<any>;
  importDatasetUrl: (body: any) => Promise<any>;
  fetchYahooDataset: (body: any) => Promise<any>;
  fetchUpstoxDataset: (body: any) => Promise<any>;
  upstoxLoginUrl: () => Promise<any>;
  testUpstox: () => Promise<any>;
  chainArchive: any;
  fetchChainArchive: () => Promise<void>;
  captureChain: () => Promise<any>;
  validationLock: any;
  validation: any;
  loadingValidation: boolean;
  fetchValidationLock: () => Promise<void>;
  runWalkforward: (body: any) => Promise<any>;
  deleteDataset: (id: string) => Promise<void>;
  runDatasetPractice: (ids: string[], constraints?: any, startingCash?: number, useAi?: boolean) => Promise<PracticeResult | null>;
  loadDatasetChart: (id: string, tf?: string) => Promise<void>;
  resetDaily: () => Promise<void>;
  lockDay: () => Promise<void>;
  saveRisk: (patch: Partial<Settings["risk"]>) => Promise<void>;
  applyPreset: (preset: { name: string; patch: Record<string, any> }) => Promise<void>;
  applyTradePlan: (plan: TradePlan) => Promise<void>;
  setSmallTarget: (on: boolean) => Promise<void>;
  runPersona: () => Promise<void>;
  setFastScan: (enabled: boolean) => Promise<void>;
  saveSettings: (patch: any) => Promise<boolean>;
  setEngineMode: (mode: "sanyam" | "luxalgo") => Promise<void>;
  setMode: (mode: "paper" | "signal") => Promise<void>;
  testAI: (role: string, cfg: any) => Promise<any>;
  listModels: (role: string, cfg: any) => Promise<any>;
  fetchProviders: () => Promise<void>;
  fetchAnalytics: (refresh?: boolean) => Promise<void>;
  refreshBacktest: () => Promise<void>;
  loadReplay: (date: string, tf?: string) => Promise<void>;
  setReplayStep: (n: number) => void;
  setReplayMode: (on: boolean) => void;

  setChartTf: (tf: string) => void;
  setPivotRef: (ref: "spot" | "futures") => void;
  setOverlay: (o: "fib" | "classic" | "camarilla" | "weekly") => void;
  toggle: (k: "showPivots" | "showVwap" | "showEma" | "showOiWalls") => void;
  setAutoScan: (v: AutoScan) => void;
  setScenario: (v: string) => void;
  setSimTime: (v: string) => void;
  setSettingsOpen: (v: boolean) => void;
  setGuideOpen: (v: boolean) => void;
  setSettingsTab: (tab: "strategy" | "data" | "persona" | "paper" | "update") => void;
  openSettingsTab: (tab: "strategy" | "data" | "persona" | "paper" | "update") => void;
  setRiskOpen: (v: boolean) => void;
  setView: (v: "signals" | "replay" | "paper") => void;
  setDecisionMode: (mode: "5m" | "1m" | "hybrid") => Promise<void>;
  setDecisionCadence: (minutes: number, confirm1m: boolean) => Promise<void>;
  setDrawer: (open: boolean, tab?: "news" | "lab" | "replay" | "practice" | "data") => void;
  beep: (kind?: "up" | "down") => void;
}

let stateInFlight = false;
let lastLiveCandleAt = 0;
let lastStateAt = 0;
const seenClosedPositions = new Set<number>();
const seenOpenPositions = new Set<number>();
const seenFastScanSignals = new Set<number>();
const seenPersonaCallIds = new Set<string>();

function offerFromEngineSignal(s: any, settings: Settings | null): CallOfferInput | null {
  if (!s?.id || !String(s.action || "").startsWith("BUY") || !s.contract) return null;
  const lux = s.engine_mode === "luxalgo";
  const opt: "CE" | "PE" = String(s.contract.option_type || "").toUpperCase() === "CE" ? "CE" : "PE";
  const v = s.validity || {};
  const confirmed = isConfirmedEngineSignal(s);
  const autoEligible = isAutoEligibleEngineSignal(s);
  const autoManaged = (settings?.paper?.mode || "manual") === "autonomous" && autoEligible;
  const strike = Number(s.contract.strike || 0);
  if (!strike) return null;
  const st = s.contract.small_target;
  const smallNote = st?.enabled
    ? ` · Small-target net +₹${Number(st.net_profit ?? 0).toFixed(0)} / −₹${Number(st.max_loss_net ?? 0).toFixed(0)}`
    : "";
  return {
    id: `engine-${s.id}`,
    source: "engine",
    action: s.action === "BUY_CE" ? "BUY_CE" : "BUY_PE",
    title: s.action === "BUY_CE" ? "BUY CALL" : "BUY PUT",
    contract: s.contract.contract_label || `NIFTY ${s.contract.expiry || ""} ${Math.round(strike)} ${opt}`.trim(),
    strike,
    option_type: opt,
    moneyness: v.moneyness || s.contract.moneyness || null,
    expiry: s.contract.expiry || null,
    entry: Number(s.contract.premium || 0) || null,
    sl: Number(s.contract.stop_loss?.premium || 0) || null,
    tp: Number(s.contract.target?.premium || 0) || null,
    ltp: v.ltp != null ? Number(v.ltp) : null,
    confidence: s.confidence != null ? Number(s.confidence) : null,
    tier: confirmed ? "confirmed" : autoEligible ? "auto-advisory" : "advisory",
    quality_score: s.quality_score ?? s.raw_score ?? (s.confidence != null ? Number(s.confidence) : null),
    quality_tier: s.quality_tier || (s.confluence?.tier ?? null),
    quality_passed: s.quality_passed ?? s.confluence?.passed ?? null,
    quality_total: s.quality_total ?? s.confluence?.total ?? null,
    high_quality_advisory: !!s.high_quality_advisory,
    auto_eligible: autoEligible,
    advisory_auto_eligible: !confirmed && autoEligible,
    auto_eligibility_reason: s.auto_eligibility_reason || null,
    setup: s.setup?.name || "",
    note: (lux ? "LuxAlgo SMC · " : "") + (confirmed
      ? `Confirmed · ${s.contract.lots || 1} lot · ${s.contract.quantity || 65} qty`
      : `${autoEligible ? "Auto-eligible advisory" : s.high_quality_advisory ? "High-quality advisory" : "Advisory"}${s.quality_score != null ? ` · quality ${s.quality_score}/100${s.quality_tier ? ` ${s.quality_tier}` : ""}` : ""} · ${s.contract.lots || 1} lot · ${s.contract.quantity || 65} qty`) + smallNote,
    validity: v,
    signal_id: Number(s.id),
    can_trade: !autoManaged && v.allow_trade !== false,
    auto_managed: autoManaged,
  };
}

function offerFromPersonaEntry(entry: any): CallOfferInput | null {
  const c = entry?.call || {};
  if (!entry?.id || !["BUY_CE", "BUY_PE"].includes(String(c.call))) return null;
  const strike = Number(c.strike || 0);
  if (!strike) return null;
  const v = c.validity || entry.validity || {};
  const opt: "CE" | "PE" = String(c.option_type || (c.call === "BUY_CE" ? "CE" : "PE")).toUpperCase() === "CE" ? "CE" : "PE";
  const sl = v.suggested_sl ?? c.stop;
  const tp = v.suggested_tp ?? c.target;
  const entryPx = c.entry ?? v.entry;
  return {
    id: `persona-${entry.id}`,
    source: "persona",
    action: c.call,
    title: c.call === "BUY_CE" ? "BUY CALL" : "BUY PUT",
    contract: `NIFTY ${c.expiry || entry.option_expiry || ""} ${Math.round(strike)} ${opt}`.replace(/\s+/g, " ").trim(),
    strike,
    option_type: opt,
    moneyness: c.moneyness || v.moneyness || null,
    expiry: c.expiry || entry.option_expiry || null,
    entry: entryPx != null ? Number(entryPx) : null,
    sl: sl != null ? Number(sl) : null,
    tp: tp != null ? Number(tp) : null,
    ltp: v.ltp != null ? Number(v.ltp) : null,
    conviction: c.conviction != null ? Number(c.conviction) : null,
    setup: c.setup || "",
    advice: c.advice || "",
    note: `Aarav · conviction ${c.conviction ?? "—"}/100 · 1 lot (65 qty)`,
    validity: v,
    persona_id: String(entry.id),
    persona_ts: entry.ts || null,
    can_trade: v.allow_trade !== false,
  };
}

export const useStore = create<State>()((set, get) => ({
  snapshot: null,
  signals: [],
  signalHistory: [],
  latestSignal: null,
  liveConnected: false,
  paperTrades: [],
  paperAccount: null,
  paperPositions: [],
  paperOrders: [],
  paperHistory: [],
  paperSession: null,
  paperSessions: [],
  practice: null,
  loadingPractice: false,
  datasets: [],
  loadingDatasets: false,
  importingDataset: false,
  daily: null,
  settings: null,
  settingsTab: "strategy",
  providers: {},
  persona: null,
  personaLoading: false,
  engineMode: "sanyam",
  engineSwitching: false,
  luxalgoAnalysis: null,
  guideOpen: false,
  analytics: null,
  replay: null,
  replayMode: false,
  replayStep: 9999,
  scanning: false,
  scanEvents: [],
  loadingAnalytics: false,
  loadingReplay: false,
  error: null,
  booted: false,
  callAlert: null,
  callOffers: [],
  chainArchive: null,
  validationLock: null,
  validation: null,
  loadingValidation: false,

  chartTf: "5m",
  showPivots: false,
  showVwap: true,
  showEma: true,
  showOiWalls: true,
  pivotRef: "spot",
  overlay: "fib",
  autoScan: "5m",
  scenario: "auto",
  simTime: "",
  settingsOpen: false,
  riskOpen: false,
  drawerOpen: false,
  drawerTab: "news",
  view: "signals",

  hydrate: async () => {
    try {
      const s = await api.settings();
      set({
        settings: s,
        engineMode: s?.engine?.mode === "luxalgo" ? "luxalgo" : "sanyam",
        scenario: s?.ui?.scenario || "auto",
        simTime: s?.ui?.sim_time || "",
        pivotRef: (s?.ui?.pivot_ref as any) || "spot",
        autoScan: (s?.ui?.auto_scan as any) || "5m",
      });
    } catch {}
    await get().fetchState({ silent: true });
  },

  fetchState: async (opts) => {
    if (stateInFlight) return;
    if (!opts?.silent && Date.now() - lastStateAt < 1200) return;
    stateInFlight = true;
    try {
      const wasBooted = get().booted;
      const prevOpen = new Set((get().paperPositions || []).map((p) => Number(p.id)));
      const data = await api.state(get().scenario, get().simTime || undefined);
      lastStateAt = Date.now();
      const liveSignal = data.latest_decision?.signal
        || (data.signals || [])[0]
        || null;
      const nextEngine = data.engine_mode === "luxalgo" ? "luxalgo" : "sanyam";
      set({
        snapshot: data.snapshot,
        latestSignal: liveSignal,
        engineMode: nextEngine,
        luxalgoAnalysis: nextEngine === "luxalgo" ? (data.luxalgo_analysis || null) : null,
        signals: data.signals || [],
        signalHistory: data.signal_history || data.signals || [],
        paperTrades: data.paper_trades || [],
        paperAccount: data.paper_account || null,
        paperPositions: data.paper_positions || [],
        paperOrders: data.paper_orders || [],
        paperHistory: data.paper_trade_history || [],
        paperSession: data.paper_session || null,
        daily: data.daily,
        settings: data.settings,
        persona: data.persona || get().persona,
        booted: true,
        error: null,
      });
      // Engine calls and Aarav calls now surface as a global bottom-right
      // actionable offer on every view (Signals, Replay, Paper). On the first
      // boot we seed the seen sets so old calls do not spam the popup.
      const nowSignals: any[] = data.signals || [];
      const tradingDate = String((data.snapshot?.meta || {}).trading_date || "");
      if (!wasBooted) {
        nowSignals.forEach((s: any) => { if (s?.id) seenFastScanSignals.add(Number(s.id)); });
      } else {
        const freshSignals = nowSignals.filter((s: any) =>
          s?.id
          && !seenFastScanSignals.has(Number(s.id))
          && String(s.action || "").startsWith("BUY")
          && (!tradingDate || String(s.created_at || "").slice(0, 10) === tradingDate)
        );
        freshSignals.forEach((sigItem: any) => {
          seenFastScanSignals.add(Number(sigItem.id));
          const offer = offerFromEngineSignal(sigItem, get().settings);
          if (offer) get().pushCallOffer(offer);
        });
      }
      const personaState: any = data.persona || get().persona;
      const personaHistory: any[] = Array.isArray(personaState?.history) ? personaState.history : [];
      if (!wasBooted) {
        personaHistory.forEach((h: any) => {
          if (h?.id) seenPersonaCallIds.add(String(h.id));
        });
      } else {
        for (const h of personaHistory) {
          const hid = String(h?.id || "");
          if (!hid || seenPersonaCallIds.has(hid)) continue;
          seenPersonaCallIds.add(hid);
          // Persona trade-call notifications are intentionally disabled.
        }
      }

      const positions: any[] = data.paper_positions || [];
      const nowOpen = new Set(positions.map((p: any) => Number(p.id)));
      const closedHistory: any[] = data.paper_trade_history || [];
      // A new paper position appeared (manual or autonomous). Surface it as a
      // real BUY alert with the filled contract and risk levels.
      if (!wasBooted) {
        nowOpen.forEach((id) => seenOpenPositions.add(id));
        closedHistory.forEach((t: any) => { if (t?.id != null) seenClosedPositions.add(Number(t.id)); });
      } else {
        for (const p of positions) {
          const id = Number(p.id);
          if (seenOpenPositions.has(id) || seenClosedPositions.has(id)) continue;
          seenOpenPositions.add(id);
          // A manual fill follows the user's click and the signal alert they
          // already saw. Only autonomous entries need a fresh full-screen alert.
          if (p.meta?.origin !== "autonomous") continue;
          const isCall = String(p.option_type || "").toUpperCase() === "CE";
          get().pushCallAlert({
            kind: "BUY",
            side: isCall ? "CALL" : "PUT",
            title: isCall ? "BUY CALL" : "BUY PUT",
            contract: p.contract || `NIFTY ${p.expiry || ""} ${Math.round(Number(p.strike || 0))} ${p.option_type || ""}`.trim(),
            entry: Number(p.avg_price || 0),
            ltp: Number(p.ltp || p.avg_price || 0),
            sl: Number(p.sl || 0),
            tp: Number(p.tp || 0),
            moneyness: p.meta?.contract?.moneyness || null,
            note: `AUTO PAPER · ${p.meta?.contract?.moneyness ? `${p.meta.contract.moneyness} · ` : ""}${p.lots ? `${p.lots} lot(s) · ` : ""}${p.qty || ""} qty`,
          });
        }
      }
      // A newly closed trade appears in paper_trade_history even if the
      // position opened and closed between two state polls. Surface a SELL
      // exit alert for it (SL/TP/time/manual/square-off).
      if (wasBooted) {
        for (const closed of closedHistory) {
          const cid = Number(closed?.id);
          if (!Number.isFinite(cid) || seenClosedPositions.has(cid) || nowOpen.has(cid)) continue;
          if (!closed?.exit_ts && closed?.exit_price == null) continue;
          seenClosedPositions.add(cid);
          seenOpenPositions.delete(cid);
          const isCallOpt = String(closed.option_type || "").toUpperCase() === "CE";
          get().pushCallAlert({
            kind: "SELL",
            side: "EXIT",
            title: "POSITION CLOSED",
            contract: `NIFTY ${closed.expiry || ""} ${Math.round(Number(closed.strike || 0))} ${closed.option_type || ""}`.trim(),
            entry: Number(closed.avg_price || 0),
            ltp: Number(closed.exit_price || 0),
            pnl: Number(closed.realized_pnl || 0),
            reason: String(closed.exit_reason || "CLOSED"),
            moneyness: closed.meta?.contract?.moneyness || null,
            note: `SELL EXIT · ${isCallOpt ? "CALL" : "PUT"}${closed.meta?.contract?.moneyness ? ` · ${closed.meta.contract.moneyness}` : ""} · Exit ₹${Number(closed.exit_price || 0).toFixed(2)} · Gross ₹${((Number(closed.exit_price || 0) - Number(closed.avg_price || 0)) * Number(closed.qty || 0)).toFixed(2)} · Charges ₹${(Number(closed.entry_charges || 0) + Number(closed.exit_charges || 0)).toFixed(2)}`,
          });
          toast.info(`EXIT ${isCallOpt ? "CALL" : "PUT"} · ${closed.exit_reason || "CLOSED"}`, {
            description: `Net P&L ₹${Number(closed.realized_pnl || 0).toFixed(2)} · exit ₹${Number(closed.exit_price || 0).toFixed(2)}`,
          });
        }
      }
      // A position that disappeared was closed by SL/TP/profit-lock/momentum/
      // square-off. Surface it as a real SELL call, with the broker's reason.
      if (wasBooted && prevOpen.size) {
        const history: any[] = data.paper_trade_history || [];
        for (const id of prevOpen) {
          if (nowOpen.has(id) || seenClosedPositions.has(id)) continue;
          seenOpenPositions.delete(id);
          const closed = history.find((t) => Number(t.id) === id);
          if (!closed) continue;
          seenClosedPositions.add(id);
          get().pushCallAlert({
            kind: "SELL",
            side: "EXIT",
            title: "POSITION CLOSED",
            contract: `NIFTY ${closed.expiry || ""} ${Math.round(Number(closed.strike || 0))} ${closed.option_type || ""}`.trim(),
            entry: Number(closed.avg_price || 0),
            ltp: Number(closed.exit_price || 0),
            pnl: Number(closed.realized_pnl || 0),
            reason: String(closed.exit_reason || "CLOSED"),
            moneyness: closed.meta?.contract?.moneyness || null,
            note: `Exit ₹${Number(closed.exit_price || 0).toFixed(2)}${closed.meta?.contract?.moneyness ? ` · ${closed.meta.contract.moneyness}` : ""} · Gross ₹${((Number(closed.exit_price || 0) - Number(closed.avg_price || 0)) * Number(closed.qty || 0)).toFixed(2)} · Charges ₹${(Number(closed.entry_charges || 0) + Number(closed.exit_charges || 0)).toFixed(2)}`,
          });
        }
      }
      // Keep the open-position memory in sync even if a position vanished
      // without a matching history row yet.
      for (const id of Array.from(seenOpenPositions)) {
        if (!nowOpen.has(id)) seenOpenPositions.delete(id);
      }
      if (!get().providers || Object.keys(get().providers).length === 0) get().fetchProviders();
    } catch (e: any) {
      set({ error: String(e?.message || e), booted: true });
    } finally {
      stateInFlight = false;
    }
  },

  scan: async (ai = true, silent = false) => {
    if (get().scanning) return;
    const scanId = Math.random().toString(36).slice(2, 12);
    set({ scanning: true, scanEvents: [] });
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${WS_BASE}/ws/scan/${scanId}`);
      ws.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(ev.data);
          set((s) => ({ scanEvents: [...s.scanEvents, parsed].slice(-60) }));
        } catch {}
      };
      await new Promise((r) => setTimeout(r, 120));
      const sig: Signal = await api.scan(
        { ai, scenario: get().scenario, pivot_ref: get().pivotRef, sim_time: get().simTime || undefined },
        scanId,
      );
      const prev = get().signals;
      const prevHist = get().signalHistory || [];
      set({
        latestSignal: sig,
        engineMode: sig.engine_mode === "luxalgo" ? "luxalgo" : get().engineMode,
        luxalgoAnalysis: sig.engine_mode === "luxalgo" && sig.luxalgo ? sig.luxalgo : get().luxalgoAnalysis,
        signals: sig.action?.startsWith("BUY")
          ? [sig, ...prev.filter((s) => s.id !== sig.id)].slice(0, 12)
          : prev,
        signalHistory: (sig.id != null
          ? [sig, ...prevHist.filter((s) => s.id !== sig.id)]
          : [sig, ...prevHist]
        ).slice(0, 30),
        scanning: false,
      });
      if (sig.action?.startsWith("BUY")) {
        const confirmed = isConfirmedEngineSignal(sig);
        const autoEligible = isAutoEligibleEngineSignal(sig);
        if (sig.id != null) seenFastScanSignals.add(Number(sig.id));
        if (sig.duplicate_of) {
          if (!silent) toast.info("Existing setup still active", { description: sig.cooldown_note || "Same contract — card reused." });
        } else if (!confirmed) {
          const offer = offerFromEngineSignal(sig, get().settings);
          if (offer) get().pushCallOffer(offer);
          const qs = (sig as any).quality_score ?? (sig as any).raw_score;
          const qtier = (sig as any).quality_tier || "";
          const qlabel = autoEligible
            ? ((sig as any).high_quality_advisory ? "HIGH-QUALITY AUTO-ELIGIBLE ADVISORY" : "AUTO-ELIGIBLE ADVISORY")
            : ((sig as any).high_quality_advisory ? "HIGH-QUALITY ADVISORY" : "ADVISORY");
          const autoNote = autoEligible
            ? " — quality rule met (Q > 55 and tier A or B); autonomous paper mode may take this call automatically. Failed filters remain visible."
            : " — advisory auto-entry rule not met; review filters and place manually if you accept the risk.";
          toast.info(`${qlabel} ${sig.action === "BUY_CE" ? "CALL" : "PUT"} · conf ${sig.confidence}/100${qs != null ? ` · quality ${qs}/100 ${qtier}` : ""}`, {
            description: `${sig.setup?.name || "Low-confidence setup"}${qs != null ? ` · ${(sig as any).quality_passed ?? "—"}/${(sig as any).quality_total ?? "—"} checks` : ""}${autoNote}`,
          });
        } else {
          const offer = offerFromEngineSignal(sig, get().settings);
          if (offer) get().pushCallOffer(offer);
          const manualOnly = !autoEligible;
          toast[manualOnly ? "info" : "success"](`${manualOnly ? "CONFIRMED · MANUAL-ONLY" : ""}${manualOnly ? " " : ""}${sig.action === "BUY_CE" ? "CALL" : "PUT"} signal · ${sig.confidence}/100${sig.contract?.moneyness ? ` · ${sig.contract.moneyness}` : ""}`, {
            description: manualOnly
              ? `${sig.contract?.contract_label || ""} · tier ${(sig as any).quality_tier || "—"} is excluded from auto-entry (A/B only). Place manually if you accept the risk.`
              : `${sig.contract?.contract_label} · ${sig.contract?.moneyness || "—"} · ${sig.contract?.lots} lot(s) · SL ₹${sig.contract?.stop_loss.premium}`,
          });
          try {
            if (typeof Notification !== "undefined" && Notification.permission === "granted" && (sig.confidence || 0) >= 70) {
              new Notification(`Sanyam · ${sig.action === "BUY_CE" ? "CALL" : "PUT"} ${sig.confidence}/100 ${sig.contract?.moneyness || "ATM"}`, {
                body: `${sig.contract?.contract_label} · ${sig.contract?.moneyness || "ATM"} · ${sig.contract?.lots} lot(s) · target ₹${sig.contract?.target.premium}`,
                tag: `niftysignal-${sig.contract?.contract_label}`,
              });
            }
          } catch {}
        }
      } else if (!silent) {
        toast.info("NO TRADE — engine is waiting", {
          description: (sig.no_trade_reasons || [])[0] || "No qualified setup.",
        });
      }
      await get().fetchState({ silent: true });
    } catch (e: any) {
      set({ scanning: false, error: String(e?.message || e) });
      const msg = String(e?.message || e);
      if (!(silent && /already running/i.test(msg))) {
        toast.error("Scan failed", { description: msg });
      }
    } finally {
      ws?.close();
    }
  },

  takePaper: async (id) => {
    try {
      const res = await api.takePaper(id);
      const pos = res.position || {};
      toast.success("Paper fill", {
        description: `${pos.contract || "NIFTY option"} · ${pos.lots || ""} lot(s) @ ₹${res.fill_price ?? pos.avg_price} · SL ₹${pos.sl} · TP ₹${pos.tp}`,
      });
      await get().fetchState({ silent: true });
      return true;
    } catch (e: any) {
      toast.error("Could not open paper trade", { description: String(e?.message || e) });
      return false;
    }
  },

  executeCallOffer: async (offer) => {
    if (offer.source === "engine") {
      if (!offer.signal_id) return false;
      const ok = await get().takePaper(Number(offer.signal_id));
      if (ok) get().dismissCallOffer(offer.id);
      return ok;
    }
    const res = await get().placePaperOrder({
      side: "BUY", qty: 65,
      strike: Number(offer.strike), option_type: offer.option_type,
      order_type: "MARKET",
      sl: offer.sl != null && offer.sl > 0 ? Number(offer.sl) : undefined,
      tp: offer.tp != null && offer.tp > 0 ? Number(offer.tp) : undefined,
      source: "persona",
      persona_call_id: offer.persona_id || offer.id,
      persona_ts: offer.persona_ts || "",
      persona_setup: offer.setup || "",
    });
    if (res) get().dismissCallOffer(offer.id);
    return !!res;
  },

  placePaperOrder: async (body) => {
    const personaTrade = body?.source === "persona";
    try {
      const res = await api.paperOrder(body);
      if (!personaTrade) {
        toast.success("Manual paper fill", {
          description: `${body.option_type} ${body.strike} · ${res.qty || body.qty} qty @ ₹${res.fill_price ?? "—"} · SL ₹${body.sl ?? "—"} · TP ₹${body.tp ?? "—"}`,
        });
      }
      await get().fetchState({ silent: true });
      return res;
    } catch (e: any) {
      if (!personaTrade) toast.error("Manual paper order rejected", { description: String(e?.message || e) });
      return null;
    }
  },

  dismiss: async (id) => {
    try {
      await api.dismiss(id);
      set((s) => ({
        signals: s.signals.filter((x) => x.id !== id),
        signalHistory: (s.signalHistory || []).filter((x) => x.id !== id),
        latestSignal: s.latestSignal?.id === id ? null : s.latestSignal,
      }));
      toast.info("Signal skipped", { description: "Logged to the shadow counterfactual tracker." });
    } catch (e: any) {
      toast.error("Could not dismiss signal", { description: String(e?.message || e) });
    }
  },

  closeTrade: async (id, reason = "MANUAL") => {
    try {
      const t = await api.closeTrade(id, { reason });
      const pnl = t?.realized_pnl ?? t?.closed_position?.realized_pnl;
      const closed = t?.closed_position || {};
      const charges = Number(closed.entry_charges || 0) + Number(closed.exit_charges || 0);
      const gross = pnl != null ? Number(pnl) + charges : null;
      toast.success("Paper position closed", {
        description: pnl != null
          ? `Net ₹${Number(pnl).toFixed(2)}${gross != null ? ` · Gross ₹${gross.toFixed(2)} · Charges ₹${charges.toFixed(2)}` : ""}`
          : undefined,
      });
      await get().fetchState({ silent: true });
      if (get().drawerOpen) get().fetchAnalytics();
    } catch (e: any) {
      toast.error("Close failed", { description: String(e?.message || e) });
    }
  },

  fetchPaperSession: async () => {
    try {
      const res = await api.paperSession();
      set({ paperSession: res.session || null, paperSessions: res.recent || [] });
    } catch {}
  },

  configurePaperSession: async (patch) => {
    try {
      const res = await api.configurePaperSession(patch);
      set((s) => ({
        paperSession: res.session || s.paperSession,
        settings: s.settings ? { ...s.settings, paper: res.paper } : s.settings,
      }));
      toast.success("Paper engine updated", { description: res.paper?.mode === "autonomous" ? "Autonomous paper mode is ON." : "Manual paper mode is ON." });
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Could not update paper engine", { description: String(e?.message || e) });
    }
  },

  setPaperMode: async (mode) => {
    await get().configurePaperSession({ mode });
  },

  startPaperSession: async (walletMode, startingCash) => {
    try {
      const res = await api.startPaperSession({ wallet_mode: walletMode, starting_cash: startingCash });
      const amount = Number(res.session?.starting_cash ?? startingCash);
      set({ paperSession: res.session || get().paperSession });
      toast.success(res.pending ? "Saved for the next trading session" : "Paper session wallet set", {
        description: res.pending
          ? `${walletMode === "continue" ? "Continue" : `New fund ₹${Number(startingCash).toLocaleString("en-IN")}`} — the next session will use this rule.`
          : `₹${amount.toLocaleString("en-IN")} ${walletMode === "continue" ? "continued from the previous session" : "new fund"}.`,
      });
      await get().fetchState({ silent: true });
      await get().fetchPaperSession();
    } catch (e: any) {
      toast.error("Could not set session wallet", { description: String(e?.message || e) });
    }
  },

  resetPaper: async (startingCash = 100000) => {
    try {
      await api.resetPaper(startingCash);
      seenClosedPositions.clear();
      seenOpenPositions.clear();
      toast.success("Paper account reset", { description: `Cash ₹${Number(startingCash).toLocaleString("en-IN")}` });
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Reset failed", { description: String(e?.message || e) });
    }
  },

  runPractice: async (source = "simulator", days = 10, startingCash = 100000, useAi = false) => {
    if (get().loadingPractice) return null;
    set({ loadingPractice: true });
    try {
      const result = await api.runPractice({ source, days, starting_cash: startingCash, use_ai: useAi });
      set({ practice: result, drawerOpen: true, drawerTab: "practice" });
      const m = result.metrics || {};
      toast.success(`Practice complete · ${result.sessions} sessions`, {
        description: `Net ₹${Number(m.net_pnl || 0).toLocaleString("en-IN")} · ${m.trades} trades · win ${m.win_rate ?? "—"}%`,
      });
      return result;
    } catch (e: any) {
      toast.error("Practice run failed", { description: String(e?.message || e) });
      return null;
    } finally {
      set({ loadingPractice: false });
    }
  },

  fetchPractice: async () => {
    try {
      const res = await api.practiceLatest();
      if (res?.result) set({ practice: res.result });
    } catch {}
  },

  fetchDatasets: async () => {
    if (get().loadingDatasets) return;
    set({ loadingDatasets: true });
    try {
      const res = await api.datasets();
      set({ datasets: res.datasets || [] });
    } catch (e: any) {
      toast.error("Could not load datasets", { description: String(e?.message || e) });
    } finally {
      set({ loadingDatasets: false });
    }
  },

  importDataset: async (body) => {
    set({ importingDataset: true });
    try {
      const res = await api.importDataset(body);
      toast.success("Dataset imported", { description: `${res.dataset.name} · ${res.dataset.date} · quality ${res.dataset.quality?.score ?? "—"}/100` });
      await get().fetchDatasets();
      return res.dataset;
    } catch (e: any) {
      toast.error("Dataset import failed", { description: String(e?.message || e) });
      throw e;
    } finally {
      set({ importingDataset: false });
    }
  },

  importDatasetUrl: async (body) => {
    set({ importingDataset: true });
    try {
      const res = await api.importDatasetUrl(body);
      toast.success("URL dataset imported", { description: `${res.dataset.name} · ${res.dataset.date}` });
      await get().fetchDatasets();
      return res.dataset;
    } catch (e: any) {
      toast.error("URL import failed", { description: String(e?.message || e) });
      throw e;
    } finally {
      set({ importingDataset: false });
    }
  },

  fetchUpstoxDataset: async (body) => {
    set({ importingDataset: true });
    try {
      const res = await api.fetchUpstoxDataset(body);
      toast.success("Upstox 1m dataset imported", { description: `${res.dataset.name} · ${res.dataset.date}` });
      await get().fetchDatasets();
      return res.dataset;
    } catch (e: any) {
      toast.error("Upstox import failed", { description: String(e?.message || e) });
      throw e;
    } finally {
      set({ importingDataset: false });
    }
  },

  upstoxLoginUrl: async () => {
    try {
      return await api.upstoxLoginUrl();
    } catch (e: any) {
      toast.error("Could not start Upstox login", { description: String(e?.message || e) });
      return null;
    }
  },

  testUpstox: async () => {
    try {
      return await api.testUpstox();
    } catch (e: any) {
      return { ok: false, error: String(e?.message || e) };
    }
  },

  fetchValidationLock: async () => {
    try {
      set({ validationLock: await api.validationLock() });
    } catch {}
  },

  runWalkforward: async (body) => {
    if (get().loadingValidation) return null;
    set({ loadingValidation: true });
    try {
      const result = await api.walkforward(body);
      set({ validation: result });
      toast.success(`Walk-forward: ${result.status}`, {
        description: `${result.test?.metrics?.trades || 0} test trades · net ₹${Math.round(result.test?.metrics?.net_pnl || 0).toLocaleString("en-IN")}`,
      });
      return result;
    } catch (e: any) {
      toast.error("Walk-forward failed", { description: String(e?.message || e) });
      return null;
    } finally {
      set({ loadingValidation: false });
    }
  },

  fetchChainArchive: async () => {
    try {
      const data = await api.chainArchiveStatus();
      set({ chainArchive: data });
    } catch {}
  },

  captureChain: async () => {
    try {
      const res = await api.captureChain();
      await get().fetchChainArchive();
      toast.success("Option chain captured", { description: `${res.strikes || 0} strikes · local archive` });
      return res;
    } catch (e: any) {
      toast.error("Chain capture failed", { description: String(e?.message || e) });
      return null;
    }
  },

  fetchYahooDataset: async (body) => {
    set({ importingDataset: true });
    try {
      const res = await api.fetchYahooDataset(body);
      toast.success("Yahoo 1m dataset imported", { description: `${res.dataset.name} · ${res.dataset.date}` });
      await get().fetchDatasets();
      return res.dataset;
    } catch (e: any) {
      toast.error("Yahoo import failed", { description: String(e?.message || e) });
      throw e;
    } finally {
      set({ importingDataset: false });
    }
  },

  deleteDataset: async (id) => {
    try {
      await api.deleteDataset(id);
      set({ datasets: get().datasets.filter((d) => d.id !== id) });
      toast.info("Dataset deleted");
    } catch (e: any) {
      toast.error("Delete failed", { description: String(e?.message || e) });
    }
  },

  runDatasetPractice: async (ids, constraints, startingCash, useAi = false) => {
    if (!ids.length || get().loadingPractice) return null;
    set({ loadingPractice: true });
    try {
      const result = await api.runPractice({
        dataset_ids: ids,
        starting_cash: startingCash || get().settings?.risk?.capital || 100000,
        constraints: constraints || undefined,
        use_ai: useAi,
      });
      set({ practice: result, drawerOpen: true, drawerTab: "practice" });
      const m = result.metrics || {};
      toast.success(`Dataset practice · ${result.sessions} session(s)`, {
        description: `Net ₹${Number(m.net_pnl || 0).toLocaleString("en-IN")} · ${m.trades} trades · win ${m.win_rate ?? "—"}%`,
      });
      return result;
    } catch (e: any) {
      toast.error("Dataset practice failed", { description: String(e?.message || e) });
      return null;
    } finally {
      set({ loadingPractice: false });
    }
  },

  loadDatasetChart: async (id, tf = "5m") => {
    set({ loadingReplay: true });
    try {
      const data = await api.replay("", tf, id);
      set({ replay: data, replayMode: true, replayStep: data.candles.length, drawerOpen: true, drawerTab: "replay" });
      toast.success(`Dataset chart loaded · ${data.date}`, { description: `${data.signals.length} signal(s) · ${data.source}` });
    } catch (e: any) {
      toast.error("Dataset chart failed", { description: String(e?.message || e) });
    } finally {
      set({ loadingReplay: false });
    }
  },

  resetDaily: async () => {
    try {
      const res = await api.resetDaily();
      set({ daily: res.daily });
      toast.success("Daily lock reset", { description: "New signals are allowed again. Trade within your plan." });
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Reset failed", { description: String(e?.message || e) });
    }
  },

  lockDay: async () => {
    try {
      const res = await api.lockDaily();
      set({ daily: res.daily });
      toast.success("Stopped for today", { description: "New entries are blocked until you reset the daily lock." });
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Could not lock the day", { description: String(e?.message || e) });
    }
  },

  setFastScan: async (enabled) => {
    const current = get().settings;
    if (!current) return;
    const risk: Settings["risk"] = {
      ...current.risk,
      decision_trigger: enabled ? "instant" : "candle_close",
    };
    set({ settings: { ...current, risk } });
    try {
      const saved = await api.saveSettings({ risk });
      set({ settings: saved });
      toast.success(enabled ? "Fast scan enabled" : "Fast scan disabled", {
        description: enabled
          ? `Backend re-checks the feed every ${Number(risk.decision_scan_seconds || 5)}s. Signals still use completed candles.`
          : "Using the candle-close decision cadence.",
      });
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Could not change the scan mode", { description: String(e?.message || e) });
    }
  },

  saveRisk: async (patch) => {
    const current = get().settings;
    if (!current) return;
    const risk = { ...current.risk, ...patch };
    set({ settings: { ...current, risk } });
    try {
      const saved = await api.saveSettings({ risk });
      set({ settings: saved });
      toast.success("Risk settings applied", { description: "Re-running the quant engine with new sizing." });
      await get().scan(false);
    } catch (e: any) {
      toast.error("Could not save risk settings", { description: String(e?.message || e) });
    }
  },

  applyTradePlan: async (plan) => {
    const current = get().settings;
    if (!current) return;
    const inferredProfile = activePreset(current.risk);
    const base: any = { ...current.risk };
    if (inferredProfile && !base.profile_id) base.profile_id = inferredProfile.id;
    const risk = applyTradePlanToRisk(base, plan) as Settings["risk"];
    set({ settings: { ...current, risk } });
    try {
      const saved = await api.saveSettings({ risk });
      set({ settings: saved });
      if (plan.mode === "small_target" || plan.id === "small_target") {
        toast.success(`Small-target mode ON · net +₹${plan.net_target ?? 350} / max −₹${plan.net_loss ?? 100}`, {
          description: "Charge-aware target/stop after charges and two-tick slippage. Existing positions keep their original exits.",
        });
      } else {
        toast.success(`Target plan: ${plan.name}`, {
          description: `+₹${plan.target} target / −₹${plan.stop} stop applied to all enabled strategies. Existing positions keep their original exits.`,
        });
      }
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Could not apply target plan", { description: String(e?.message || e) });
    }
  },

  setSmallTarget: async (on) => {
    const current = get().settings;
    if (!current) return;
    const base: any = { ...current.risk };
    const risk = (on
      ? applyTradePlanToRisk(base, SMALL_TARGET_PLAN)
      : { ...base, small_target_enabled: false }) as Settings["risk"];
    set({ settings: { ...current, risk } });
    try {
      const saved = await api.saveSettings({ risk });
      set({ settings: saved });
      if (on) {
        toast.success(`Small-target mode ON · net +₹${risk.small_target_net_profit ?? 350} / max −₹${risk.small_target_max_loss ?? 100}`, {
          description: "Charge-aware net target/stop, two-tick slippage, tighter spread gate and faster paper exit monitor. Existing positions keep their original exits.",
        });
      } else {
        toast.info("Small-target mode OFF", {
          description: "Returned to the active points target/stop plan. Existing positions keep their original exits.",
        });
      }
      await get().fetchState({ silent: true });
    } catch (e: any) {
      toast.error("Could not change small-target mode", { description: String(e?.message || e) });
    }
  },

  applyPreset: async (preset) => {
    const current = get().settings;
    if (!current) return;
    const baseRisk: any = { ...current.risk, ...preset.patch, profile_id: (preset as any).id, small_target_enabled: false };
    const target = Number((preset as any).patch?.scalp_target_points ?? baseRisk.scalp_target_points ?? 20);
    const stop = Number((preset as any).patch?.scalp_sl_points ?? baseRisk.scalp_sl_points ?? 12);
    const matched = TRADE_PLANS.find((p) => p.target === target && p.stop === stop);
    const planLike: TradePlan = matched || { id: "", name: "", target, stop, tagline: "" };
    const risk: Settings["risk"] = applyTradePlanToRisk(baseRisk, planLike) as Settings["risk"];
    if (!matched) (risk as any).trade_plan_id = "";
    set({ settings: { ...current, risk } });
    try {
      const saved = await api.saveSettings({ risk });
      set({ settings: saved });
      toast.success(`Profile applied: ${preset.name}`, {
        description: "Every new decision logs these exact settings. Old logs are untouched.",
      });
      await get().fetchState({ silent: true });
      await get().scan(false, true);
    } catch (e: any) {
      toast.error("Could not apply profile", { description: String(e?.message || e) });
    }
  },

  saveSettings: async (patch) => {
    try {
      const saved = await api.saveSettings(patch);
      set({
        settings: saved,
        engineMode: saved?.engine?.mode === "luxalgo" ? "luxalgo" : "sanyam",
        scenario: saved?.ui?.scenario || get().scenario,
        simTime: saved?.ui?.sim_time || "",
        autoScan: (saved?.ui?.auto_scan as any) || get().autoScan,
      });
      toast.success("Settings saved");
      return true;
    } catch (e: any) {
      toast.error("Save failed", { description: String(e?.message || e) });
      return false;
    }
  },

  setEngineMode: async (mode) => {
    if (get().engineSwitching || get().engineMode === mode) return;
    set({ engineSwitching: true });
    try {
      const res = await api.setEngineMode(mode);
      const next = res.engine_mode === "luxalgo" ? "luxalgo" : "sanyam";
      set({
        engineMode: next,
        settings: res.settings || get().settings,
        signals: [],
        signalHistory: [],
        latestSignal: null,
        callOffers: [],
        luxalgoAnalysis: null,
        error: null,
      });
      toast.success(next === "luxalgo" ? "LuxAlgo SMC mode active" : "Sanyam engine active", {
        description: next === "luxalgo"
          ? "Engine switched to standalone Smart Money Concepts. Sanyam pivot/EMA/scalp logic is paused; calls now follow LuxAlgo structure, OB, FVG, liquidity, MTF levels and premium/discount."
          : "Engine switched back to Sanyam. Original pivot/EMA/scalp profile and settings are unchanged.",
      });
      await get().fetchState({ silent: true });
      if (!get().scanning) await get().scan(false, true);
    } catch (e: any) {
      toast.error("Could not switch engine", { description: String(e?.message || e) });
    } finally {
      set({ engineSwitching: false });
    }
  },

  setMode: async (mode) => {
    const s = get().settings;
    if (!s) return;
    try {
      const saved = await api.saveSettings({ risk: { ...s.risk, mode } });
      set({ settings: saved });
      toast.info(mode === "paper" ? "Paper mode active" : "Signal-only mode active", {
        description: "No orders are ever placed by Sanyam.",
      });
    } catch (e: any) {
      toast.error("Mode change failed", { description: String(e?.message || e) });
    }
  },

  runPersona: async () => {
    if (get().personaLoading) return;
    set({ personaLoading: true });
    try {
      const prevPersona: any = get().persona;
      const st = await api.personaRun();
      set({ persona: st });
      const prevIds = new Set<string>((prevPersona?.history || []).map((h: any) => String(h?.id || "")));
      const hist: any[] = Array.isArray((st as any)?.history) ? (st as any).history : [];
      if (prevIds.size === 0) {
        hist.forEach((h: any) => { if (h?.id) seenPersonaCallIds.add(String(h.id)); });
      } else {
        for (const h of hist) {
          const hid = String(h?.id || "");
          if (!hid || prevIds.has(hid) || seenPersonaCallIds.has(hid)) continue;
          seenPersonaCallIds.add(hid);
          // Persona trade-call notifications are intentionally disabled.
        }
      }
      // Persona toast notifications intentionally disabled.
    } catch {
      // Persona toast notifications intentionally disabled.
    } finally {
      set({ personaLoading: false });
    }
  },

  testAI: async (role, cfg) => {
    try {
      return await api.testAI({ role, config: cfg });
    } catch (e: any) {
      return { ok: false, error: String(e?.message || e), diagnostic: "Request failed before reaching the provider." };
    }
  },

  listModels: async (role, cfg) => {
    try {
      return await api.listModels({ role, config: cfg });
    } catch (e: any) {
      toast.error("Could not load models", { description: String(e?.message || e) });
      return null;
    }
  },

  fetchProviders: async () => {
    try {
      const data = await api.providers();
      set({ providers: data.providers || {} });
    } catch {}
  },

  fetchAnalytics: async (refresh = false) => {
    if (get().loadingAnalytics) return;
    set({ loadingAnalytics: true });
    try {
      const data = await api.analytics(refresh);
      set({ analytics: data });
    } catch (e: any) {
      toast.error("Analytics unavailable", { description: String(e?.message || e) });
    } finally {
      set({ loadingAnalytics: false });
    }
  },

  refreshBacktest: async () => {
    set({ loadingAnalytics: true });
    try {
      await api.backtestRefresh(20);
      const data = await api.analytics(true);
      set({ analytics: data });
      toast.success("Backtest refreshed", { description: "20 deterministic sessions re-evaluated." });
    } catch (e: any) {
      toast.error("Backtest failed", { description: String(e?.message || e) });
    } finally {
      set({ loadingAnalytics: false });
    }
  },

  loadReplay: async (date, tf = "5m") => {
    set({ loadingReplay: true });
    try {
      const data = await api.replay(date, tf);
      set({ replay: data, replayMode: true, replayStep: data.candles.length, drawerOpen: true, drawerTab: "replay" });
      toast.success(`Replay loaded · ${data.date}`, { description: `${data.signals.length} signal(s) · ${data.scenario} session` });
    } catch (e: any) {
      toast.error("Replay failed", { description: String(e?.message || e) });
    } finally {
      set({ loadingReplay: false });
    }
  },

  setReplayStep: (n) => set({ replayStep: n }),
  setReplayMode: (on) => set({ replayMode: on, replayStep: on ? get().replay?.candles.length || 9999 : 9999 }),

  setChartTf: (tf) => {
    set({ chartTf: tf });
    try { window.localStorage.setItem("sanyam.chartTf", tf); } catch {}
  },
  setPivotRef: (ref) => {
    set({ pivotRef: ref });
    get().fetchState({ silent: true });
  },
  setOverlay: (o) => set({ overlay: o }),
  toggle: (k) => set((s) => ({ [k]: !s[k] } as any)),
  setAutoScan: (v) => {
    set({ autoScan: v });
    try {
      if (v !== "off" && typeof Notification !== "undefined" && Notification.permission === "default") {
        Notification.requestPermission().catch(() => {});
      }
    } catch {}
    if (v !== "off" && get().settings?.ui.sound_alerts) {
      toast.info(`Auto-scan ${v} armed`, { description: "High-confidence setups trigger a sound + toast." });
    }
  },
  setScenario: (v) => {
    set({ scenario: v });
    api.saveSettings({ ui: { scenario: v } }).catch(() => {});
    get().fetchState({ silent: true });
  },
  setSimTime: (v) => {
    set({ simTime: v });
    get().fetchState({ silent: true });
  },
  setSettingsOpen: (v) => set({ settingsOpen: v }),
  setGuideOpen: (v) => set({ guideOpen: v }),
  setSettingsTab: (tab) => set({ settingsTab: tab }),
  openSettingsTab: (tab) => set({ settingsTab: tab, settingsOpen: true }),
  setRiskOpen: (v) => set({ riskOpen: v }),
  setView: (v) => set({ view: v }),

  setDecisionMode: async (mode) => {
    await get().setDecisionCadence(mode === "1m" ? 1 : 5, mode === "hybrid");
  },

  setDecisionCadence: async (minutes, confirm1m) => {
    const current = get().settings;
    if (!current) return;
    const mins = Math.max(1, Math.min(15, Math.round(Number(minutes) || 5)));
    const mode = mins === 5 && !confirm1m ? "5m" : mins === 1 && !confirm1m ? "1m" : confirm1m ? "hybrid" : "custom";
    const auto = `${mins}m` as AutoScan;
    const risk = {
      ...current.risk,
      decision_mode: mode,
      decision_minutes: mins,
      entry_confirmation: confirm1m ? "1m" : "none",
    };
    const ui = { ...current.ui, auto_scan: auto };
    try {
      const saved = await api.saveSettings({ risk, ui });
      set({ settings: saved, autoScan: auto });
      toast.success(`Decision engine: ${confirm1m ? `${mins}m + 1m confirmation` : `${mins}m`}`, {
        description: `Live auto-scan set to ${mins} minute(s).`,
      });
    } catch (e: any) {
      toast.error("Could not change decision engine", { description: String(e?.message || e) });
    }
  },
  setDrawer: (open, tab) => {
    set({ drawerOpen: open, drawerTab: tab || get().drawerTab });
    if (open && !get().analytics) get().fetchAnalytics();
    if (open && (tab || get().drawerTab) === "practice" && !get().practice) get().fetchPractice();
    if (open && (tab || get().drawerTab) === "data") get().fetchDatasets();
  },

  applyLiveTick: (tick) => {
    if (!tick || tick.event !== "tick") return;
    const s = get();
    const snap = s.snapshot;
    if (!snap) return;
    const meta = {
      ...snap.meta,
      feed_v3: tick.feed_v3 || snap.meta.feed_v3,
      feed_health: tick.feed_health || snap.meta.feed_health,
    };
    let candles = snap.candles;
    if (tick.candles && Date.now() - lastLiveCandleAt > 4000) {
      candles = tick.candles;
      lastLiveCandleAt = Date.now();
    }
    set({
      liveConnected: true,
      snapshot: {
        ...snap,
        spot: tick.spot || snap.spot,
        session: tick.session || snap.session,
        meta,
        candles,
      },
    });
  },

  pushCallAlert: (alert) => {
    set({ callAlert: { ...alert, id: Math.random().toString(36).slice(2, 12), at: Date.now() } });
  },

  clearCallAlert: () => set({ callAlert: null }),

  pushCallOffer: (offer) => {
    const id = offer.id || `${offer.source}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    set((s) => {
      if (s.callOffers.some((o) => o.id === id)) return s;
      return { callOffers: [...s.callOffers, { ...offer, id, at: Date.now() }].slice(-4) };
    });
  },

  dismissCallOffer: (id) => set((s) => ({ callOffers: s.callOffers.filter((o) => o.id !== id) })),

  beep: (kind = "up") => {
    try {
      const Ctx = window.AudioContext || (window as any).webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = kind === "up" ? 880 : 440;
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.09, ctx.currentTime + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.25);
      osc.connect(gain).connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.28);
    } catch {}
  },
}));
