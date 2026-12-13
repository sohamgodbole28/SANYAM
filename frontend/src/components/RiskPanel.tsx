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
  { name: "Baseline", context_mode: false, min_confluence: 6, sl_pct: 12, target_pct: 20, context_adjust: true, sentiment_gate: true },
  { name: "Balanced", context_mode: true, min_confluence: 8, sl_pct: 12, target_pct: 20, context_adjust: true, sentiment_gate: true },
  { name: "Max-profit", context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 25, context_adjust: true, sentiment_gate: true },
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
          Balanced requires 8/12 independent confluence checks. Max-profit adds a 10% stop and 25% target; it is research-tuned on a small sample.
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
          <NumField label="Net target" suffix="%" value={draft.target_pct} step={1} onChange={(n) => setDraft({ ...draft, target_pct: n })} hint="after fees" />
          <NumField label="Stop loss" suffix="%" value={draft.sl_pct} step={1} onChange={(n) => setDraft({ ...draft, sl_pct: n })} hint="ATR-blended" />
        </div>

        <button className="btn w-full mt-2 !text-[11px] !py-1.5" onClick={() => setAdvanced((v) => !v)}>
          {advanced ? <X size={11} /> : <Wallet size={11} />} {advanced ? "Hide" : "Advanced"} execution gates
        </button>

        {advanced && (
          <div className="grid grid-cols-2 gap-2 mt-2 rounded-md border border-[var(--color-line)] bg-[#111114] p-2">
            <NumField label="Min confidence" suffix="/100" value={draft.min_confidence} step={1} onChange={(n) => setDraft({ ...draft, min_confidence: n })} />
            <NumField label="Min premium" prefix="₹" value={draft.min_premium} step={5} onChange={(n) => setDraft({ ...draft, min_premium: n })} />
            <NumField label="Level band" suffix="pts" value={draft.proximity_points} step={5} onChange={(n) => setDraft({ ...draft, proximity_points: n })} />
            <NumField label="Max spread" suffix="%" value={draft.max_spread_pct} step={0.1} onChange={(n) => setDraft({ ...draft, max_spread_pct: n })} />
            <NumField label="Max lots" value={draft.max_lots} step={1} onChange={(n) => setDraft({ ...draft, max_lots: n })} />
            <NumField label="Min confluence" suffix="/12" value={draft.min_confluence ?? 6} step={1} onChange={(n) => setDraft({ ...draft, min_confluence: n })} />
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.context_mode} onChange={(e) => setDraft({ ...draft, context_mode: e.target.checked })} className="accent-[#22c55e]" />
              MTF gate
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.sentiment_gate} onChange={(e) => setDraft({ ...draft, sentiment_gate: e.target.checked })} className="accent-[#22c55e]" />
              Sentiment veto
            </label>
            <label className="flex items-end gap-1.5 pb-1.5 text-[11px] text-[var(--color-muted)]">
              <input type="checkbox" checked={!!draft.allow_opening_range} onChange={(e) => setDraft({ ...draft, allow_opening_range: e.target.checked })} className="accent-[#22c55e]" />
              ORB entries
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
