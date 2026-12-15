"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, Check, Database, KeyRound, Loader2, PlugZap, RefreshCw, RotateCcw,
  Save, Settings2, ShieldCheck, X, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { activePreset, PRESETS } from "@/lib/presets";
import { Chip, SectionTitle, Spinner, Tip } from "./ui/Bits";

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

const DOC_WINDOWS = [["09:25", "11:15"], ["13:30", "15:00"]];
const ALL_DAY = [["09:25", "15:00"]];

export default function SettingsModal() {
  const {
    settingsOpen, setSettingsOpen, settings, saveSettings, fetchState, snapshot,
    resetDaily, upstoxLoginUrl, testUpstox, chainArchive, fetchChainArchive, captureChain, applyPreset,
  } = useStore();
  const [tab, setTab] = useState<"strategy" | "data" | "paper">("strategy");
  const [draft, setDraft] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const [upstoxTesting, setUpstoxTesting] = useState(false);
  const [upstoxConnecting, setUpstoxConnecting] = useState(false);
  const [upstoxResult, setUpstoxResult] = useState<any>(null);
  const [capturingChain, setCapturingChain] = useState(false);
  const draftInitialized = useRef(false);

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

  const risk = draft.risk || {};
  const active = activePreset(risk);
  const allDay = JSON.stringify(risk.scalp_windows) === JSON.stringify(ALL_DAY);

  function setRisk(patch: Record<string, any>) {
    setDraft((d: any) => ({ ...d, risk: { ...d.risk, ...patch } }));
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
    const ok = await saveSettings({ risk: draft.risk, broker: draft.broker, ui: draft.ui });
    setSaving(false);
    if (ok) {
      setSettingsOpen(false);
      fetchState({ silent: true });
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center bg-black/70 backdrop-blur-sm p-4 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setSettingsOpen(false); }}>
      <div className="w-full max-w-[820px] rounded-xl border border-[var(--color-line2)] bg-[#111114] shadow-2xl">
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-line)]">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-md bg-[#1e1e24] border border-[var(--color-line)] flex items-center justify-center"><Settings2 size={15} className="text-[var(--color-gold)]" /></div>
            <div>
              <div className="display text-[22px] leading-none">Settings</div>
              <div className="text-[10.5px] text-[var(--color-dim)] mt-1">Profile, scalp engine, risk, feed and paper controls.</div>
            </div>
          </div>
          <button className="btn btn-ghost !p-1.5" onClick={() => setSettingsOpen(false)} aria-label="Close settings"><X size={16} /></button>
        </div>

        <div className="flex items-center gap-1 px-4 pt-2 border-b border-[var(--color-line)]">
          {[
            { id: "strategy", label: "Strategy & Risk", icon: <ShieldCheck size={12} /> },
            { id: "data", label: "Data & Feed", icon: <Database size={12} /> },
            { id: "paper", label: "Paper & Alerts", icon: <KeyRound size={12} /> },
          ].map((t) => (
            <button key={t.id} onClick={() => setTab(t.id as any)} className={clsx("px-3 py-2 text-[11.5px] font-semibold flex items-center gap-1.5 border-b-2", tab === t.id ? "text-[var(--color-fg)] border-[var(--color-gold)]" : "text-[var(--color-dim)] border-transparent")}>
              {t.icon}{t.label}
            </button>
          ))}
        </div>

        <div className="p-4 max-h-[calc(100vh-220px)] overflow-y-auto">
          {tab === "strategy" && (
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
                      <option value="all">All day · 09:25–15:00</option>
                      <option value="doc">Doc windows · 09:25–11:15 + 13:30–15:00</option>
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
                  <div className="text-[9.5px] leading-snug text-[var(--color-dim)] col-span-2 md:col-span-4">SANYAM research: morning dip reversal holds ~2h; afternoon drive holds into the close. Wide stop, one lot, paper only.</div>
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
                <div className="flex items-center gap-2 mt-3 flex-wrap rounded-md border border-[#5a3a22] bg-[#1a1712] p-2">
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
                  <div><label className="label">API key / client ID</label><input className="input mt-1" type="password" value={draft.broker?.api_key || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, provider: "upstox", api_key: e.target.value } })} placeholder="stored locally, masked" /></div>
                  <div><label className="label">API secret</label><input className="input mt-1" type="password" value={draft.broker?.api_secret || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, api_secret: e.target.value } })} placeholder="stored locally, masked" /></div>
                  <div><label className="label">Redirect URI</label><input className="input num mt-1" value={draft.broker?.redirect_uri || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, redirect_uri: e.target.value } })} /></div>
                  <div><label className="label">Access token</label><input className="input mt-1" type="password" value={draft.broker?.access_token || ""} onChange={(e) => setDraft({ ...draft, broker: { ...draft.broker, access_token: e.target.value } })} placeholder="paste fresh token or use Connect" /></div>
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
