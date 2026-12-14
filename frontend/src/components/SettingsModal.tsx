"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, Check, ChevronDown, Cpu, Database, FlaskConical, KeyRound, Loader2,
  PlugZap, RefreshCw, Save, Settings2, ShieldCheck, X, XCircle, Zap,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import type { AiRole } from "@/lib/types";
import { Chip, Hint, SectionTitle, Spinner, Tip } from "./ui/Bits";

const EXIT_HELP: Record<string, string> = {
  profit_lock_trigger_pct: "Arm the profit ratchet only after the trade has earned this much (percentage of premium).",
  profit_lock_giveback_pct: "Once armed, exit after giving back this share of the peak gain. The floor never falls below entry.",
  momentum_min_profit_pct: "Only allow a momentum exit when the trade already has at least this much open profit.",
};

const BROKERS = [
  { value: "none", label: "None (no broker feed)" },
  { value: "zerodha", label: "Zerodha Kite (read-only)" },
  { value: "dhan", label: "Dhan (read-only)" },
  { value: "upstox", label: "Upstox (read-only)" },
  { value: "angelone", label: "Angel One (read-only)" },
];

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v));
}

type ModelOption = { id: string; name?: string; canonical_id?: string | null };

function isReasoningModel(id: string): boolean {
  return /deepseek-v4\.1-flash|deepseek-reasoner|deepseek-r1|reasoner/i.test(id || "");
}

