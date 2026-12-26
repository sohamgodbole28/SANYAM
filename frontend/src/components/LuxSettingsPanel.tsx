"use client";

import { Activity, Clock3, Layers, RotateCcw, ShieldCheck, Target } from "lucide-react";
import clsx from "clsx";
import type { Dispatch, ReactNode, SetStateAction } from "react";

const LUX_DEFAULTS: Record<string, any> = {
  timeframe: "5m",
  htf: "15m",
  internal_length: 2,
  swing_length: 3,
  atr_period: 14,
  internal_structure: true,
  swing_structure: true,
  show_internal_bos: true,
  show_internal_choch: true,
  show_swing_bos: true,
  show_swing_choch: true,
  confluence_filter: true,
  min_confluence_checks: 2,
  tier_a_min: 75.0,
  tier_b_min: 60.0,
  tier_c_min: 45.0,
  auto_min_quality: 55.0,
  weights: {
    swing_structure: 16,
    internal_structure: 14,
    colored_candles: 6,
    premium_discount: 12,
    order_block: 18,
    fair_value_gap: 12,
    equal_highs_lows: 5,
    mtf_levels: 9,
    risk_reward_room: 8,
  },
  internal_order_blocks: true,
  swing_order_blocks: true,
  swing_order_blocks_max: 3,
  ob_filter: "atr",
  ob_atr_min: 0.35,
  ob_mitigation: "high_low",
  ob_max_age_bars: 60,
  equal_highs_lows: true,
  equal_bar_confirm: 5,
  equal_sensitivity: 0.15,
  fvg: true,
  fvg_auto_threshold: true,
  fvg_atr_min: 0.20,
  fvg_extend_bars: 1,
  mtf_highs_lows: true,
  mtf_include: ["daily", "weekly", "monthly"],
  premium_discount: true,
  mode: "day",
  swing_min_rr: 3.0,
  min_rr: 2.0,
  min_confidence: 60.0,
  max_stop_atr: 2.6,
  min_stop_atr: 0.35,
  event_recent_bars: 4,
  entry_windows: [["09:25", "15:20"]],
  max_spread_pct: 1.5,
  min_premium: 55.0,
  delta_min: 0.45,
  delta_max: 0.70,
  max_stop_points: 60.0,
  target_expiry_itm_after: "13:00",
};

const WEIGHT_LABELS: [string, string][] = [
  ["swing_structure", "Swing structure"],
  ["internal_structure", "Internal structure"],
  ["colored_candles", "Coloured trend"],
  ["premium_discount", "Premium / discount"],
  ["order_block", "Order block"],
  ["fair_value_gap", "Fair value gap"],
  ["equal_highs_lows", "Equal highs/lows"],
  ["mtf_levels", "MTF highs/lows"],
  ["risk_reward_room", "R:R room"],
];

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v));
}

function Card({ title, icon, right, children, hint }: {
  title: string; icon?: ReactNode; right?: ReactNode; children: ReactNode; hint?: string;
}) {
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[var(--color-panel2)] p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-[var(--color-fg)]">
            {icon}{title}
          </div>
          {hint && <div className="mt-0.5 text-[10.5px] leading-snug text-[var(--color-dim)]">{hint}</div>}
        </div>
        {right}
      </div>
      {children}
    </div>
  );
}

