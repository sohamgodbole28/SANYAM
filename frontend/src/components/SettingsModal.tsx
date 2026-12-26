"use client";

import { useEffect, useRef, useState } from "react";
import {
  Activity, AlertTriangle, Bot, Check, Database, KeyRound, Loader2, PlugZap, RefreshCw, RotateCcw,
  Save, Settings2, ShieldCheck, X, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { activePreset, PRESETS } from "@/lib/presets";
import { Chip, SectionTitle, Spinner, Tip } from "./ui/Bits";
import LuxSettingsPanel from "./LuxSettingsPanel";

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v));
}

function NumField({ label, value, onChange, prefix, suffix, step = 1, hint }: {
  label: string; value: any; onChange: (n: number) => void;
  prefix?: string; suffix?: string; step?: number; hint?: string;
}) {
  return (
    <label className="block">
      <span className="label flex items-center justify-between">
        {label}
        {hint && <span className="normal-case tracking-normal text-[10px] text-[var(--color-dim)]">{hint}</span>}
      </span>
      <div className="relative mt-1">
        {prefix && <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10.5px] text-[var(--color-dim)]">{prefix}</span>}
        <input
          type="number"
          step={step}
          value={value ?? 0}
          onChange={(e) => onChange(Number(e.target.value))}
          className={clsx("input num !py-1.5 !text-[11px]", prefix && "!pl-5", suffix && "!pr-9")}
        />
        {suffix && <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[10px] text-[var(--color-dim)]">{suffix}</span>}
      </div>
    </label>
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

const DOC_WINDOWS = [["09:25", "11:15"], ["13:30", "15:20"]];
const ALL_DAY = [["09:25", "15:20"]];

export default function SettingsModal() {
  const {
    settingsOpen, setSettingsOpen, settings, saveSettings, fetchState, snapshot,
    resetDaily, upstoxLoginUrl, testUpstox, chainArchive, fetchChainArchive, captureChain, applyPreset,
    providers, fetchProviders, testAI, listModels, settingsTab, setSettingsTab, engineMode,
  } = useStore();
  const isLuxSettings = engineMode === "luxalgo";
  const [tab, setTabState] = useState<"strategy" | "data" | "persona" | "paper" | "update">("strategy");
  const setTab = (t: any) => { setTabState(t); setSettingsTab(t); };
  const [draft, setDraft] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const [upstoxTesting, setUpstoxTesting] = useState(false);
  const [upstoxConnecting, setUpstoxConnecting] = useState(false);
  const [upstoxResult, setUpstoxResult] = useState<any>(null);
  const [capturingChain, setCapturingChain] = useState(false);
  const [personaTesting, setPersonaTesting] = useState(false);
  const [personaResult, setPersonaResult] = useState<any>(null);
  const [personaModels, setPersonaModels] = useState<string[]>([]);
  const [updateInfo, setUpdateInfo] = useState<any>(null);
  const [updateChecking, setUpdateChecking] = useState(false);
  const [updateStarting, setUpdateStarting] = useState(false);
  const [updateError, setUpdateError] = useState("");
  const [updateTransient, setUpdateTransient] = useState("");
  const updateReloadedRef = useRef(false);
  const draftInitialized = useRef(false);

  useEffect(() => {
    if (settingsOpen) {
      const wanted = isLuxSettings && settingsTab === "persona" ? "strategy" : (settingsTab || "strategy");
      setTabState(wanted);
    }
  }, [settingsOpen, settingsTab, isLuxSettings]);

  useEffect(() => {
    if (settingsOpen && settings && !draftInitialized.current) {
      const copied: any = clone(settings);
      copied.persona = copied.persona || {
        enabled: false, name: "Aarav", provider: "openai", model: "gpt-4o-mini",
        base_url: "", api_key: "", temperature: 0.25, max_tokens: 420,
        interval_seconds: 120, max_calls_per_day: 120, only_market_hours: true,
      };
      setDraft(copied);
      draftInitialized.current = true;
    }
    if (!settingsOpen) draftInitialized.current = false;
  }, [settingsOpen, settings]);

  useEffect(() => {
    if (settingsOpen && tab === "data") fetchChainArchive();
    if (settingsOpen && tab === "persona" && Object.keys(providers || {}).length === 0) fetchProviders();
  }, [settingsOpen, tab, fetchChainArchive, fetchProviders, providers]);

  useEffect(() => {
    if (!settingsOpen || tab !== "update") return;
    let cancelled = false;
    updateReloadedRef.current = false;
    setUpdateChecking(true);
    setUpdateError("");
    setUpdateTransient("");
    api.updateStatus(true)
      .then((res) => { if (!cancelled) setUpdateInfo(res); })
      .catch((e: any) => { if (!cancelled) setUpdateError(String(e?.message || e)); })
      .finally(() => { if (!cancelled) setUpdateChecking(false); });
    return () => { cancelled = true; };
  }, [settingsOpen, tab]);

  const updateJobState = String(updateInfo?.job?.state || "");
  const updateJobActive = ["queued", "running", "restarting"].includes(updateJobState);

  useEffect(() => {
    if (!settingsOpen || tab !== "update" || !updateJobActive) return;
    const id = window.setInterval(async () => {
      try {
        const res = await api.updateStatus(false);
        setUpdateInfo(res);
        setUpdateTransient("");
        if (res?.job?.state === "complete" && !updateReloadedRef.current) {
          updateReloadedRef.current = true;
          window.clearInterval(id);
          window.setTimeout(() => window.location.reload(), 1400);
        }
      } catch {
        setUpdateTransient("Server is restarting — waiting for it to come back…");
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [settingsOpen, tab, updateJobActive]);

  async function checkUpdate(remote = true) {
    setUpdateChecking(true);
    setUpdateError("");
    try {
      const res = await api.updateStatus(remote);
      setUpdateInfo(res);
      setUpdateTransient("");
    } catch (e: any) {
      setUpdateError(String(e?.message || e));
    } finally {
      setUpdateChecking(false);
    }
  }

  async function startAppUpdate() {
    if (!updateInfo?.can_update) return;
    const ok = window.confirm(
      `Update ${updateInfo.branch} to ${updateInfo.remote_commit || "the latest commit"}?\n\n` +
      "This pulls from GitHub, installs dependencies, rebuilds the UI and restarts the app. " +
      "Your local data, .env and paper history are preserved."
    );
    if (!ok) return;
    setUpdateStarting(true);
    setUpdateError("");
    try {
      const res = await api.startUpdate();
      setUpdateInfo((prev: any) => ({ ...(prev || {}), ...res, job: res.job || prev?.job }));
    } catch (e: any) {
      setUpdateError(String(e?.message || e));
    } finally {
      setUpdateStarting(false);
    }
  }

  if (!settingsOpen || !draft) return null;

  const risk = draft.risk || {};
  const active = activePreset(risk);
  const allDay = JSON.stringify(risk.scalp_windows) === JSON.stringify(ALL_DAY);

  function setRisk(patch: Record<string, any>) {
    setDraft((d: any) => ({ ...d, risk: { ...d.risk, ...patch } }));
  }

  function setPersona(patch: Record<string, any>) {
    setDraft((d: any) => ({ ...d, persona: { ...(d.persona || {}), ...patch } }));
  }

  function changePersonaProvider(provider: string) {
    const info: any = (providers as any)?.[provider] || {};
    setPersonaModels([]);
    setPersona({ provider, base_url: info.base_url || "", model: (info.models || [])[0] || "" });
  }

  async function testPersona() {
    setPersonaTesting(true);
    setPersonaResult(null);
    const res = await testAI("persona", draft.persona);
    setPersonaResult(res);
    setPersonaTesting(false);
  }

  async function loadPersonaModels() {
    const res = await listModels("persona", draft.persona);
    if (res?.models?.length) setPersonaModels(res.models.map((m: any) => typeof m === "string" ? m : m.id));
  }

  async function usePreset(p: any) {
    await applyPreset(p);
    const latest = useStore.getState().settings;
    if (latest) setDraft((d: any) => ({ ...d, risk: { ...latest.risk } }));
  }

  async function connectUpstox() {
    setUpstoxConnecting(true);
    try {
      await saveSettings({ broker: draft.broker });
      const res = await upstoxLoginUrl();
      if (res?.url) window.open(res.url, "_blank", "noopener,noreferrer");
      else setUpstoxResult({ ok: false, error: "Fill API key, secret and redirect URI first." });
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

  async function save() {
    setSaving(true);
    const payload: any = { risk: draft.risk, broker: draft.broker, ui: draft.ui, persona: draft.persona };
    if (engineMode === "luxalgo") {
      payload.engine = { ...(draft.engine || {}), mode: "luxalgo" };
    }
    const ok = await saveSettings(payload);
    setSaving(false);
    if (ok) {
      setSettingsOpen(false);
      await fetchState({ silent: true });
      if (engineMode === "luxalgo" && !useStore.getState().scanning) {
        await useStore.getState().scan(false, true);
      }
    }
  }

  const tabs: { id: string; label: string; icon: any }[] = [
    {
      id: "strategy",
      label: isLuxSettings ? "LuxAlgo SMC" : "Strategy & Risk",
      icon: isLuxSettings ? <Activity size={12} /> : <ShieldCheck size={12} />,
    },
    { id: "data", label: "Data & Feed", icon: <Database size={12} /> },
    ...(isLuxSettings ? [] : [{ id: "persona", label: "Persona", icon: <Bot size={12} /> }]),
    { id: "paper", label: "Paper & Alerts", icon: <KeyRound size={12} /> },
    { id: "update", label: "App Update", icon: <RefreshCw size={12} /> },
  ];

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center bg-black/70 backdrop-blur-sm p-4 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setSettingsOpen(false); }}>
      <div className={clsx("w-full rounded-xl border border-[var(--color-line2)] bg-[var(--color-panel)] shadow-2xl", isLuxSettings ? "max-w-[1020px]" : "max-w-[820px]")}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-line)]">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-md bg-[#1e1e24] border border-[var(--color-line)] flex items-center justify-center"><Settings2 size={15} className="text-[var(--color-gold)]" /></div>
            <div>
              <div className="display text-[22px] leading-none">Settings</div>
              <div className="text-[10.5px] text-[var(--color-dim)] mt-1">{isLuxSettings ? "LuxAlgo SMC parameters, confluence minimums, contract filters, risk, feed and paper controls." : "Profile, scalp engine, risk, feed and paper controls."}</div>
            </div>
          </div>
          <button className="btn btn-ghost !p-1.5" onClick={() => setSettingsOpen(false)} aria-label="Close settings"><X size={16} /></button>
        </div>

        <div className="flex items-center gap-1 px-4 pt-2 border-b border-[var(--color-line)]">
          {tabs.map((t) => (
            <button key={t.id} onClick={() => setTab(t.id as any)} className={clsx("px-3 py-2 text-[11.5px] font-semibold flex items-center gap-1.5 border-b-2", tab === t.id ? "text-[var(--color-fg)] border-[var(--color-gold)]" : "text-[var(--color-dim)] border-transparent")}>
              {t.icon}{t.label}
            </button>
          ))}
        </div>

        <div className="p-4 max-h-[calc(100vh-220px)] overflow-y-auto">
          {tab === "strategy" && isLuxSettings && (
            <LuxSettingsPanel draft={draft} setDraft={setDraft} />
          )}
          {tab === "strategy" && !isLuxSettings && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-[12px] font-semibold">Tested profiles · one click</div>
                    <p className="text-[11px] text-[var(--color-dim)] mt-0.5">Evidence from 78 real sessions, one position, full charges; 55 were unseen holdout. Apply, then edit any field below — every decision logs the exact settings used.</p>
                  </div>
                  <Chip tone={active ? "up" : "warn"}>{active ? active.name : "CUSTOM"}</Chip>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5 mt-2">
                  {PRESETS.map((p) => {
                    const on = active?.id === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => usePreset(p)}
                        className={clsx(
                          "text-left rounded-md border px-2.5 py-2 transition-colors",
                          on ? "border-[#7a3a1f] bg-[#1a1712]" : "border-[var(--color-line)] bg-[#111114] hover:border-[#7a3a1f]",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11.5px] font-semibold">{p.name}</span>
                          <span className={clsx("num text-[11px] font-semibold", p.evidence.net >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            {p.evidence.net >= 0 ? "+" : "−"}₹{Math.abs(p.evidence.net).toLocaleString("en-IN")}
                          </span>
                        </div>
                        <div className="text-[10px] text-[var(--color-muted)] mt-0.5">{p.tagline}</div>
                        <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5 num">
                          {p.evidence.trades} trades · {p.evidence.win}% win · PF {p.evidence.pf ?? "—"} · DD ₹{p.evidence.dd.toLocaleString("en-IN")}
                        </div>
                        <div className="text-[9px] text-[var(--color-dim)] mt-0.5 leading-snug">{p.caveat}</div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Define the scalp setup. Windows are IST.">Scalp engine</SectionTitle>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
                  <label className="block">
                    <span className="label">Signal timeframe</span>
                    <select className="select mt-1 !py-1.5 !text-[11px]" value={risk.scalp_timeframe || "5m"} onChange={(e) => setRisk({ scalp_timeframe: e.target.value })}>
                      <option value="5m">5m (recommended)</option>
                      <option value="3m">3m</option>
                      <option value="1m">1m (noisy)</option>
                    </select>
                  </label>
                  <label className="block">
                    <span className="label">Trading window</span>
                    <select className="select mt-1 !py-1.5 !text-[11px]" value={allDay ? "all" : "doc"} onChange={(e) => setRisk({ scalp_windows: e.target.value === "all" ? ALL_DAY : DOC_WINDOWS })}>
                      <option value="all">All day · 09:25–15:20</option>
                      <option value="doc">Doc windows · 09:25–11:15 + 13:30–15:20</option>
                    </select>
                  </label>
                  <NumField label="Target" prefix="+" suffix="pts" value={risk.scalp_target_points} step={1} onChange={(n) => setRisk({ scalp_target_points: n })} />
                  <NumField label="Stop" prefix="−" suffix="pts" value={risk.scalp_sl_points} step={1} onChange={(n) => setRisk({ scalp_sl_points: n })} />
                  <NumField label="Min ADX" value={risk.scalp_min_adx} step={1} onChange={(n) => setRisk({ scalp_min_adx: n })} />
                  <NumField label="Min ATR" suffix="pts" value={risk.scalp_min_atr} step={1} onChange={(n) => setRisk({ scalp_min_atr: n })} />
                  <NumField label="RSI bull" value={risk.scalp_rsi_bull} step={1} onChange={(n) => setRisk({ scalp_rsi_bull: n })} />
                  <NumField label="RSI bear" value={risk.scalp_rsi_bear} step={1} onChange={(n) => setRisk({ scalp_rsi_bear: n })} />
                  <NumField label="Min delta" value={risk.scalp_min_delta} step={0.05} onChange={(n) => setRisk({ scalp_min_delta: n })} />
                  <NumField label="Max delta" value={risk.scalp_max_delta} step={0.05} onChange={(n) => setRisk({ scalp_max_delta: n })} />
                  <NumField label="Max lots" value={risk.scalp_max_lots} step={1} onChange={(n) => setRisk({ scalp_max_lots: n })} />
                  <NumField label="Min premium" prefix="₹" value={risk.min_premium} step={5} onChange={(n) => setRisk({ min_premium: n })} />
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mt-3">
                  <ToggleRow label="15m HTF filter" checked={!!risk.scalp_htf_filter} onChange={(v) => setRisk({ scalp_htf_filter: v })} />
                  <ToggleRow label="Longs" checked={risk.scalp_allow_long !== false} onChange={(v) => setRisk({ scalp_allow_long: v })} />
                  <ToggleRow label="Shorts" checked={risk.scalp_allow_short !== false} onChange={(v) => setRisk({ scalp_allow_short: v })} />
                  <ToggleRow label="Pullback" checked={risk.scalp_pullback_enabled !== false} onChange={(v) => setRisk({ scalp_pullback_enabled: v })} />
                  <ToggleRow label="Breakout" checked={risk.scalp_breakout_enabled !== false} onChange={(v) => setRisk({ scalp_breakout_enabled: v })} />
                </div>
                <div className="mt-2 pt-2 border-t border-[var(--color-line)] flex flex-wrap items-center gap-x-4 gap-y-2">
                  <span className="text-[10px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Research setups</span>
                  <ToggleRow label="ORB 15m" checked={!!risk.scalp_orb_enabled} onChange={(v) => setRisk({ scalp_orb_enabled: v })} />
                  <ToggleRow label="ORB 30m" checked={!!risk.scalp_orb30_enabled} onChange={(v) => setRisk({ scalp_orb30_enabled: v })} />
                  <ToggleRow label="H2/L2 20 EMA" checked={!!risk.scalp_h2_enabled} onChange={(v) => setRisk({ scalp_h2_enabled: v })} />
                  <ToggleRow label="SANYAM dip reversal" checked={!!risk.scalp_dip_enabled} onChange={(v) => setRisk({ scalp_dip_enabled: v })} />
                  <ToggleRow label="SANYAM afternoon drive" checked={!!risk.scalp_drive_enabled} onChange={(v) => setRisk({ scalp_drive_enabled: v })} />
                  <ToggleRow label="Second-half setup finder" checked={!!risk.scalp_pm_enabled} onChange={(v) => setRisk({ scalp_pm_enabled: v })} />
                  <ToggleRow label="Early ignition (advisory)" checked={risk.scalp_ignition_enabled !== false} onChange={(v) => setRisk({ scalp_ignition_enabled: v })} />
                  <ToggleRow label="VWAP reclaim" checked={!!risk.scalp_vwap_enabled} onChange={(v) => setRisk({ scalp_vwap_enabled: v })} />
                  <ToggleRow label="Midday box" checked={!!risk.scalp_midday_box_enabled} onChange={(v) => setRisk({ scalp_midday_box_enabled: v })} />
                </div>
                <div className="mt-2 grid grid-cols-2 md:grid-cols-4 gap-2 rounded-md border border-[#3a2a20] bg-[#14110e] p-2">
                  <NumField label="Dip drop" suffix="%" value={risk.scalp_dip_min_drop_pct} step={0.05} onChange={(n) => setRisk({ scalp_dip_min_drop_pct: n })} />
                  <NumField label="Dip stop" suffix="pts" value={risk.scalp_dip_sl_points} step={5} onChange={(n) => setRisk({ scalp_dip_sl_points: n })} />
                  <NumField label="Dip target" suffix="pts" value={risk.scalp_dip_target_points} step={5} onChange={(n) => setRisk({ scalp_dip_target_points: n })} />
                  <NumField label="Drive rise" suffix="%" value={risk.scalp_drive_min_rise_pct} step={0.05} onChange={(n) => setRisk({ scalp_drive_min_rise_pct: n })} />
                  <NumField label="Drive stop" suffix="pts" value={risk.scalp_drive_sl_points} step={5} onChange={(n) => setRisk({ scalp_drive_sl_points: n })} />
                  <NumField label="Drive target" suffix="pts" value={risk.scalp_drive_target_points} step={5} onChange={(n) => setRisk({ scalp_drive_target_points: n })} />
                  <NumField label="Max hold" suffix="min" value={risk.max_hold_minutes} step={15} onChange={(n) => setRisk({ max_hold_minutes: n })} />
                  <NumField label="PM move min" suffix="%" value={risk.scalp_pm_min_move_pct} step={0.05} onChange={(n) => setRisk({ scalp_pm_min_move_pct: n })} />
                  <NumField label="PM stop" suffix="pts" value={risk.scalp_pm_sl_points} step={5} onChange={(n) => setRisk({ scalp_pm_sl_points: n })} />
                  <NumField label="PM target" suffix="pts" value={risk.scalp_pm_target_points} step={5} onChange={(n) => setRisk({ scalp_pm_target_points: n })} />
                  <NumField label="Advisory floor" suffix="/100" value={risk.advisory_min_confidence} step={1} onChange={(n) => setRisk({ advisory_min_confidence: Math.max(0, Math.min(61, n)) })} />
                  <NumField label="Advisory auto Q >" suffix="/100" value={risk.advisory_auto_min_quality ?? 55} step={1} onChange={(n) => setRisk({ advisory_auto_min_quality: Math.max(0, Math.min(100, n)) })} />
                  <div className="col-span-2 md:col-span-4 flex flex-wrap items-center gap-3">
                    <ToggleRow label="Show low-confidence advisory calls" checked={risk.show_advisory_calls !== false} onChange={(v) => setRisk({ show_advisory_calls: v })} />
                    <span className="text-[9.5px] text-[var(--color-dim)]">Auto-trade only when quality &gt; this threshold AND tier is A or B. C and D tiers are manual-only for both confirmed and advisory setups. Early ignition stays manual-only.</span>
                  </div>
                  <div className="text-[9.5px] leading-snug text-[var(--color-dim)] col-span-2 md:col-span-4">SANYAM research: morning dip reversal holds ~2h; afternoon drive/second-half finder uses 12:30–14:30 VWAP reclaim or momentum expansion. Wide stop, one lot, paper only.</div>
                </div>
                <div className="mt-2 rounded-md border border-[#3a2a20] bg-[#17110e] p-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div>
                      <div className="text-[11px] font-semibold">Small-target mode</div>
                      <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5">Charge-aware fixed net rupee target and max net loss after round-trip charges + two-tick slippage; tighter spread gate and faster paper exits.</div>
                    </div>
                    <ToggleRow label="Small-target active" checked={!!risk.small_target_enabled} onChange={(v) => setRisk({ small_target_enabled: v })} />
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
                    <NumField label="Net target" prefix="₹" value={risk.small_target_net_profit ?? 350} step={25} onChange={(n) => setRisk({ small_target_net_profit: Number.isFinite(n) ? Math.max(1, Math.min(100000, n)) : 350 })} />
                    <NumField label="Max net loss" prefix="₹" value={risk.small_target_max_loss ?? 100} step={10} onChange={(n) => setRisk({ small_target_max_loss: Number.isFinite(n) ? Math.max(1, Math.min(100000, n)) : 100 })} />
                    <NumField label="Spread / stop room" suffix="×" value={risk.small_target_max_spread_ratio ?? 0.6} step={0.05} onChange={(n) => setRisk({ small_target_max_spread_ratio: Math.max(0.1, Math.min(1.5, n)) })} />
                    <NumField label="Re-entry cooldown" suffix="min" value={risk.small_target_cooldown_minutes ?? 3} step={1} onChange={(n) => setRisk({ small_target_cooldown_minutes: Math.max(1, Math.min(60, n)) })} />
                  </div>
                  <div className="mt-1 text-[9.5px] text-[var(--color-dim)] leading-snug">
                    Built-in defaults: net ₹350 target / max ₹100 net loss (edit the fields above freely; e.g. 650/650). On high-premium options charges alone may exceed the loss budget and the setup is rejected. Early ignition remains manual-only; auto-entry still needs Q &gt; 55 and tier A/B only (C/D excluded).
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Paper risk, sizing and quality gates.">Risk & sizing</SectionTitle>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
                  <NumField label="Capital" prefix="₹" value={risk.capital} step={5000} onChange={(n) => setRisk({ capital: n })} />
                  <NumField label="Per-trade budget" prefix="₹" value={risk.budget} step={5000} onChange={(n) => setRisk({ budget: n })} />
                  <NumField label="Max loss / trade" prefix="₹" value={risk.max_loss_per_trade} step={500} onChange={(n) => setRisk({ max_loss_per_trade: n })} />
                  <NumField label="Daily max loss" prefix="₹" value={risk.daily_max_loss} step={500} onChange={(n) => setRisk({ daily_max_loss: n })} />
                  <NumField label="Min confidence" suffix="/100" value={risk.min_confidence} step={1} onChange={(n) => setRisk({ min_confidence: n })} />
                  <NumField label="Max spread" suffix="%" value={risk.max_spread_pct} step={0.1} onChange={(n) => setRisk({ max_spread_pct: n })} />
                  <NumField label="Max open positions" value={risk.max_open_positions} step={1} onChange={(n) => setRisk({ max_open_positions: n })} />
                  <NumField label="Max trades / day" value={risk.max_trades_per_day} step={1} onChange={(n) => setRisk({ max_trades_per_day: n })} />
                </div>
                <div className="mt-2 rounded-md border border-[var(--color-line)] bg-[#14110e] p-2 flex items-center justify-between gap-3 flex-wrap">
                  <div>
                    <div className="text-[11px] font-semibold">Auto-switch profile by time</div>
                    <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5">Lab Best before 12:30 IST · Second-Half Setup Finder at 12:30–15:30 IST. Runs server-side even if the browser is closed.</div>
                  </div>
                  <ToggleRow label="Enable auto profile schedule" checked={!!risk.auto_profile_switch} onChange={(v) => setRisk({ auto_profile_switch: v })} />
                </div>
                <div className="mt-2 rounded-md border border-[var(--color-line)] bg-[#14110e] p-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div>
                      <div className="text-[11px] font-semibold">Exit protection</div>
                      <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5">Reversal exit checks completed 1m/3m momentum — not every tick; trail/breakeven protect an open profit.</div>
                    </div>
                    <ToggleRow label="Reversal exit after profit" checked={!!risk.momentum_exit} onChange={(v) => setRisk({ momentum_exit: v })} />
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
                    <NumField label="Min open profit" suffix="%" value={risk.momentum_min_profit_pct} step={0.1} onChange={(n) => setRisk({ momentum_min_profit_pct: n })} />
                    <NumField label="Trail from peak" suffix="%" value={risk.trail_pct} step={1} onChange={(n) => setRisk({ trail_pct: n })} />
                    <NumField label="Breakeven trigger" suffix="%" value={risk.breakeven_trigger_pct} step={1} onChange={(n) => setRisk({ breakeven_trigger_pct: n })} />
                    <NumField label="Breakeven lock" suffix="%" value={risk.breakeven_lock_pct} step={1} onChange={(n) => setRisk({ breakeven_lock_pct: n })} />
                  </div>
                </div>
                <div className="flex items-center gap-2 mt-3 flex-wrap rounded-md border border-[var(--color-line)] bg-[#14110e] p-2">
                  <span className="label">Decision cadence</span>
                  <select className="select !w-auto !py-1 !text-[11px]" value={String(Number(risk.decision_minutes || 5))} onChange={(e) => setRisk({ decision_minutes: Number(e.target.value), decision_mode: `${e.target.value}m` })}>
                    {[1, 2, 3, 5, 10, 15].map((m) => <option key={m} value={m}>{m} min</option>)}
                  </select>
                  <span className="text-[10px] text-[var(--color-dim)]">Automatic WAIT/BUY decision snapshots are saved to History every cadence. Fast scan only re-checks price between snapshots.</span>
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap rounded-md border border-[#5a3a22] bg-[#1a1712] p-2">
                  <ToggleRow label="Fast scan" checked={(risk.decision_trigger || "instant") === "instant"} onChange={(v) => setRisk({ decision_trigger: v ? "instant" : "candle_close" })} />
                  <span className="text-[10.5px] text-[var(--color-muted)]">every</span>
                  <input type="number" min={2} max={60} className="input num !w-[58px] !py-1 !text-[11px]" value={risk.decision_scan_seconds || 5} disabled={(risk.decision_trigger || "instant") !== "instant"} onChange={(e) => setRisk({ decision_scan_seconds: Math.max(2, Math.min(60, Number(e.target.value) || 5)) })} />
                  <span className="text-[10.5px] text-[var(--color-dim)]">seconds · re-checks the feed; setups still use completed candles.</span>
                </div>
              </div>
            </div>
          )}

          {tab === "data" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Read-only market data. No order endpoint exists." right={<Chip tone={(snapshot?.meta.feed_health?.ok && !snapshot?.meta.simulated) ? "up" : "warn"}>{snapshot?.meta.feed_health?.feed_label || "—"}</Chip>}>Upstox feed</SectionTitle>
                <p className="text-[11px] text-[var(--color-dim)] mt-1 leading-relaxed">
                  Upstox supplies Nifty/Nifty-futures candles, India VIX and the option chain. Tokens expire at 3:30 AM IST; reconnect or paste a fresh token before the open.
                </p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-2">
                  <div><label className="label">API key / client ID</label><input className="input mt-1" type="password" value={String(draft.broker?.api_key || "").replaceAll("•", "")} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, provider: "upstox", api_key: e.target.value } })} placeholder="stored locally, masked" /></div>
                  <div><label className="label">API secret</label><input className="input mt-1" type="password" value={String(draft.broker?.api_secret || "").replaceAll("•", "")} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, api_secret: e.target.value } })} placeholder="stored locally, masked" /></div>
                  <div><label className="label">Redirect URI</label><input className="input num mt-1" value={draft.broker?.redirect_uri || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, redirect_uri: e.target.value } })} /></div>
                  <div><label className="label">Access token</label><input className="input mt-1" type="password" value={String(draft.broker?.access_token || "").replaceAll("•", "")} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, access_token: e.target.value } })} placeholder="paste fresh token or use Connect" /></div>
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap">
                  <Chip tone={draft.broker?.access_token ? "up" : "warn"}>{draft.broker?.access_token ? "TOKEN SAVED" : "TOKEN MISSING"}</Chip>
                  {draft.broker?.token_expires_at && <span className="text-[10.5px] text-[var(--color-dim)]">expires {String(draft.broker.token_expires_at).replace("T", " ").slice(0, 16)}</span>}
                  {(draft.broker as any)?.token_refresh_needed && (
                    <Chip tone={(draft.broker as any)?.token_expired ? "down" : "warn"}>{(draft.broker as any)?.token_expired ? "EXPIRED · REFRESH NOW" : "REFRESH BEFORE OPEN"}</Chip>
                  )}
                  <button className="btn !py-1 !text-[10.5px]" onClick={connectUpstox} disabled={upstoxConnecting}>
                    {upstoxConnecting ? <Loader2 size={10} className="animate-spin" /> : <ShieldCheck size={10} />} Connect / Regenerate token
                  </button>
                  <button className="btn !py-1 !text-[10.5px]" onClick={checkUpstox} disabled={upstoxTesting}>
                    {upstoxTesting ? <Loader2 size={10} className="animate-spin" /> : <PlugZap size={10} />} Test Upstox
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
                  <span>No order endpoint exists. Credentials stay in local SQLite, masked in API responses.</span>
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Captures the live chain every five minutes for future replays." right={<Chip tone={chainArchive?.snapshots ? "up" : "warn"}>{chainArchive?.snapshots || 0} snapshots</Chip>}>Option-chain archive</SectionTitle>
                <div className="mt-2 flex items-center gap-2 flex-wrap">
                  <button className="btn !py-1 !text-[10.5px]" onClick={captureNow} disabled={capturingChain}>
                    {capturingChain ? <Loader2 size={10} className="animate-spin" /> : <Database size={10} />} Capture now
                  </button>
                  <button className="btn btn-ghost !py-1 !text-[10.5px]" onClick={fetchChainArchive}><RefreshCw size={10} /> Refresh</button>
                  <span className="text-[10.5px] text-[var(--color-dim)]">
                    {chainArchive?.latest_day ? `latest ${chainArchive.latest_day} · ${chainArchive.snapshots} snapshots across ${chainArchive.days} day(s)` : "No chain snapshots yet."}
                  </span>
                </div>
              </div>
            </div>
          )}

          {tab === "persona" && (() => {
            const pcfg = draft.persona || {};
            const pInfo: any = (providers as any)?.[pcfg.provider] || {};
            const models: string[] = Array.from(new Set([
              ...(personaModels || []),
              ...((pInfo.models || []) as string[]),
            ]));
            return (
              <div className="space-y-3">
                <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-[12px] font-semibold flex items-center gap-1.5"><Bot size={13} className="text-[var(--color-gold)]" /> AI Persona · Aarav (senior scalper)</div>
                      <p className="text-[11px] text-[var(--color-dim)] mt-1 leading-relaxed">
                        An independent, token-efficient desk voice shown on its own dashboard card. It receives a compact verified market JSON every 1–2 minutes while the market is open, and gives an experienced human-style advisory read. It cannot place orders, change confidence or affect alerts/autonomous trades.
                      </p>
                    </div>
                    <ToggleRow label="Enabled" checked={!!pcfg.enabled} onChange={(v) => setPersona({ enabled: v })} />
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-3">
                    <label className="block">
                      <span className="label">Persona name</span>
                      <input className="input mt-1 !py-1.5 !text-[11px]" value={pcfg.name || "Aarav"} onChange={(e) => setPersona({ name: e.target.value })} />
                    </label>
                    <label className="block">
                      <span className="label">Provider</span>
                      <select className="select mt-1 !py-1.5 !text-[11px]" value={pcfg.provider || "openai"} onChange={(e) => changePersonaProvider(e.target.value)}>
                        {Object.keys(providers || {}).length === 0 && <option value={pcfg.provider || "openai"}>{pcfg.provider || "openai"}</option>}
                        {Object.entries(providers || {}).map(([id, info]: any) => <option key={id} value={id}>{info.name || id}</option>)}
                      </select>
                    </label>
                    <label className="block">
                      <span className="label">Model</span>
                      <input className="input mt-1 !py-1.5 !text-[11px]" list="persona-models" value={pcfg.model || ""} onChange={(e) => setPersona({ model: e.target.value })} placeholder="select or type model id" />
                      <datalist id="persona-models">{models.map((m) => <option key={m} value={m} />)}</datalist>
                    </label>
                    <label className="block">
                      <span className="label">Base URL</span>
                      <input className="input mt-1 !py-1.5 !text-[11px]" value={pcfg.base_url || ""} onChange={(e) => setPersona({ base_url: e.target.value })} placeholder={pInfo.base_url || "https://…/v1"} />
                    </label>
                    <label className="block md:col-span-2">
                      <span className="label">API key {pcfg.has_key ? "· saved (masked)" : "· not set"}</span>
                      <input className="input mt-1 !py-1.5 !text-[11px]" type="password" value={pcfg.api_key || ""} onChange={(e) => setPersona({ api_key: e.target.value })} placeholder="paste API key (stored locally, masked in API)" />
                    </label>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
                    <NumField label="Update every" suffix="sec" value={pcfg.interval_seconds ?? 120} step={30} onChange={(n) => setPersona({ interval_seconds: Math.max(30, Math.min(600, n)) })} />
                    <NumField label="Max calls / day" value={pcfg.max_calls_per_day ?? 120} step={10} onChange={(n) => setPersona({ max_calls_per_day: Math.max(1, Math.min(500, n)) })} />
                    <NumField label="Max tokens" value={pcfg.max_tokens ?? 420} step={40} onChange={(n) => setPersona({ max_tokens: Math.max(120, Math.min(1200, n)) })} />
                    <NumField label="Temperature" value={pcfg.temperature ?? 0.25} step={0.05} onChange={(n) => setPersona({ temperature: Math.max(0, Math.min(1, n)) })} />
                  </div>
                  <div className="flex flex-wrap items-center gap-3 mt-3">
                    <button className="btn !py-1 !text-[10.5px]" onClick={testPersona} disabled={personaTesting}>
                      {personaTesting ? <Loader2 size={10} className="animate-spin" /> : <PlugZap size={10} />} Test persona
                    </button>
                    <button className="btn btn-ghost !py-1 !text-[10.5px]" onClick={loadPersonaModels}><RefreshCw size={10} /> Load models</button>
                    <ToggleRow label="Only call while market is open" checked={pcfg.only_market_hours !== false} onChange={(v) => setPersona({ only_market_hours: v })} />
                  </div>
                  {personaResult && (
                    <div className={clsx("mt-2 rounded-md border p-2 text-[10.5px] leading-relaxed", personaResult.ok ? "border-[#245233] bg-[#12251a]" : "border-[#5a2a2e] bg-[#2a1416]")}>
                      <b className={personaResult.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>{personaResult.ok ? "PERSONA OK" : "PERSONA FAILED"}</b>
                      {personaResult.latency_ms != null && <span className="text-[var(--color-muted)] num"> · {personaResult.latency_ms} ms</span>}
                      {(personaResult.error || personaResult.note) && <div className="text-[var(--color-muted)] mt-0.5">{personaResult.error || personaResult.note}</div>}
                    </div>
                  )}
                  <div className="mt-2 flex items-start gap-1.5 text-[10.5px] text-[var(--color-dim)]">
                    <ShieldCheck size={11} className="mt-0.5 shrink-0" />
                    <span>Token discipline: compact JSON payload, ~420-token completion cap, one call per interval, daily call cap, cached state for the card; polling the UI never calls the model. Persona output is advisory only and never influences the deterministic engine, alerts or autonomous paper trades.</span>
                  </div>
                </div>
              </div>
            );
          })()}

          {tab === "paper" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <SectionTitle hint="Display and alerts.">Paper & alerts</SectionTitle>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mt-2">
                  <ToggleRow label="Full-screen call alert with sound" checked={!!draft.ui?.sound_alerts} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, sound_alerts: v } })} />
                  <ToggleRow label="Show VWAP" checked={!!draft.ui?.show_vwap} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, show_vwap: v } })} />
                  <ToggleRow label="Show OI walls" checked={!!draft.ui?.show_oi_walls} onChange={(v) => setDraft({ ...draft, ui: { ...draft.ui, show_oi_walls: v } })} />
                </div>
                <div className="mt-3 flex items-center gap-2">
                  <button className="btn !py-1.5 !text-[11px]" onClick={resetDaily}><RotateCcw size={11} /> Reset daily lock</button>
                  <span className="text-[10.5px] text-[var(--color-dim)]">Clears the manual/auto stop for today. Paper only.</span>
                </div>
              </div>
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3 text-[11px] text-[var(--color-muted)] leading-relaxed">
                Every scan — including WAIT probes — is written to <span className="num">data/sessions/&lt;date&gt;/decisions.jsonl</span>, with orders, feed and events in the same folder. Nothing is deleted when you change a profile.
              </div>
            </div>
          )}
          {tab === "update" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div>
                    <div className="text-[12px] font-semibold flex items-center gap-1.5">
                      <RefreshCw size={13} className="text-[var(--color-gold)]" /> App Update
                    </div>
                    <p className="text-[11px] text-[var(--color-dim)] mt-1 leading-relaxed max-w-[560px]">
                      Fetches the latest commits from GitHub for the configured branch, installs dependencies, rebuilds the UI and restarts the API + frontend. Local-only; <b>.env</b>, <b>data/</b> and paper history stay untouched.
                    </p>
                  </div>
                  <button className="btn !py-1.5 !text-[11px]" onClick={() => checkUpdate(true)} disabled={updateChecking || updateStarting || updateJobActive}>
                    {updateChecking ? <Loader2 size={11} className="animate-spin" /> : <RefreshCw size={11} />} Check for updates
                  </button>
                </div>

                {(updateError || updateTransient) && (
                  <div className={clsx(
                    "mt-2 rounded-md border p-2 text-[10.5px] leading-snug",
                    updateError ? "border-[#5a2a2e] bg-[#2a1416] text-[var(--color-down)]" : "border-[#5a3a22] bg-[#1a1712] text-[var(--color-warn)]",
                  )}>
                    {updateError || updateTransient}
                  </div>
                )}

                {!updateInfo ? (
                  <div className="mt-3 flex items-center gap-2 text-[11px] text-[var(--color-dim)]">
                    {updateChecking && <Loader2 size={11} className="animate-spin" />} Reading repository status…
                  </div>
                ) : (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-3">
                      <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                        <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Branch</div>
                        <div className={clsx("text-[12px] font-semibold mt-0.5 num", updateInfo.current_branch === updateInfo.branch ? "text-[var(--color-up)]" : "text-[var(--color-warn)]")}>
                          {updateInfo.current_branch || "—"} {updateInfo.current_branch === updateInfo.branch ? "✓" : `→ needs ${updateInfo.branch}`}
                        </div>
                      </div>
                      <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                        <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Current commit</div>
                        <div className="text-[12px] font-semibold mt-0.5 num">{updateInfo.head_short || "—"}</div>
                      </div>
                      <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                        <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Remote commit</div>
                        <div className={clsx("text-[12px] font-semibold mt-0.5 num", updateInfo.behind > 0 ? "text-[var(--color-gold)]" : "text-[var(--color-muted)]")}>{updateInfo.remote_commit || "—"}</div>
                      </div>
                    </div>

                    <div className={clsx(
                      "mt-3 rounded-md border p-2.5 text-[11px] leading-snug flex items-start gap-2",
                      updateInfo.update_available
                        ? "border-[#5a3a22] bg-[#1a1712] text-[var(--color-warn)]"
                        : updateInfo.ok && updateInfo.clean && updateInfo.current_branch === updateInfo.branch
                          ? "border-[#245233] bg-[#12251a] text-[var(--color-up)]"
                          : "border-[#5a2a2e] bg-[#2a1416] text-[var(--color-down)]",
                    )}>
                      {updateInfo.update_available ? <AlertTriangle size={13} className="mt-0.5 shrink-0" /> : <Check size={13} className="mt-0.5 shrink-0" />}
                      <div>
                        {updateInfo.update_available
                          ? <b>{updateInfo.behind} new commit{updateInfo.behind === 1 ? "" : "s"} available on origin/{updateInfo.branch}</b>
                          : <b>{updateInfo.reason || "No update available."}</b>}
                        {updateInfo.update_available && !updateInfo.can_update && updateInfo.reason && (
                          <div className="text-[10.5px] mt-1 text-[var(--color-down)]">{updateInfo.reason}</div>
                        )}
                        {updateInfo.fetch_error && <div className="text-[10.5px] mt-1 text-[var(--color-down)]">Fetch error: {updateInfo.fetch_error}</div>}
                      </div>
                    </div>

                    {!!(updateInfo.commits || []).length && (
                      <div className="mt-2 rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                        <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)] mb-1">Incoming commits</div>
                        <div className="space-y-0.5 max-h-[150px] overflow-y-auto">
                          {(updateInfo.commits || []).map((line: string, i: number) => (
                            <div key={i} className="text-[10.5px] text-[var(--color-muted)] leading-snug flex gap-1.5">
                              <span className="text-[var(--color-gold)]">•</span><span className="num break-all">{line}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {updateInfo.remote_url && (
                      <div className="mt-2 text-[10px] text-[var(--color-dim)] truncate num">origin: {updateInfo.remote_url}</div>
                    )}

                    <div className="mt-3 flex items-center gap-2 flex-wrap">
                      <button
                        className="btn btn-primary !py-1.5 !text-[11px]"
                        onClick={startAppUpdate}
                        disabled={!updateInfo.can_update || updateChecking || updateStarting || updateJobActive}
                      >
                        {updateStarting || updateJobActive
                          ? <Loader2 size={11} className="animate-spin" />
                          : !updateInfo.can_update && updateJobState === "complete"
                            ? <Check size={11} />
                            : <RefreshCw size={11} />}
                        {updateStarting || updateJobActive
                          ? "Updating…"
                          : updateInfo.can_update
                            ? "Update & Restart"
                            : updateInfo.update_available
                              ? "Update blocked"
                              : updateJobState === "complete"
                                ? "Updated"
                                : "Up to date"}
                      </button>
                      <span className="text-[10px] text-[var(--color-dim)] leading-snug max-w-[430px]">
                        Fast-forward only. Requires a clean tracked tree on <b>{updateInfo.branch || "experimental"}</b>. If the build fails, the updater reports the error and does not restart.
                      </span>
                    </div>
                  </>
                )}
              </div>

              {updateInfo?.job && (
                <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="text-[11.5px] font-semibold flex items-center gap-2">
                      {updateJobActive && <Loader2 size={12} className="animate-spin text-[var(--color-gold)]" />}
                      {updateJobState === "complete" && <Check size={12} className="text-[var(--color-up)]" />}
                      {updateJobState === "failed" && <AlertTriangle size={12} className="text-[var(--color-down)]" />}
                      Update job {updateInfo.job.job_id ? `#${updateInfo.job.job_id}` : ""}
                    </div>
                    <Chip tone={updateJobState === "complete" ? "up" : updateJobState === "failed" ? "down" : "warn"}>
                      {String(updateJobState || "idle").toUpperCase()}
                    </Chip>
                  </div>
                  <div className="text-[10.5px] text-[var(--color-muted)] mt-1 leading-snug">
                    <b className="num">{updateInfo.job.stage || "—"}</b> · {updateInfo.job.message || "—"}
                  </div>
                  {updateInfo.job.before_commit && (
                    <div className="text-[10px] text-[var(--color-dim)] mt-0.5 num">
                      {updateInfo.job.before_commit} → {updateInfo.job.target_commit || updateInfo.job.current_commit || "—"}
                      {updateInfo.job.started_at ? ` · started ${updateInfo.job.started_at}` : ""}
                      {updateInfo.job.finished_at ? ` · finished ${updateInfo.job.finished_at}` : ""}
                    </div>
                  )}
                  {updateInfo.job.error && (
                    <div className="mt-2 rounded-md border border-[#5a2a2e] bg-[#2a1416] p-2 text-[10.5px] text-[var(--color-down)] leading-snug">
                      {updateInfo.job.error}
                    </div>
                  )}
                  <div className="mt-2">
                    <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)] mb-1">Updater log (tail)</div>
                    <pre className="max-h-[190px] overflow-auto rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2 text-[9.5px] leading-relaxed text-[var(--color-muted)] whitespace-pre-wrap break-words">
                      {(updateInfo.log_tail || []).length ? (updateInfo.log_tail || []).join("\n") : "No updater log yet."}
                    </pre>
                  </div>
                </div>
              )}

              <div className="rounded-lg border border-[var(--color-line)] bg-[#17171b] p-3 text-[10.5px] text-[var(--color-dim)] leading-relaxed flex items-start gap-2">
                <ShieldCheck size={13} className="mt-0.5 shrink-0 text-[var(--color-up)]" />
                <span>
                  Safety: endpoint is localhost-only, requires a confirmation header, refuses dirty tracked files or diverged branches, and never touches ignored local data (<b>.env</b>, <b>data/</b>, databases, logs). Page reloads automatically after the restarted server becomes healthy.
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--color-line)]">
          <div className="hidden sm:flex text-[10.5px] text-[var(--color-dim)] items-center gap-1"><KeyRound size={10} /> Paper only · keys stay local</div>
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