export default function SettingsModal() {
  const { settingsOpen, setSettingsOpen, settings, providers, testAI, listModels, saveSettings, fetchState, snapshot, resetDaily, upstoxLoginUrl, testUpstox, chainArchive, fetchChainArchive, captureChain, pushCallAlert } = useStore();
  const [tab, setTab] = useState<"strategy" | "ai" | "data" | "sim">("strategy");
  const [draft, setDraft] = useState<any>(null);
  const [testing, setTesting] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, any>>({});
  const [saving, setSaving] = useState(false);
  const [dynamicModels, setDynamicModels] = useState<Record<string, ModelOption[]>>({});
  const [loadingModels, setLoadingModels] = useState<string | null>(null);
  const [upstoxTesting, setUpstoxTesting] = useState(false);
  const [upstoxConnecting, setUpstoxConnecting] = useState(false);
  const [upstoxResult, setUpstoxResult] = useState<any>(null);
  const [capturingChain, setCapturingChain] = useState(false);
  const draftInitialized = useRef(false);

  // Initialise once per open. The app polls /api/state every few seconds; do not
  // overwrite a half-typed API key or provider selection on every poll.
  useEffect(() => {
    if (settingsOpen && settings && !draftInitialized.current) {
      setDraft(clone(settings));
      draftInitialized.current = true;
    }
    if (!settingsOpen) draftInitialized.current = false;
  }, [settingsOpen, settings]);

  useEffect(() => {
    if (settingsOpen && tab === "data") fetchChainArchive();
  }, [settingsOpen, tab, fetchChainArchive]);

  if (!settingsOpen || !draft) return null;


  function patchRole(role: "fast" | "deep", patch: Partial<AiRole>) {
    setDraft((d: any) => ({ ...d, ai: { ...d.ai, [role]: { ...d.ai[role], ...patch } } }));
  }

  function onProvider(role: "fast" | "deep", provider: string) {
    const info: any = providers[provider];
    const current = draft.ai?.[role] || {};
    const same = current.provider === provider;
    patchRole(role, {
      provider,
      base_url: same ? (current.base_url || info?.base_url || "") : (info?.base_url || ""),
      model: same ? (current.model || info?.models?.[0] || "") : (info?.models?.[0] || ""),
      api_key: same ? (current.api_key || "") : "",
    });
    setResults((r) => ({ ...r, [role]: null }));
    setDynamicModels((m) => ({ ...m, [role]: [] }));
  }

  async function loadModels(role: "fast" | "deep") {
    setLoadingModels(role);
    const res = await listModels(role, draft.ai[role]);
    setLoadingModels(null);
    const items: ModelOption[] = Array.isArray(res?.items) && res.items.length
      ? res.items
      : (res?.models || []).map((id: string) => ({ id, name: id }));
    if (items.length) {
      const current = String(draft.ai[role].model || "");
      setDynamicModels((m) => ({ ...m, [role]: items }));
      if (!items.some((x) => x.id === current)) {
        const near = items.find((x) => current && (x.id.startsWith(current) || current.startsWith(x.id)));
        const chosen = near?.id || items[0].id;
        patchRole(role, {
          model: chosen,
          ...(isReasoningModel(chosen) ? { max_tokens: Math.max(Number(draft.ai[role].max_tokens) || 0, 5000) } : {}),
        });
      }
    }
  }

  async function runTest(role: "fast" | "deep") {
    setTesting(role);
    const res = await testAI(role, draft.ai[role]);
    setResults((r) => ({ ...r, [role]: res }));
    setTesting(null);
  }

  async function connectUpstox() {
    setUpstoxConnecting(true);
    try {
      await saveSettings({ broker: draft.broker });
      const res = await upstoxLoginUrl();
      if (res?.url) window.open(res.url, "_blank", "noopener,noreferrer");
      else setUpstoxResult({ ok: false, error: "Could not get Upstox login URL. Fill API key, secret and redirect URI first." });
    } catch (e: any) {
      setUpstoxResult({ ok: false, error: String(e?.message || e) });
    } finally {
      setUpstoxConnecting(false);
    }
  }

  async function checkUpstox() {
    setUpstoxTesting(true);
    const res = await testUpstox();
    setUpstoxResult(res);
    setUpstoxTesting(false);
  }

  async function captureNow() {
    setCapturingChain(true);
    await captureChain();
    setCapturingChain(false);
  }

  async function refreshBrokerStatus() {
    await fetchState({ silent: true });
    const latest = useStore.getState().settings;
    if (latest) setDraft(clone(latest));
    setUpstoxResult({ ok: true, note: "Settings refreshed from the local store." });
  }

  async function save() {
    setSaving(true);
    const ok = await saveSettings({
      risk: draft.risk,
      ai: draft.ai,
      broker: draft.broker,
      ui: draft.ui,
    });
    setSaving(false);
    if (ok) {
      setSettingsOpen(false);
      fetchState({ silent: true });
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center bg-black/70 backdrop-blur-sm p-4 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setSettingsOpen(false); }}>
      <div className="w-full max-w-[860px] rounded-xl border border-[var(--color-line2)] bg-[#111114] shadow-2xl animate-in">
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-line)]">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-md bg-[#1e1e24] border border-[var(--color-line)] flex items-center justify-center"><Settings2 size={15} className="text-[var(--color-gold)]" /></div>
            <div>
              <div className="display text-[22px] leading-none">Settings</div>
              <div className="text-[10.5px] text-[var(--color-dim)] mt-1">Strategy, risk, AI, data and alerts — grouped by how you use them.</div>
            </div>
          </div>
          <Tip text="Close without saving. Unsaved changes are discarded." side="left">
            <button className="btn btn-ghost !p-1.5" onClick={() => setSettingsOpen(false)} aria-label="Close settings"><X size={16} /></button>
          </Tip>
        </div>

        <div className="flex items-center gap-1 px-4 pt-2 border-b border-[var(--color-line)]">
          {[
            { id: "strategy", label: "Strategy & Risk", icon: <ShieldCheck size={12} />, tip: "Profiles, decision cadence, position sizing, risk gates and exit policy." },
            { id: "ai", label: "AI Providers", icon: <Cpu size={12} />, tip: "Optional AI audit models. AI can confirm, downgrade or veto — never invent prices." },
            { id: "data", label: "Data & Broker", icon: <Database size={12} />, tip: "Upstox connection, token status and option-chain archive." },
            { id: "sim", label: "Simulator & Alerts", icon: <FlaskConical size={12} />, tip: "Sound alerts, scan cadence and paper-only simulator controls." },
          ].map((t) => (
            <Tip key={t.id} text={t.tip} side="bottom">
            <button onClick={() => setTab(t.id as any)} className={clsx("px-3 py-2 text-[11.5px] font-semibold flex items-center gap-1.5 border-b-2", tab === t.id ? "text-[var(--color-fg)] border-[var(--color-gold)]" : "text-[var(--color-dim)] border-transparent")}>
              {t.icon}{t.label}
            </button>
            </Tip>
          ))}
        </div>

        <div className="p-4 max-h-[calc(100vh-220px)] overflow-y-auto">
          {tab === "strategy" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-[12px] font-semibold">One-tap strategy profile</div>
                    <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[560px] leading-relaxed">
                      Balanced requires 8/12 independent confluence checks. Max-profit adds a 10% stop and 25% target; it is research-tuned on a small sample.
                    </p>
                  </div>
                  <Chip tone="info">PAPER ONLY</Chip>
                </div>
                <div className="grid grid-cols-3 gap-1.5 mt-2">
                  {[
                    { id: "baseline", label: "Baseline", patch: { context_mode: false, min_confluence: 6, sl_pct: 12, target_pct: 20 } },
                    { id: "balanced", label: "Balanced", patch: { context_mode: true, min_confluence: 8, sl_pct: 12, target_pct: 20, sentiment_gate: true } },
                    { id: "max", label: "Max-profit", patch: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 25, sentiment_gate: true } },
                  ].map((p) => (
                    <button key={p.id} className="rounded-md border border-[var(--color-line)] bg-[#17171b] hover:border-[#7a3a1f] px-2 py-2 text-[11px] font-semibold text-[var(--color-muted)] hover:text-white" onClick={() => setDraft({ ...draft, risk: { ...draft.risk, ...p.patch } })}>
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-[12px] font-semibold">Decision engine · global</div>
                    <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[600px] leading-relaxed">
                      Decision timeframe for replays and backtests. 5m is the reliable default. Live calls use the Live trigger below: Instant re-evaluates every few seconds, while Candle close waits for this cadence.
                    </p>
                  </div>
                  <Chip tone="info">GLOBAL</Chip>
                </div>
                <div className="grid grid-cols-3 gap-1.5 mt-2">
                  {[
                    { id: "5m", label: "5m signal", detail: "72 decisions/day", auto: "5m" },
                    { id: "1m", label: "1m signal", detail: "375 decisions/day", auto: "1m" },
                    { id: "hybrid", label: "5m + 1m confirm", detail: "5m signal, 1m confirmation, next-minute fill", auto: "5m" },
                  ].map((m) => (
                    <button
                      key={m.id}
                      className={clsx(
                        "rounded-md border px-2 py-2 text-left transition",
                        (draft.risk?.decision_mode || "5m") === m.id
                          ? "border-[#7a3a1f] bg-[#12251a] text-white"
                          : "border-[var(--color-line)] bg-[#17171b] text-[var(--color-muted)] hover:border-[#7a3a1f] hover:text-white",
                      )}
                      onClick={() => setDraft({
                        ...draft,
                        risk: {
                          ...draft.risk,
                          decision_mode: m.id,
                          decision_minutes: m.id === "1m" ? 1 : 5,
                          entry_confirmation: m.id === "hybrid" ? "1m" : "none",
                        },
                        ui: { ...draft.ui, auto_scan: m.auto },
                      })}
                    >
                      <div className="text-[11px] font-bold">{m.label}</div>
                      <div className="text-[10.5px] opacity-80 mt-0.5">{m.detail}</div>
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                  <span className="text-[10.5px] text-[var(--color-muted)]">Custom cadence</span>
                  <input
                    type="number" min={1} max={15}
                    className="input num !w-[58px] !py-1 !text-[11px]"
                    value={draft.risk?.decision_minutes || 5}
                    onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, decision_minutes: Number(e.target.value), decision_mode: "custom" } })}
                  />
                  <span className="text-[10.5px] text-[var(--color-dim)]">minutes</span>
                  <label className="flex items-center gap-1 text-[10.5px] text-[var(--color-muted)]">
                    <input type="checkbox" checked={draft.risk?.entry_confirmation === "1m"} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, entry_confirmation: e.target.checked ? "1m" : "none", decision_mode: e.target.checked ? "hybrid" : "custom" } })} className="accent-[#22c55e]" />
                    1m confirm
                  </label>
                  <button className="btn !py-1 !text-[10.5px]" onClick={() => {
                    const mins = Math.max(1, Math.min(15, Number(draft.risk?.decision_minutes) || 5));
                    const confirm = draft.risk?.entry_confirmation === "1m";
                    const mode = mins === 5 && !confirm ? "5m" : mins === 1 && !confirm ? "1m" : confirm ? "hybrid" : "custom";
                    setDraft({ ...draft, risk: { ...draft.risk, decision_mode: mode, decision_minutes: mins, entry_confirmation: confirm ? "1m" : "none" }, ui: { ...draft.ui, auto_scan: `${mins}m` } });
                  }}>Apply custom</button>
                  <span className="text-[10.5px] text-[var(--color-dim)]">Decision timeframe.</span>
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap rounded-md border border-[#5a3a22] bg-[#1a1712] p-2">
                  <span className="text-[10.5px] font-semibold text-[var(--color-muted)]">Live trigger</span>
                  <select
                    className="select !w-auto !py-1 !text-[10.5px]"
                    value={draft.risk?.decision_trigger || "instant"}
                    onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, decision_trigger: e.target.value as any } })}
                  >
                    <option value="instant">Instant (live)</option>
                    <option value="candle_close">Candle close</option>
                  </select>
                  <span className="text-[10.5px] text-[var(--color-muted)]">every</span>
                  <input
                    type="number" min={2} max={60}
                    className="input num !w-[58px] !py-1 !text-[11px]"
                    value={draft.risk?.decision_scan_seconds || 5}
                    disabled={(draft.risk?.decision_trigger || "instant") !== "instant"}
                    onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, decision_scan_seconds: Math.max(2, Math.min(60, Number(e.target.value) || 5)) } })}
                  />
                  <span className="text-[10.5px] text-[var(--color-dim)]">seconds</span>
                  <span className="text-[10.5px] text-[var(--color-dim)]">
                    Instant evaluates the live feed as it forms; a call must repeat on two consecutive checks before it is saved or auto-traded.
                  </span>
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Position sizing, loss caps, confidence gates and behavioural tail guards." right={<span className="text-[10.5px] text-[var(--color-dim)]">sizing and gates</span>}>Risk engine</SectionTitle>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  {[
                    ["capital", "Capital", "₹", 5000, "Total paper capital used for position sizing."],
                    ["budget", "Per-trade budget", "₹", 5000, "Maximum option premium deployed in one trade."],
                    ["max_loss_per_trade", "Max loss / trade", "₹", 500, "Net rupee risk allowed on a single trade."],
                    ["daily_max_loss", "Daily max loss", "₹", 500, "Stop new entries after this much realised loss in a day."],
                    ["target_pct", "Net target", "%", 1, "Default target as a percentage of the option premium, after charges."],
                    ["sl_pct", "Stop loss", "%", 1, "Default stop as a percentage of premium. The ATR stop may widen it."],
                    ["min_confidence", "Min confidence", "/100", 1, "Minimum engine score required before a setup can become a call."],
                    ["min_confluence", "Min confluence", "/12", 1, "How many of the 12 independent confluence checks must pass."],
                    ["max_lots", "Max lots", "", 1, "Hard cap on lots per trade, regardless of budget."],
                    ["min_premium", "Min premium", "₹", 5, "Skip very cheap options where spreads and charges dominate."],
                    ["max_spread_pct", "Max spread", "%", 0.1, "Reject a contract when its bid/ask spread is wider than this."],
                    ["proximity_points", "Level band", "pts", 5, "How close spot must be to a pivot to count as 'at the level'."],
                    ["max_trades_per_day", "Max trades / day", "", 1, "Behavioural tail guard: stop new entries after this many closed trades today."],
                    ["max_consecutive_losses", "Max loss streak", "", 1, "Behavioural tail guard: pause new entries after this many losses in a row."],
                    ["max_open_positions", "Max open positions", "", 1, "Maximum simultaneous paper positions. Each new entry is evaluated independently by the same engine and monitored independently."],
                  ].map(([key, label, suffix, step, desc]: any) => (
                    <label key={key} className="block">
                      <span className="label flex items-center gap-1">
                        <span>{label}{suffix && <span className="text-[var(--color-dim)] normal-case"> {suffix}</span>}</span>
                        <Hint text={desc} />
                      </span>
                      <input className="input num mt-1 !py-1.5 !text-[11px]" type="number" step={step} title={desc} value={draft.risk?.[key] ?? 0} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, [key]: Number(e.target.value) } })} />
                    </label>
                  ))}
                </div>
                <p className="text-[10.5px] text-[var(--color-dim)] mt-1.5">
                  Behavioural guards: new entries stop after the daily trade cap, the consecutive-loss cap, or when you press <b>Stop for today</b>. Existing positions keep their stop/target.
                </p>
                <div className="mt-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                  <div className="flex items-start justify-between gap-3 flex-wrap">
                    <div>
                      <div className="text-[11px] font-semibold flex items-center gap-1.5">Reward / risk target <Hint text="Sets the net profit target from the rupee risk. Off uses the default percentage target. The target is still capped by the next pivot or fair move." /></div>
                      <p className="text-[10.5px] text-[var(--color-dim)] mt-0.5">Off uses the % target. 1:1 is conservative; 1:2 is the video's rule; 1:3 is more ambitious. The 1:2 test on five Upstox sessions made less than the default target, so it is optional — not the default.</p>
                    </div>
                    <div className="flex items-center rounded-lg border border-[var(--color-line)] bg-[#111114] p-0.5">
                      {[0, 1, 2, 3].map((v) => (
                        <button
                          key={v}
                          className={clsx("rounded-md px-2.5 py-1 text-[10.5px] font-semibold", Number(draft.risk?.rr_ratio || 0) === v ? "bg-[#ff6b2c] text-[#08080a]" : "text-[var(--color-muted)] hover:text-[var(--color-fg)]")}
                          title={v === 0 ? "Use the default percentage target." : `Target net reward = ${v}× the net risk.`}
                          onClick={() => setDraft({ ...draft, risk: { ...draft.risk, rr_ratio: v } })}
                        >
                          {v === 0 ? "Off" : `1:${v}`}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="mt-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-[11px] font-semibold">Profit-protection exits</div>
                      <p className="text-[10.5px] text-[var(--color-dim)] mt-0.5">After the trade earns the arm trigger, exit when it gives back this share of the peak gain. Momentum exit closes when short-term flow flips hard against the position while it still has a buffer. The hard stop and target stay active.</p>
                    </div>
                    <ToggleRow
                      label={Number(draft.risk?.profit_lock_trigger_pct) > 0 ? "ON" : "OFF"}
                      checked={Number(draft.risk?.profit_lock_trigger_pct) > 0}
                      onChange={(v) => setDraft({ ...draft, risk: { ...draft.risk, profit_lock_trigger_pct: v ? (Number(draft.risk?.profit_lock_trigger_pct) || 10) : 0, profit_lock_giveback_pct: v ? (Number(draft.risk?.profit_lock_giveback_pct) || 30) : 0 } })}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 mt-2">
                    {[
                      ["profit_lock_trigger_pct", "Arm after gain", "%"],
                      ["profit_lock_giveback_pct", "Give back", "% of gain"],
                      ["momentum_min_profit_pct", "Momentum exit after", "% gain"],
                    ].map(([key, label, suffix]: any) => (
                      <label key={key} className="block">
                        <span className="label flex items-center gap-1">
                          <span>{label}<span className="text-[var(--color-dim)] normal-case"> {suffix}</span></span>
                          <Hint text={EXIT_HELP[key] || "Exit-engine parameter."} />
                        </span>
                        <input className="input num mt-1 !py-1.5 !text-[11px]" type="number" min={0} step={1} title={EXIT_HELP[key]} value={draft.risk?.[key] ?? 0} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, [key]: Number(e.target.value) } })} />
                      </label>
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center gap-4 mt-2">
                    <ToggleRow label="Momentum exit" checked={!!draft.risk?.momentum_exit} onChange={(v) => setDraft({ ...draft, risk: { ...draft.risk, momentum_exit: v } })} />
                    <label className="flex items-center gap-1.5 text-[10.5px] text-[var(--color-muted)]">
                      Flip on
                      <select className="input !w-[58px] !py-1 !text-[10.5px]" title="Timeframe used for the completed-candle momentum flip. 1m is noisier; 5m is slower." value={draft.risk?.momentum_minutes ?? 1} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, momentum_minutes: Number(e.target.value) } })}>
                        <option value={1}>1m</option>
                        <option value={3}>3m</option>
                        <option value={5}>5m</option>
                        <option value={15}>15m</option>
                      </select>
                    </label>
                    <label className="flex items-center gap-1.5 text-[10.5px] text-[var(--color-muted)]">
                      Score gate
                      <input className="input num !w-[54px] !py-1 !text-[10.5px]" type="number" min={0} max={1} step={0.01} title="Minimum strength of the opposing momentum score. Higher = fewer, stronger reversal exits." value={draft.risk?.momentum_score_min ?? 0.1} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, momentum_score_min: Number(e.target.value) } })} />
                    </label>
                    <label className="flex items-center gap-1.5 text-[10.5px] text-[var(--color-muted)]">
                      Live exit check
                      <input className="input num !w-[54px] !py-1 !text-[10.5px]" type="number" min={5} max={60} step={1} title="How often the live paper monitor checks protective exits. 5–60 seconds. Historical replay checks once per completed 1m bar." value={draft.risk?.exit_monitor_seconds ?? 10} onChange={(e) => setDraft({ ...draft, risk: { ...draft.risk, exit_monitor_seconds: Number(e.target.value) } })} />
                      s
                    </label>
                  </div>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {[
                      ["Off", { profit_lock_trigger_pct: 0, profit_lock_giveback_pct: 0, momentum_exit: false }],
                      ["Protect", { profit_lock_trigger_pct: 20, profit_lock_giveback_pct: 50, momentum_exit: false }],
                      ["Balanced", { profit_lock_trigger_pct: 20, profit_lock_giveback_pct: 50, momentum_exit: true, momentum_min_profit_pct: 8, momentum_score_min: 0.10, momentum_minutes: 3 }],
                      ["Tight", { profit_lock_trigger_pct: 10, profit_lock_giveback_pct: 30, momentum_exit: true, momentum_min_profit_pct: 5, momentum_score_min: 0.12, momentum_minutes: 1 }],
                    ].map(([name, patch]: any) => (
                      <button key={name} className="btn !py-1 !text-[10.5px]" onClick={() => setDraft({ ...draft, risk: { ...draft.risk, ...patch } })}>{name}</button>
                    ))}
                    <span className="w-px h-5 bg-[var(--color-line)]" />
                    <button className="btn !py-1 !text-[10.5px]" onClick={() => pushCallAlert({
                      kind: "BUY", side: "CALL", title: "BUY CALL", contract: "NIFTY 26100 CE · preview",
                      entry: 124.5, sl: 112.05, tp: 155.6, confidence: 78,
                      note: "2 lot(s) · 130 qty · risk ₹1,619 · preview only",
                    })}>Test BUY</button>
                    <button className="btn !py-1 !text-[10.5px]" onClick={() => pushCallAlert({
                      kind: "SELL", side: "EXIT", title: "POSITION CLOSED", contract: "NIFTY 26100 CE · preview",
                      entry: 124.5, ltp: 149.8, pnl: 3221.4, reason: "TARGET",
                      note: "Exit ₹149.80 · 130 qty · preview only",
                    })}>Test SELL</button>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-4 mt-3">
                  <ToggleRow label="MTF confluence gate" checked={!!draft.risk?.context_mode} onChange={(v) => setDraft({ ...draft, risk: { ...draft.risk, context_mode: v } })} />
                  <ToggleRow label="Sentiment veto" checked={!!draft.risk?.sentiment_gate} onChange={(v) => setDraft({ ...draft, risk: { ...draft.risk, sentiment_gate: v } })} />
                  <ToggleRow label="Allow opening-range entries" checked={!!draft.risk?.allow_opening_range} onChange={(v) => setDraft({ ...draft, risk: { ...draft.risk, allow_opening_range: v } })} />
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="How often the terminal refreshes the call automatically.">Automation</SectionTitle>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="label">Auto-refresh calls</label>
                    <select className="select mt-1" value={draft.ui?.auto_scan || "5m"} onChange={(e) => setDraft({ ...draft, ui: { ...draft.ui, auto_scan: e.target.value } })}>
                      <option value="off">Off</option>
                      <option value="1m">Every minute</option>
                      <option value="2m">Every 2 minutes</option>
                      <option value="3m">Every 3 minutes</option>
                      <option value="4m">Every 4 minutes</option>
                      <option value="5m">Every 5 minutes</option>
                      <option value="6m">Every 6 minutes</option>
                      <option value="7m">Every 7 minutes</option>
                      <option value="10m">Every 10 minutes</option>
                      <option value="15m">Every 15 minutes</option>
                    </select>
                  </div>
                  <div className="flex items-end gap-2">
                    <button className="btn !py-1.5 !text-[11px]" onClick={resetDaily}>Reset daily lock</button>
                    <span className="text-[10.5px] text-[var(--color-dim)]">Paper risk only</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {tab === "ai" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-[12px] font-semibold flex items-center gap-1.5"><ShieldCheck size={12} className="text-[var(--color-up)]" /> Two-model architecture</div>
                    <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[600px] leading-relaxed">
                      Assign a fast/cheap model to scanner + news classification and a deep model to the quant/OI auditor. The deterministic engine owns every number; the AI can only confirm, downgrade, veto, or flag risk. Ungrounded numerals are discarded automatically.
                    </p>
                  </div>
                  <div className="flex flex-col gap-1.5 items-end">
                    <ToggleRow label="AI layer" checked={!!draft.ai.enabled} onChange={(v) => setDraft({ ...draft, ai: { ...draft.ai, enabled: v } })} />
                    <ToggleRow label="Fallback to other model" checked={!!draft.ai.fallback_to_fast} onChange={(v) => setDraft({ ...draft.ai, ai: { ...draft.ai, fallback_to_fast: v } })} />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <RoleCard role="fast" title="Fast model · scanner & news" icon={<Zap size={12} />} cfg={draft.ai.fast} providers={providers}
                  modelOptions={dynamicModels.fast} loadingModels={loadingModels === "fast"} onLoadModels={() => loadModels("fast")}
                  onChange={(p) => patchRole("fast", p)} onProvider={(p) => onProvider("fast", p)}
                  onTest={() => runTest("fast")} testing={testing === "fast"} result={results.fast} />
                <RoleCard role="deep" title="Deep model · quant & risk debate" icon={<Cpu size={12} />} cfg={draft.ai.deep} providers={providers}
                  modelOptions={dynamicModels.deep} loadingModels={loadingModels === "deep"} onLoadModels={() => loadModels("deep")}
                  onChange={(p) => patchRole("deep", p)} onProvider={(p) => onProvider("deep", p)}
                  onTest={() => runTest("deep")} testing={testing === "deep"} result={results.deep} />
              </div>

              <div className="rounded-lg border border-[#4a3418]/60 bg-[#1a1712] p-2.5 text-[11px] text-[#ffb27a] leading-relaxed">
                <b>OpenCode Go / custom gateways:</b> choose <b>OpenAI-Compatible</b>, enter the base URL ending in <span className="num">/v1</span>, paste the gateway key, and type the exact model ID (e.g. <span className="num">deepseek-v4.1-flash</span>). Works with OpenRouter, Groq, Together, DeepSeek, Ollama and vLLM.
              </div>
            </div>
          )}

          {tab === "data" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-center gap-1.5 text-[12px] font-semibold"><Database size={12} className="text-[var(--color-info)]" /> Option-chain data policy</div>
                <p className="text-[11px] text-[var(--color-dim)] mt-1 leading-relaxed">
                  Signals require a verified NSE Nifty option chain for OI walls, PCR and max pain. If NSE is unreachable, the app falls back to the <b>full deterministic simulator</b> rather than mixing a real spot with synthetic OI. Feed health is always visible and stale data suppresses live buy signals after 15 seconds.
                </p>
                <div className="mt-2 flex items-center gap-2 text-[10.5px] flex-wrap">
                  <Chip tone={(snapshot?.meta.feed_health?.ok && !snapshot?.meta.simulated) ? "up" : "warn"}>{snapshot?.meta.feed_health?.feed_label || "—"}</Chip>
                  <span className="text-[var(--color-dim)]">{snapshot?.meta.source_label}</span>
                </div>
                {snapshot?.meta.simulated && (
                  <div className="mt-2 rounded-md border border-[#4a3418]/60 bg-[#1a1712] p-2 text-[10.5px] text-[#ffb27a] leading-relaxed">
                    The server is currently forced into simulator mode. After saving an Upstox token, restart with <b className="num">NIFTY_SIM=0</b> to use live Upstox data.
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Read-only market data. Sanyam never sends a broker order." right={<Chip tone="warn">READ ONLY</Chip>}>Upstox market data</SectionTitle>
                <p className="text-[11px] text-[var(--color-dim)] leading-relaxed">
                  Upstox is used for real Nifty/India VIX 1-minute candles and the real option chain. It is never used to place orders. Tokens expire at 3:30 AM IST; reconnect or paste a fresh token every trading day.
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2 mt-2">
                  <div>
                    <label className="label">Provider</label>
                    <select className="select mt-1" title="Choose the broker/data provider. Upstox is the primary source." value={draft.broker.provider} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, provider: e.target.value } })}>
                      {BROKERS.map((b) => <option key={b.value} value={b.value}>{b.label}</option>)}
                    </select>
                  </div>
                  <div><label className="label">API key / client ID</label><input className="input mt-1" title="Upstox API key / client ID. Stored locally and masked in API responses." type="password" value={draft.broker.api_key} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, api_key: e.target.value } })} placeholder="stored locally, masked" /></div>
                  <div><label className="label">API secret</label><input className="input mt-1" title="Upstox API secret. Stored locally and never sent to the browser." type="password" value={draft.broker.api_secret} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, api_secret: e.target.value } })} placeholder="stored locally, masked" /></div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-2">
                  <div>
                    <label className="label">Redirect URI (must match Upstox app)</label>
                    <input className="input num mt-1" title="Must exactly match the redirect URI registered in your Upstox app." value={draft.broker.redirect_uri || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, redirect_uri: e.target.value } })} placeholder="http://localhost:8010/api/broker/upstox/callback" />
                  </div>
                  <div>
                    <label className="label">Access token (manual paste or OAuth)</label>
                    <input className="input mt-1" title="Paste a fresh Upstox access token, or use Connect / Regenerate token." type="password" value={draft.broker.access_token} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, access_token: e.target.value } })} placeholder="stored locally, masked" />
                  </div>
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap">
                  <Chip tone={draft.broker.provider === "upstox" && draft.broker.access_token ? "up" : "warn"}>
                    {draft.broker.provider === "upstox" && draft.broker.access_token ? "TOKEN SAVED" : "TOKEN MISSING"}
                  </Chip>
                  {draft.broker.token_expires_at && <span className="text-[10.5px] text-[var(--color-dim)]">expires {String(draft.broker.token_expires_at).replace("T", " ").slice(0, 16)}</span>}
                  <button className="btn !py-1 !text-[10.5px]" title="Open the Upstox OAuth flow and regenerate the daily token." onClick={connectUpstox} disabled={upstoxConnecting}>
                    {upstoxConnecting ? <Loader2 size={10} className="animate-spin" /> : <ShieldCheck size={10} />} Connect / Regenerate token
                  </button>
                  <button className="btn !py-1 !text-[10.5px]" title="Check the saved token against the live Upstox feed." onClick={checkUpstox} disabled={upstoxTesting}>
                    {upstoxTesting ? <Loader2 size={10} className="animate-spin" /> : <PlugZap size={10} />} Test Upstox
                  </button>
                  <button className="btn btn-ghost !py-1 !text-[10.5px]" title="Refresh the saved broker settings from the local store." onClick={refreshBrokerStatus}>
                    <RefreshCw size={10} /> Refresh status
                  </button>
                </div>
                {upstoxResult && (
                  <div className={clsx("mt-2 rounded-md border p-2 text-[10.5px] leading-relaxed", upstoxResult.ok ? "border-[#245233] bg-[#12251a]" : "border-[#5a2a2e] bg-[#2a1416]")}>
                    <b className={upstoxResult.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>{upstoxResult.ok ? "UPSTOX OK" : "UPSTOX FAILED"}</b>
                    {upstoxResult.user && <span className="text-[var(--color-muted)]"> · {upstoxResult.user}</span>}
                    {upstoxResult.ltp != null && <span className="text-[var(--color-muted)] num"> · Nifty LTP {upstoxResult.ltp}</span>}
                    {(upstoxResult.error || upstoxResult.note) && <div className="text-[var(--color-muted)] mt-0.5">{upstoxResult.error || upstoxResult.note}</div>}
                  </div>
                )}
                <div className="mt-2 flex items-start gap-1.5 text-[10.5px] text-[var(--color-warn)]">
                  <AlertTriangle size={11} className="mt-0.5 shrink-0" />
                  <span>No order-placement endpoint exists. Credentials are stored in local SQLite, masked in API responses, and never sent to the browser. OAuth tokens last until 3:30 AM IST; no refresh token is issued by Upstox.</span>
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Stores the real option chain every few minutes so future replays can use actual OI." right={<Chip tone={chainArchive?.snapshots ? "up" : "warn"}>{chainArchive?.snapshots || 0} snapshots</Chip>}>Option-chain archive</SectionTitle>
                <p className="text-[11px] text-[var(--color-dim)] leading-relaxed">
                  Upstox only exposes the current chain. While live, the app captures the real chain automatically every five minutes so future backtests can use real historical OI instead of reconstructed OI.
                </p>
                <div className="mt-2 flex items-center gap-2 flex-wrap">
                  <button className="btn !py-1 !text-[10.5px]" title="Capture the current real option chain into the local archive." onClick={captureNow} disabled={capturingChain}>
                    {capturingChain ? <Loader2 size={10} className="animate-spin" /> : <Database size={10} />} Capture chain now
                  </button>
                  <button className="btn btn-ghost !py-1 !text-[10.5px]" title="Refresh the archive summary." onClick={fetchChainArchive}><RefreshCw size={10} /> Refresh</button>
                  <span className="text-[10.5px] text-[var(--color-dim)]">
                    {chainArchive?.latest_day ? `latest ${chainArchive.latest_day} · ${chainArchive.snapshots} snapshots across ${chainArchive.days} day(s)` : "No chain snapshots yet."}
                  </span>
                </div>
              </div>
            </div>
          )}

          {tab === "sim" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Simulator is for UI and pipeline testing only. Keep it off for real decisions.">Deterministic demo feed</SectionTitle>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="label">Scenario</label>
                    <select className="select mt-1" value={draft.ui.scenario || "auto"} onChange={(e) => setDraft({ ...draft, ui: { ...draft.ui, scenario: e.target.value } })}>
                      <option value="auto">Auto (date-seeded)</option>
                      <option value="trend">Trend day (P → R1/R2)</option>
                      <option value="range">Range / expiry chop</option>
                      <option value="rejection">R2 rejection (shooting star)</option>
                    </select>
                  </div>
                  <div>
                    <label className="label">Sim session time (IST, optional)</label>
                    <input className="input num mt-1" placeholder="e.g. 10:30 — blank = session close" value={draft.ui.sim_time || ""} onChange={(e) => setDraft({ ...draft, ui: { ...draft.ui, sim_time: e.target.value } })} />
                    <div className="text-[10.5px] text-[var(--color-dim)] mt-1">Rewinds the deterministic path for scenario testing. The terminal will label the session accordingly.</div>
                  </div>
                </div>
                <div className="mt-3 flex items-center gap-3">
                  <ToggleRow label="Sound alert on high-confidence signal" checked={!!draft.ui.sound_alerts} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, sound_alerts: v } })} />
                  <ToggleRow label="Show VWAP" checked={!!draft.ui.show_vwap} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, show_vwap: v } })} />
                  <ToggleRow label="Show OI walls" checked={!!draft.ui.show_oi_walls} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, show_oi_walls: v } })} />
                </div>
              </div>
              <div className="rounded-lg border border-[#5a3a22]/50 bg-[#1e1e24] p-2.5 text-[11px] text-[var(--color-muted)] leading-relaxed">
                <b className="text-[var(--color-info)]">Why simulate?</b> NSE option-chain endpoints frequently block automated clients. The simulator generates a coherent prior session, intraday path, VIX, option chain with OI walls and plausible headlines so every button and calculation is testable outside market hours. It is never presented as live data.
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--color-line)]">
          <div className="text-[10.5px] text-[var(--color-dim)] flex items-center gap-1"><KeyRound size={10} /> Keys are stored locally in SQLite and masked in every API response.</div>
          <div className="flex items-center gap-2">
            <button className="btn" onClick={() => setSettingsOpen(false)}>Cancel</button>
            <button className="btn btn-primary" onClick={save} disabled={saving}>
              {saving ? <Spinner size={12} /> : <Save size={12} />} Save settings
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function ToggleRow({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-1.5 text-[11px] text-[var(--color-muted)] cursor-pointer">
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={clsx("w-7 h-4 rounded-full relative transition-colors", checked ? "bg-[#15803d]" : "bg-[#2a2a32]")}
      >
        <span className={clsx("absolute top-0.5 w-3 h-3 rounded-full bg-white transition-all", checked ? "left-3.5" : "left-0.5")} />
      </button>
      {label}
    </label>
  );
}