function LNum({ label, value, onChange, min, max, step = 1, prefix, suffix, hint, disabled }: {
  label: string; value: any; onChange: (n: number) => void;
  min?: number; max?: number; step?: number; prefix?: string; suffix?: string; hint?: string; disabled?: boolean;
}) {
  return (
    <label className={clsx("block", disabled && "opacity-50")}>
      <span className="flex items-center justify-between gap-1">
        <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[var(--color-dim)]">{label}</span>
        {hint && <span className="normal-case tracking-normal text-[9.5px] text-[var(--color-dim)]">{hint}</span>}
      </span>
      <div className="relative mt-1">
        {prefix && <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10.5px] text-[var(--color-dim)]">{prefix}</span>}
        <input
          type="number"
          step={step}
          min={min}
          max={max}
          disabled={disabled}
          value={value ?? ""}
          onChange={(e) => {
            let n = Number(e.target.value);
            if (!Number.isFinite(n)) n = 0;
            if (min != null) n = Math.max(min, n);
            if (max != null) n = Math.min(max, n);
            onChange(n);
          }}
          className={clsx("input num !py-1.5 !text-[11.5px]", prefix && "!pl-6", suffix && "!pr-10")}
        />
        {suffix && <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[10px] text-[var(--color-dim)]">{suffix}</span>}
      </div>
    </label>
  );
}

function LSelect({ label, value, onChange, options, hint }: {
  label: string; value: string; onChange: (v: string) => void;
  options: { value: string; label: string }[]; hint?: string;
}) {
  return (
    <label className="block">
      <span className="flex items-center justify-between gap-1">
        <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[var(--color-dim)]">{label}</span>
        {hint && <span className="text-[9.5px] normal-case tracking-normal text-[var(--color-dim)]">{hint}</span>}
      </span>
      <select className="select mt-1 !py-1.5 !text-[11.5px]" value={value || ""} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

function LToggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      title={hint}
      className={clsx(
        "flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-left text-[11px] font-medium transition-colors",
        checked ? "border-emerald-700/60 bg-emerald-950/35 text-emerald-200" : "border-[var(--color-line)] bg-[var(--color-panel)] text-[var(--color-muted)] hover:border-[var(--color-line2)]",
      )}
    >
      <span className={clsx("relative h-4 w-7 shrink-0 rounded-full transition-colors", checked ? "bg-emerald-500" : "bg-[#3a3d46]")}>
        <span className={clsx("absolute top-0.5 h-3 w-3 rounded-full bg-white transition-all", checked ? "left-3.5" : "left-0.5")} />
      </span>
      <span>{label}</span>
    </button>
  );
}

function TimeInput({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="block">
      <span className="text-[9.5px] uppercase tracking-[0.08em] text-[var(--color-dim)]">{label}</span>
      <input type="time" className="input num mt-0.5 !py-1 !text-[11px]" value={value || ""} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export default function LuxSettingsPanel({ draft, setDraft }: {
  draft: any;
  setDraft: Dispatch<SetStateAction<any>>;
}) {
  const stored = draft.engine?.luxalgo || {};
  const lux: Record<string, any> = { ...LUX_DEFAULTS, ...stored, weights: { ...LUX_DEFAULTS.weights, ...(stored.weights || {}) } };
  const risk = draft.risk || {};
  const weights = lux.weights;

  function setLux(patch: Record<string, any>) {
    setDraft((d: any) => ({
      ...d,
      engine: {
        ...(d.engine || {}),
        mode: "luxalgo",
        luxalgo: { ...(d.engine?.luxalgo || {}), ...patch },
      },
    }));
  }

  function setRisk(patch: Record<string, any>) {
    setDraft((d: any) => ({ ...d, risk: { ...(d.risk || {}), ...patch } }));
  }

  function setWeight(key: string, value: number) {
    setLux({ weights: { ...weights, [key]: value } });
  }

  const windows: [string, string][] = Array.isArray(lux.entry_windows) && lux.entry_windows.length
    ? lux.entry_windows.map((w: any) => [String(w?.[0] || "09:25"), String(w?.[1] || "15:20")])
    : [["09:25", "15:20"]];
  const mtfInclude: string[] = Array.isArray(lux.mtf_include) ? lux.mtf_include : ["daily", "weekly", "monthly"];
  const weightTotal = WEIGHT_LABELS.reduce((sum, [k]) => sum + Number(weights?.[k] ?? 0), 0);

  function setWindow(idx: number, pos: 0 | 1, value: string) {
    const next = windows.map((w, i) => i === idx ? (pos === 0 ? [value, w[1]] : [w[0], value]) : w);
    setLux({ entry_windows: next });
  }

  function toggleMtf(key: string) {
    const next = mtfInclude.includes(key) ? mtfInclude.filter((k) => k !== key) : [...mtfInclude, key];
    setLux({ mtf_include: next });
  }

  const tierA = Number(lux.tier_a_min ?? 75);
  const tierB = Number(lux.tier_b_min ?? 60);
  const tierC = Number(lux.tier_c_min ?? 45);
  const minScore = Number(lux.min_confidence ?? 60);
  const minChecks = Number(lux.min_confluence_checks ?? 2);
  const autoFloor = Number(lux.auto_min_quality ?? 55);

  return (
    <div className="space-y-3">
      {/* Summary banner */}
      <div className="rounded-xl border border-[#2f6f55] bg-[#0f2a22] p-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-1.5 text-[12.5px] font-bold text-[#6ee7b7]">
              <Activity size={14} /> LuxAlgo SMC engine settings
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-zinc-300">
              These settings apply only to LuxAlgo SMC mode and are stored separately from Sanyam. Adjust every engine parameter and minimum threshold here, then click <b>Save settings</b> to rescan with the new rules.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setLux(clone(LUX_DEFAULTS))}
            className="btn shrink-0 !py-1.5 !text-[10.5px]"
            title="Restore all LuxAlgo SMC parameters and minimum thresholds to defaults"
          >
            <RotateCcw size={11} /> Reset Lux defaults
          </button>
        </div>
        <div className="mt-2 flex flex-wrap gap-1.5 text-[10.5px] text-zinc-300">
          <span className="rounded-full border border-[#2f6f55] bg-[#0a1b16] px-2 py-0.5">Call: score ≥ <b className="num">{minScore}</b> · ≥ <b className="num">{minChecks}</b> checks · tier A/B</span>
          <span className="rounded-full border border-[#2f6f55] bg-[#0a1b16] px-2 py-0.5">Auto paper: tier A/B · quality &gt; <b className="num">{autoFloor}</b></span>
          <span className="rounded-full border border-[#30323a] bg-[#15161a] px-2 py-0.5">Tier cutoffs: A ≥ {tierA} · B ≥ {tierB} · C ≥ {tierC}</span>
        </div>
      </div>

      {/* Thresholds */}
      <Card
        title="Call & auto-trade minimums"
        icon={<ShieldCheck size={13} className="text-[#6ee7b7]" />}
        hint="These are the hard minimum levels for issuing a Lux call and for autonomous paper entry."
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LNum label="Call min score" suffix="/100" min={0} max={100} step={1} value={lux.min_confidence} onChange={(n) => setLux({ min_confidence: n })} />
          <LNum label="Min confluence checks" suffix="/9" min={0} max={9} step={1} value={lux.min_confluence_checks} onChange={(n) => setLux({ min_confluence_checks: Math.round(n) })} />
          <LNum label="Auto-entry min quality" suffix="/100" min={0} max={100} step={1} value={lux.auto_min_quality} onChange={(n) => setLux({ auto_min_quality: n })} hint="strictly greater" />
          <div className="flex items-end">
            <LToggle label="Confluence filter" checked={!!lux.confluence_filter} onChange={(v) => setLux({ confluence_filter: v })} hint="Require the minimum number of passing checks" />
          </div>
          <LNum label="Tier A min score" suffix="/100" min={0} max={100} step={1} value={lux.tier_a_min} onChange={(n) => setLux({ tier_a_min: n })} />
          <LNum label="Tier B min score" suffix="/100" min={0} max={100} step={1} value={lux.tier_b_min} onChange={(n) => setLux({ tier_b_min: n })} />
          <LNum label="Tier C min score" suffix="/100" min={0} max={100} step={1} value={lux.tier_c_min} onChange={(n) => setLux({ tier_c_min: n })} />
          <div className="rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)] px-2.5 py-2 text-[10px] leading-snug text-[var(--color-dim)]">
            Calls require score ≥ call min & tier A/B; auto entry also needs quality &gt; auto-entry min and tier A/B.
          </div>
          <LNum label="Internal min R:R" suffix="R" min={1} max={10} step={0.1} value={lux.min_rr} onChange={(n) => setLux({ min_rr: n })} />
          <LNum label="Swing min R:R" suffix="R" min={1} max={10} step={0.1} value={lux.swing_min_rr} onChange={(n) => setLux({ swing_min_rr: n })} />
        </div>
      </Card>

      {/* Weights */}
      <Card
        title="Confluence weights"
        icon={<Target size={13} className="text-[#6ee7b7]" />}
        hint={`Relative weights for the 9 confluence checks. Current total: ${weightTotal} (engine normalizes by total; defaults sum to 100).`}
        right={<button type="button" className="btn btn-ghost !py-1 !text-[10.5px]" onClick={() => setLux({ weights: clone(LUX_DEFAULTS.weights) })}><RotateCcw size={10} /> Reset weights</button>}
      >
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-2.5">
          {WEIGHT_LABELS.map(([key, label]) => (
            <LNum key={key} label={label} min={0} max={100} step={1} value={weights?.[key] ?? 0} onChange={(n) => setWeight(key, n)} />
          ))}
        </div>
      </Card>

      {/* Structure & timing */}
      <Card title="Structure, timeframe & timing" icon={<Activity size={13} className="text-[#6ee7b7]" />}>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LSelect label="Primary timeframe" value={lux.timeframe} onChange={(v) => setLux({ timeframe: v })}
            options={[{ value: "1m", label: "1m" }, { value: "3m", label: "3m" }, { value: "5m", label: "5m" }, { value: "15m", label: "15m" }]} />
          <LSelect label="Swing timeframe (HTF)" value={lux.htf} onChange={(v) => setLux({ htf: v })}
            options={[{ value: "5m", label: "5m" }, { value: "15m", label: "15m" }, { value: "30m", label: "30m" }, { value: "1h", label: "1h" }]} />
          <LNum label="Internal pivot length" min={1} max={20} step={1} value={lux.internal_length} onChange={(n) => setLux({ internal_length: Math.round(n) })} />
          <LNum label="Swing pivot length" min={1} max={20} step={1} value={lux.swing_length} onChange={(n) => setLux({ swing_length: Math.round(n) })} />
          <LNum label="ATR period" min={2} max={100} step={1} value={lux.atr_period} onChange={(n) => setLux({ atr_period: Math.round(n) })} />
          <LNum label="Event recent bars" min={1} max={30} step={1} value={lux.event_recent_bars} onChange={(n) => setLux({ event_recent_bars: Math.round(n) })} hint="trigger recency" />
        </div>
        <div className="mt-2.5 flex flex-wrap gap-2">
          <LToggle label="Internal structure" checked={!!lux.internal_structure} onChange={(v) => setLux({ internal_structure: v })} />
          <LToggle label="Swing structure" checked={!!lux.swing_structure} onChange={(v) => setLux({ swing_structure: v })} />
          <LToggle label="Internal BOS" checked={!!lux.show_internal_bos} onChange={(v) => setLux({ show_internal_bos: v })} />
          <LToggle label="Internal CHoCH" checked={!!lux.show_internal_choch} onChange={(v) => setLux({ show_internal_choch: v })} />
          <LToggle label="Swing BOS" checked={!!lux.show_swing_bos} onChange={(v) => setLux({ show_swing_bos: v })} />
          <LToggle label="Swing CHoCH" checked={!!lux.show_swing_choch} onChange={(v) => setLux({ show_swing_choch: v })} />
        </div>
        <div className="mt-3">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[var(--color-dim)]">Entry windows (IST)</span>
            <button
              type="button"
              className="btn btn-ghost !py-1 !text-[10.5px]"
              onClick={() => setLux({ entry_windows: [...windows, ["09:25", "15:20"]] })}
            >
              + Add window
            </button>
          </div>
          <div className="space-y-2">
            {windows.map((w, idx) => (
              <div key={idx} className="flex flex-wrap items-end gap-2 rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)] p-2">
                <TimeInput label="Start" value={w[0]} onChange={(v) => setWindow(idx, 0, v)} />
                <TimeInput label="End" value={w[1]} onChange={(v) => setWindow(idx, 1, v)} />
                {windows.length > 1 && (
                  <button
                    type="button"
                    className="btn btn-ghost !py-1 !text-[10.5px]"
                    onClick={() => setLux({ entry_windows: windows.filter((_, i) => i !== idx) })}
                  >
                    Remove
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </Card>

      {/* Order blocks */}
      <Card title="Order blocks" icon={<Layers size={13} className="text-[#6ee7b7]" />}>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LNum label="Swing OB max" min={1} max={20} step={1} value={lux.swing_order_blocks_max} onChange={(n) => setLux({ swing_order_blocks_max: Math.round(n) })} />
          <LSelect label="OB size filter" value={lux.ob_filter} onChange={(v) => setLux({ ob_filter: v })}
            options={[{ value: "atr", label: "ATR" }, { value: "cumulative_mean_range", label: "Cumulative mean range" }]} />
          <LNum label="Min OB size" suffix="× ATR" min={0} max={10} step={0.05} value={lux.ob_atr_min} onChange={(n) => setLux({ ob_atr_min: n })} />
          <LSelect label="OB mitigation" value={lux.ob_mitigation} onChange={(v) => setLux({ ob_mitigation: v })}
            options={[{ value: "high_low", label: "High / Low" }, { value: "close", label: "Close" }]} />
          <LNum label="OB max age" suffix="bars" min={1} max={500} step={1} value={lux.ob_max_age_bars} onChange={(n) => setLux({ ob_max_age_bars: Math.round(n) })} />
          <LToggle label="Internal order blocks" checked={!!lux.internal_order_blocks} onChange={(v) => setLux({ internal_order_blocks: v })} />
          <LToggle label="Swing order blocks" checked={!!lux.swing_order_blocks} onChange={(v) => setLux({ swing_order_blocks: v })} />
        </div>
      </Card>

      {/* FVG + equal */}
      <Card title="Fair value gaps & equal highs/lows" icon={<Target size={13} className="text-[#6ee7b7]" />}>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LNum label="FVG min size" suffix="× ATR" min={0} max={5} step={0.01} value={lux.fvg_atr_min} onChange={(n) => setLux({ fvg_atr_min: n })} />
          <LNum label="FVG extend" suffix="bars" min={0} max={100} step={1} value={lux.fvg_extend_bars} onChange={(n) => setLux({ fvg_extend_bars: Math.round(n) })} />
          <LNum label="Equal bar confirmation" suffix="bars" min={2} max={50} step={1} value={lux.equal_bar_confirm} onChange={(n) => setLux({ equal_bar_confirm: Math.round(n) })} />
          <LNum label="Equal sensitivity" min={0.01} max={1} step={0.01} value={lux.equal_sensitivity} onChange={(n) => setLux({ equal_sensitivity: n })} />
        </div>
        <div className="mt-2.5 flex flex-wrap gap-2">
          <LToggle label="Fair value gaps" checked={!!lux.fvg} onChange={(v) => setLux({ fvg: v })} />
          <LToggle label="FVG auto threshold" checked={!!lux.fvg_auto_threshold} onChange={(v) => setLux({ fvg_auto_threshold: v })} />
          <LToggle label="Equal highs / lows" checked={!!lux.equal_highs_lows} onChange={(v) => setLux({ equal_highs_lows: v })} />
        </div>
      </Card>

      {/* MTF + zones */}
      <Card title="MTF highs/lows & premium/discount">
        <div className="flex flex-wrap items-center gap-2">
          <LToggle label="MTF highs / lows" checked={!!lux.mtf_highs_lows} onChange={(v) => setLux({ mtf_highs_lows: v })} />
          {(["daily", "weekly", "monthly"] as const).map((k) => (
            <LToggle key={k} label={k[0].toUpperCase() + k.slice(1)} checked={mtfInclude.includes(k)} onChange={() => toggleMtf(k)} />
          ))}
          <LToggle label="Premium / discount zones" checked={!!lux.premium_discount} onChange={(v) => setLux({ premium_discount: v })} />
        </div>
      </Card>

      {/* Geometry + contract */}
      <Card title="Candidate geometry, stops & contract filters" icon={<Target size={13} className="text-[#6ee7b7]" />}>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LSelect label="Mode" value={lux.mode} onChange={(v) => setLux({ mode: v })}
            options={[{ value: "day", label: "Day trading" }, { value: "swing", label: "Swing" }]} />
          <LNum label="Min structural stop" suffix="× ATR" min={0.05} max={5} step={0.05} value={lux.min_stop_atr} onChange={(n) => setLux({ min_stop_atr: n })} />
          <LNum label="Max structural stop" suffix="× ATR" min={0.1} max={10} step={0.05} value={lux.max_stop_atr} onChange={(n) => setLux({ max_stop_atr: n })} />
          <LNum label="Max stop premium" suffix="pts" min={5} max={300} step={1} value={lux.max_stop_points} onChange={(n) => setLux({ max_stop_points: n })} />
          <LNum label="Max spread" suffix="%" min={0.05} max={10} step={0.1} value={lux.max_spread_pct} onChange={(n) => setLux({ max_spread_pct: n })} />
          <LNum label="Min option premium" prefix="₹" min={0} max={5000} step={5} value={lux.min_premium} onChange={(n) => setLux({ min_premium: n })} />
          <LNum label="Min delta" min={0} max={1} step={0.01} value={lux.delta_min} onChange={(n) => setLux({ delta_min: n })} />
          <LNum label="Max delta" min={0} max={1} step={0.01} value={lux.delta_max} onChange={(n) => setLux({ delta_max: n })} />
          <label className="block">
            <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[var(--color-dim)]">Expiry ITM after</span>
            <input type="time" className="input num mt-1 !py-1.5 !text-[11.5px]" value={lux.target_expiry_itm_after || "13:00"} onChange={(e) => setLux({ target_expiry_itm_after: e.target.value })} />
          </label>
        </div>
      </Card>

      {/* Shared risk */}
      <Card
        title="Shared paper risk limits"
        icon={<Clock3 size={13} className="text-[#6ee7b7]" />}
        hint="Used by Lux contract sizing/paper entries. These live in shared risk settings, so changing them also affects Sanyam paper sizing (decision engines remain independent)."
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          <LNum label="Capital" prefix="₹" min={1000} max={10000000} step={1000} value={risk.capital} onChange={(n) => setRisk({ capital: n })} />
          <LNum label="Per-trade budget" prefix="₹" min={1000} max={10000000} step={1000} value={risk.budget} onChange={(n) => setRisk({ budget: n })} />
          <LNum label="Max loss / trade" prefix="₹" min={100} max={1000000} step={100} value={risk.max_loss_per_trade} onChange={(n) => setRisk({ max_loss_per_trade: n })} />
          <LNum label="Daily max loss" prefix="₹" min={100} max={1000000} step={100} value={risk.daily_max_loss} onChange={(n) => setRisk({ daily_max_loss: n })} />
          <LNum label="Max open positions" min={1} max={20} step={1} value={risk.max_open_positions} onChange={(n) => setRisk({ max_open_positions: Math.round(n) })} />
          <LNum label="Max lots (Lux)" min={1} max={50} step={1} value={risk.scalp_max_lots ?? 1} onChange={(n) => setRisk({ scalp_max_lots: Math.round(n) })} />
          <LNum label="Max trades / day" min={1} max={200} step={1} value={risk.max_trades_per_day} onChange={(n) => setRisk({ max_trades_per_day: Math.round(n) })} />
          <LNum label="Max consecutive losses" min={1} max={50} step={1} value={risk.max_consecutive_losses} onChange={(n) => setRisk({ max_consecutive_losses: Math.round(n) })} />
        </div>
      </Card>
    </div>
  );
}
