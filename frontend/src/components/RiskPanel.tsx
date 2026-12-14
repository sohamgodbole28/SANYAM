"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertOctagon, Check, Lock, RefreshCcw, RotateCcw, Shield, Wallet, X } from "lucide-react";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Progress, SectionTitle } from "./ui/Bits";
import clsx from "clsx";

const PRESETS = [
  { name: "Conservative", capital: 50000, budget: 50000, max_loss_per_trade: 1500, daily_max_loss: 4000, target_pct: 15, sl_pct: 10 },
  { name: "Balanced", capital: 100000, budget: 100000, max_loss_per_trade: 3000, daily_max_loss: 8000, target_pct: 20, sl_pct: 12 },
  { name: "Aggressive", capital: 200000, budget: 200000, max_loss_per_trade: 6000, daily_max_loss: 15000, target_pct: 25, sl_pct: 15 },
];

const STRATEGY_PRESETS = [
  { name: "Lab best", scalp_target_points: 20, scalp_sl_points: 12, scalp_max_lots: 1, scalp_min_adx: 20, scalp_min_atr: 12, scalp_timeframe: "5m", scalp_htf_filter: true, scalp_windows: [["09:25", "15:00"]] },
  { name: "Doc 17/9", scalp_target_points: 17, scalp_sl_points: 9, scalp_max_lots: 1, scalp_min_adx: 20, scalp_min_atr: 12, scalp_timeframe: "5m", scalp_htf_filter: false, scalp_windows: [["09:25", "11:15"], ["13:30", "15:00"]] },
  { name: "Scalp wide", scalp_target_points: 20, scalp_sl_points: 15, scalp_max_lots: 1, scalp_min_adx: 20, scalp_min_atr: 12, scalp_timeframe: "5m", scalp_htf_filter: true, scalp_windows: [["09:25", "15:00"]] },
];