function RoleCard({ role, title, icon, cfg, providers, modelOptions, loadingModels, onLoadModels, onChange, onProvider, onTest, testing, result }: {
  role: "fast" | "deep"; title: string; icon: React.ReactNode; cfg: AiRole;
  providers: Record<string, any>; onChange: (p: Partial<AiRole>) => void;
  onProvider: (p: string) => void; onTest: () => void; testing: boolean; result: any;
  modelOptions?: ModelOption[]; loadingModels?: boolean; onLoadModels?: () => void;
}) {
  const info = providers[cfg.provider];
  const models: ModelOption[] = modelOptions?.length
    ? modelOptions
    : (info?.models || []).map((id: string) => ({ id, name: info?.model_labels?.[id] || id }));
  const modelIds = models.map((m) => m.id);
  const applyModel = (model: string) => onChange({
    model,
    ...(isReasoningModel(model) ? { max_tokens: Math.max(Number(cfg.max_tokens) || 0, 5000) } : {}),
  });
  const canLoadModels = cfg.provider === "mock" || cfg.provider === "ollama" ||
    !!cfg.api_key || !!cfg.has_key || String(cfg.base_url || info?.base_url || "").includes("opencode.ai");
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5 text-[11.5px] font-semibold">{icon}{title}</div>
        <Chip tone={cfg.provider === "ollama" || cfg.has_key ? "up" : "muted"}>{cfg.provider === "ollama" ? "LOCAL" : cfg.has_key ? "KEY SET" : "NO KEY"}</Chip>
      </div>

      <label className="label">Provider</label>
      <select className="select mt-1" value={cfg.provider} onChange={(e) => onProvider(e.target.value)}>
        {Object.entries(providers).map(([k, v]: any) => <option key={k} value={k}>{v.name}</option>)}
      </select>

      <div className="grid grid-cols-2 gap-2 mt-2">
        <div>
          <div className="flex items-center justify-between">
            <label className="label">Model</label>
            {onLoadModels && (
              <button
                className="text-[10.5px] text-[var(--color-info)] hover:underline disabled:text-[var(--color-dim)] disabled:no-underline"
                onClick={onLoadModels}
                disabled={loadingModels || !canLoadModels}
                title={canLoadModels ? "Fetch the provider model catalog" : "Paste an API key first"}
              >
                {loadingModels ? "loading…" : "Load from provider"}
              </button>
            )}
          </div>
          <select
            className="select mt-1 !py-2 !text-[11px]"
            value={modelIds.includes(cfg.model) ? cfg.model : (cfg.model ? "__custom" : "")}
            onChange={(e) => {
              if (e.target.value === "__custom") onChange({ model: "" });
              else applyModel(e.target.value);
            }}
          >
            <option value="">Choose a model…</option>
            {models.map((m) => <option key={m.id} value={m.id}>{m.name && m.name !== m.id ? `${m.name} — ${m.id}` : m.id}</option>)}
            <option value="__custom">Custom model ID…</option>
          </select>
          <input
            className="input num mt-1 !py-1.5 !text-[11px]"
            value={cfg.model}
            onChange={(e) => applyModel(e.target.value)}
            placeholder="or type the exact model ID"
          />
          <div className="text-[10.5px] text-[var(--color-dim)] mt-0.5">Pick a preset or paste the exact model ID.</div>
        </div>
        <div>
          <label className="label">API key</label>
          <input className="input mt-1" type="password" value={cfg.api_key} onChange={(e) => onChange({ api_key: e.target.value })} placeholder={info?.key_hint || "paste key"} />
          <div className="text-[10.5px] text-[var(--color-dim)] mt-0.5">Stored locally. Masked after saving.</div>
        </div>
      </div>

      <label className="label mt-2 block">Base URL {info?.docs && <a className="normal-case tracking-normal text-[10.5px] text-[var(--color-info)] hover:underline ml-1" href={info.docs} target="_blank" rel="noreferrer">docs ↗</a>}</label>
      <div className="flex items-center gap-1 mt-1">
        <input className="input num" value={cfg.base_url} onChange={(e) => onChange({ base_url: e.target.value })} placeholder={info?.base_url || "https://gateway/v1"} />
        <button className="btn !py-2 !px-2 !text-[10.5px] whitespace-nowrap" onClick={() => onChange({ base_url: info?.base_url || "" })} title="Use the provider default">
          Auto
        </button>
      </div>
      <div className="text-[10.5px] text-[var(--color-dim)] mt-0.5">Auto-filled from the provider. Leave empty to use the provider default.</div>
      {String(cfg.base_url || info?.base_url || "").includes("opencode.ai") && (
        <div className="mt-1.5 flex items-center gap-1.5 flex-wrap">
          <button
            className="btn !py-1 !px-2 !text-[10.5px]"
            onClick={() => onChange({ model: "deepseek-v4.1-flash", base_url: "https://opencode.ai/inference/go/openai/v1", max_tokens: Math.max(Number(cfg.max_tokens) || 0, 5000) })}
          >
            Use DeepSeek V4.1 Flash 1017
          </button>
          <span className="text-[10.5px] text-[var(--color-dim)]">API ID: deepseek-v4.1-flash (the 1017 name is the model build)</span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-2 mt-2">
        <div><label className="label">Temperature</label><input className="input num mt-1" type="number" step="0.1" min="0" max="1" value={cfg.temperature} onChange={(e) => onChange({ temperature: Number(e.target.value) })} /></div>
        <div>
          <label className="label">Max tokens</label>
          <input className="input num mt-1" type="number" min="64" max="8000" value={cfg.max_tokens} onChange={(e) => onChange({ max_tokens: Number(e.target.value) })} />
          {isReasoningModel(cfg.model) && <div className="text-[10.5px] text-[var(--color-warn)] mt-0.5">Reasoning model: at least 5000 recommended</div>}
        </div>
      </div>

      <button className="btn w-full mt-2 !text-[11px]" onClick={onTest} disabled={testing}>
        {testing ? <Loader2 size={11} className="animate-spin" /> : <PlugZap size={11} />} Test Connection & Latency
      </button>

      {result && (
        <div className={clsx("mt-2 rounded-md border p-2 text-[10.5px] leading-relaxed", result.ok ? "border-[#245233] bg-[#12251a]" : "border-[#5a2a2e] bg-[#2a1416]")}>
          <div className={clsx("flex items-center justify-between font-semibold", result.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
            <span className="flex items-center gap-1">{result.ok ? <Check size={10} /> : <XCircle size={10} />}{result.ok ? "CONNECTED" : "FAILED"}</span>
            <span className="num">{result.http_status ?? "—"} · {result.latency_ms ?? "—"} ms</span>
          </div>
          <div className="text-[var(--color-muted)] mt-1 break-words">{result.ok ? `${result.model} · ${result.provider_name}` : result.diagnostic || result.error}</div>
          {result.ok && result.sample && <div className="text-[var(--color-dim)] mt-0.5">sample: “{result.sample}”</div>}
        </div>
      )}
    </div>
  );
}