function NumField({ label, value, onChange, prefix, suffix, step = 1, hint }: {
  label: string; value: number; onChange: (n: number) => void;
  prefix?: string; suffix?: string; step?: number; hint?: string;
}) {
  return (
    <label className="block">
      <span className="label flex items-center justify-between">{label}{hint && <span className="normal-case tracking-normal text-[10.5px] text-[var(--color-dim)]">{hint}</span>}</span>
      <div className="relative mt-1">
        {prefix && <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[12px] text-[var(--color-dim)]">{prefix}</span>}
        <input
          type="number"
          className={clsx("input num", prefix && "!pl-6", suffix && "!pr-7")}
          value={Number.isFinite(value) ? value : 0}
          step={step}
          onChange={(e) => onChange(Number(e.target.value))}
        />
        {suffix && <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[var(--color-dim)]">{suffix}</span>}
      </div>
    </label>
  );
}

export default function RiskPanel() {
  const { settings, daily, saveRisk, resetDaily, latestSignal, signals, paperTrades, setDrawer } = useStore();
  const risk = settings?.risk;
  const [draft, setDraft] = useState<any>(risk);
  const [advanced, setAdvanced] = useState(false);

  useEffect(() => { if (risk) setDraft(risk); }, [risk]);

  const dirty = useMemo(() => {
    if (!risk || !draft) return false;
    const d: any = draft;
    const r: any = risk;
    const val = (x: any) => (typeof x === "boolean" ? (x ? 1 : 0) : Number(x ?? 0));
    return ["capital", "budget", "max_loss_per_trade", "daily_max_loss", "target_pct", "sl_pct", "min_confidence", "min_premium", "proximity_points", "max_spread_pct", "max_lots", "allow_opening_range", "context_mode", "min_confluence", "context_adjust", "sentiment_gate"]
      .some((k) => val(d[k]) !== val(r[k]));
  }, [draft, risk]);

  if (!risk || !draft) {
    return <aside className="panel p-3 w-[290px] shrink-0"><div className="text-[var(--color-dim)] text-[12px]">Loading risk engine…</div></aside>;
  }

  const pnl = daily?.pnl_today ?? 0;
  const cap = daily?.daily_max_loss ?? risk.daily_max_loss;
  const usedPct = cap > 0 ? Math.max(0, (-pnl / cap) * 100) : 0;
  const remaining = cap + pnl;
  const contract = (latestSignal || signals[0])?.contract;
  const openCount = paperTrades.filter((t) => t.status === "OPEN").length;

  return (
    <aside className="panel p-3 w-[290px] shrink-0 flex flex-col gap-3 overflow-y-auto max-h-full h-full min-h-0">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Shield size={14} className="text-[var(--color-up)]" />
          <h2 className="text-[13px] font-bold tracking-wide">RISK GUARD</h2>
        </div>
        <Chip tone={daily?.locked ? "down" : "up"}>{daily?.locked ? <><Lock size={9} /> LOCKED</> : <><Check size={9} /> ARMED</>}</Chip>
      </div>

      <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-[var(--color-dim)]">DAILY P&L</span>
          <span className={clsx("num font-bold", pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(pnl, 0)}</span>
        </div>
        <div className="mt-1.5"><Progress value={Math.max(-pnl, 0)} max={cap} tone={usedPct > 75 ? "down" : usedPct > 40 ? "warn" : "up"} height={5} /></div>
        <div className="flex justify-between mt-1.5 text-[11px] text-[var(--color-dim)] num">
          <span>Risk used {Math.min(100, usedPct).toFixed(0)}%</span>
          <span>Buffer left {fmt.inr(Math.max(remaining, 0))}</span>
        </div>
        {daily?.locked && (
          <div className="mt-2 rounded-md border border-[#5a2a2e] bg-[#2a1416] p-2">
            <div className="flex items-start gap-1.5 text-[11.5px] text-[var(--color-down)]">
              <AlertOctagon size={13} className="mt-0.5 shrink-0" />
              <span>Daily loss cap hit. New buy signals are locked by the risk gate.</span>
            </div>
            <button className="btn btn-danger w-full mt-2 !py-1 !text-[11px]" onClick={resetDaily}>
              <RotateCcw size={11} /> Reset Daily Lock
            </button>
          </div>
        )}
      </div>

      <div>
        <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">MTF + sentiment</span>}>Strategy engine</SectionTitle>
        <div className="grid grid-cols-3 gap-1 mb-2">
          {STRATEGY_PRESETS.map((p) => (
            <button
              key={p.name}
              className="rounded-md border border-[var(--color-line)] bg-[#17171b] hover:border-[#7a3a1f] px-1 py-1.5 text-[10.5px] font-semibold text-[var(--color-muted)] hover:text-white transition"
              onClick={() => setDraft({ ...draft, ...p })}
            >{p.name}</button>
          ))}
        </div>
        <div className="text-[10.5px] text-[var(--color-dim)] leading-snug mb-2">
          Scalp mode: 5m 9/21 EMA pullback + VWAP + ADX &gt; 20 + RSI 60/40 + ATR ≥ 12. The lab profile trades 09:25–15:00 with a 15m HTF filter, +20 premium target and a 12-point stop (the document's 17/9 is still available).
        </div>

        <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">₹ / % presets</span>}>Position sizing</SectionTitle>
        <div className="grid grid-cols-3 gap-1 mb-2">
          {PRESETS.map((p) => (
            <button
              key={p.name}
              className="rounded-md border border-[var(--color-line)] bg-[#17171b] hover:border-[#7a3a1f] px-1 py-1.5 text-[10.5px] font-semibold text-[var(--color-muted)] hover:text-white transition"
              onClick={() => setDraft({ ...draft, ...p })}
            >{p.name}</button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-2">
          <NumField label="Capital" prefix="₹" value={draft.capital} step={5000} onChange={(n) => setDraft({ ...draft, capital: n })} />
          <NumField label="Per-trade budget" prefix="₹" value={draft.budget} step={5000} onChange={(n) => setDraft({ ...draft, budget: n })} />
          <NumField label="Max loss / trade" prefix="₹" value={draft.max_loss_per_trade} step={500} onChange={(n) => setDraft({ ...draft, max_loss_per_trade: n })} />
          <NumField label="Daily max loss" prefix="₹" value={draft.daily_max_loss} step={500} onChange={(n) => setDraft({ ...draft, daily_max_loss: n })} />
          <NumField label="Target" suffix="pts" value={draft.scalp_target_points ?? 17} step={1} onChange={(n) => setDraft({ ...draft, scalp_target_points: n })} hint="premium points" />
          <NumField label="Stop" suffix="pts" value={draft.scalp_sl_points ?? 9} step={1} onChange={(n) => setDraft({ ...draft, scalp_sl_points: n })} hint="capped 8–10" />
        </div>

        <button className="btn w-full mt-2 !text-[11px] !py-1.5" onClick={() => setAdvanced((v) => !v)}>
          {advanced ? <X size={11} /> : <Wallet size={11} />} {advanced ? "Hide" : "Advanced"} execution gates
        </button>

        {advanced && (
          <div className="grid grid-cols-2 gap-2 mt-2 rounded-md border border-[var(--color-line)] bg-[#111114] p-2">
            <NumField label="Min confidence" suffix="/100" value={draft.min_confidence} step={1} onChange={(n) => setDraft({ ...draft, min_confidence: n })} />
            <NumField label="Min premium" prefix="₹" value={draft.min_premium} step={5} onChange={(n) => setDraft({ ...draft, min_premium: n })} />
            <NumField label="Min ADX" value={draft.scalp_min_adx ?? 20} step={1} onChange={(n) => setDraft({ ...draft, scalp_min_adx: n })} />
            <NumField label="Min ATR" suffix="pts" value={draft.scalp_min_atr ?? 12} step={1} onChange={(n) => setDraft({ ...draft, scalp_min_atr: n })} />
            <NumField label="Min delta" value={draft.scalp_min_delta ?? 0.5} step={0.05} onChange={(n) => setDraft({ ...draft, scalp_min_delta: n })} />
            <NumField label="Max delta" value={draft.scalp_max_delta ?? 0.65} step={0.05} onChange={(n) => setDraft({ ...draft, scalp_max_delta: n })} />
            <NumField label="Max lots" value={draft.scalp_max_lots ?? 1} step={1} onChange={(n) => setDraft({ ...draft, scalp_max_lots: n })} />
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <span className="whitespace-nowrap">Scalp TF</span>
              <select className="input !py-1 !text-[11px]" value={draft.scalp_timeframe || "5m"} onChange={(e) => setDraft({ ...draft, scalp_timeframe: e.target.value })}>
                <option value="1m">1m</option>
                <option value="3m">3m</option>
                <option value="5m">5m</option>
              </select>
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.scalp_htf_filter} onChange={(e) => setDraft({ ...draft, scalp_htf_filter: e.target.checked })} className="accent-[#22c55e]" />
              15m HTF filter
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={draft.scalp_allow_long !== false} onChange={(e) => setDraft({ ...draft, scalp_allow_long: e.target.checked })} className="accent-[#22c55e]" />
              Longs
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={draft.scalp_allow_short !== false} onChange={(e) => setDraft({ ...draft, scalp_allow_short: e.target.checked })} className="accent-[#22c55e]" />
              Shorts
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={draft.scalp_breakout_enabled !== false} onChange={(e) => setDraft({ ...draft, scalp_breakout_enabled: e.target.checked })} className="accent-[#22c55e]" />
              Breakout
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={draft.scalp_pullback_enabled !== false} onChange={(e) => setDraft({ ...draft, scalp_pullback_enabled: e.target.checked })} className="accent-[#22c55e]" />
              Pullback
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.scalp_orb_enabled} onChange={(e) => setDraft({ ...draft, scalp_orb_enabled: e.target.checked })} className="accent-[#22c55e]" />
              ORB
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.scalp_vwap_enabled} onChange={(e) => setDraft({ ...draft, scalp_vwap_enabled: e.target.checked })} className="accent-[#22c55e]" />
              VWAP reclaim
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.scalp_midday_box_enabled} onChange={(e) => setDraft({ ...draft, scalp_midday_box_enabled: e.target.checked })} className="accent-[#22c55e]" />
              Midday box
            </label>
          </div>
        )}

        <button
          className={clsx("btn w-full mt-2 !text-[12px]", dirty ? "btn-primary" : "")}
          disabled={!dirty}
          onClick={() => saveRisk(draft)}
        >
          <RefreshCcw size={12} /> {dirty ? "Apply & Recalculate Sizing" : "Sizing up to date"}
        </button>
      </div>

      <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2.5">
        <SectionTitle>Active exposure</SectionTitle>
        {contract ? (
          <div className="space-y-1">
            <div className="text-[12px] font-semibold">{contract.contract_label}</div>
            <div className="flex justify-between text-[11px]"><span className="text-[var(--color-dim)]">Lots / Qty</span><span className="num">{contract.lots} × 65 = {contract.quantity}</span></div>
            <div className="flex justify-between text-[11px]"><span className="text-[var(--color-dim)]">Deployed</span><span className="num">{fmt.inr(contract.deployed_capital)}</span></div>
            <div className="flex justify-between text-[11px]"><span className="text-[var(--color-dim)]">Max loss</span><span className="num text-[var(--color-down)]">{fmt.inr(contract.max_loss)}</span></div>
            <div className="flex justify-between text-[11px]"><span className="text-[var(--color-dim)]">Net target</span><span className="num text-[var(--color-up)]">{fmt.inr(contract.target.net_profit)} ({fmt.num(contract.target.net_pct, 1)}%)</span></div>
          </div>
        ) : (
          <div className="text-[11.5px] text-[var(--color-dim)]">No actionable contract. The sizing engine will fill this when a setup clears all gates.</div>
        )}
        <div className="mt-2 flex items-center justify-between text-[11px] text-[var(--color-dim)]">
          <span>Open paper trades</span><button className="text-[var(--color-info)] hover:underline" onClick={() => setDrawer(true, "lab")}>{openCount} →</button>
        </div>
      </div>

      <div className="mt-auto rounded-md border border-[var(--color-line)] bg-[#111114] p-2 text-[11px] leading-relaxed text-[var(--color-dim)]">
        <div className="flex items-center gap-1 text-[var(--color-muted)] font-semibold mb-1"><Shield size={10} /> Charge-aware math</div>
        Lot size <b className="text-[var(--color-fg)]">65</b>. Budget and risk both cap lots: <span className="num">min(⌊budget ÷ premium×65⌋, ⌊maxLoss ÷ SLpts×65⌋)</span>.
        Net targets include brokerage, NSE txn, SEBI, STT, stamp, IPFT and 18% GST.
      </div>
    </aside>
  );
}
