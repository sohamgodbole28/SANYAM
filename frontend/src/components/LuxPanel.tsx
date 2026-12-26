"use client";

import { useState } from "react";
import { Activity, Check, Layers, RefreshCw, ShieldCheck, Target, XCircle } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Tip } from "./ui/Bits";

function Metric({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] px-3 py-2.5">
      <div className="text-[9.5px] font-semibold uppercase tracking-[0.11em] text-[#8fa5c0]">{label}</div>
      <div className={clsx("mt-1 text-[13px] font-bold capitalize num", tone || "text-slate-100")}>{value}</div>
    </div>
  );
}

function StructureRow({ label, st }: { label: string; st: any }) {
  const trend = String(st?.trend || "neutral");
  const ev = st?.last_event;
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-[#1d3554] bg-[#0a1526] px-3 py-2.5">
      <div className="min-w-0">
        <div className="text-[11px] font-semibold text-slate-200">{label}</div>
        <div className="mt-0.5 truncate text-[10.5px] text-[#8fa5c0]">
          {ev ? `${ev.type} ${ev.bias} @ ${fmt.num(ev.level, 2)} · ${ev.time || ""}` : "No confirmed structure event yet"}
        </div>
      </div>
      <span className={clsx(
        "shrink-0 rounded-full border px-2 py-0.5 text-[9.5px] font-bold uppercase tracking-[0.08em]",
        trend === "bullish" ? "border-emerald-800/70 bg-emerald-950/50 text-emerald-300"
          : trend === "bearish" ? "border-rose-800/70 bg-rose-950/50 text-rose-300"
            : "border-slate-700 bg-slate-900/60 text-slate-300",
      )}>
        {trend}
      </span>
    </div>
  );
}

export default function LuxPanel() {
  const { latestSignal, luxalgoAnalysis, snapshot, scanning, scan } = useStore();
  const [sideView, setSideView] = useState<"bullish" | "bearish" | null>(null);
  const sigLux = (latestSignal as any)?.engine_mode === "luxalgo" ? (latestSignal as any)?.luxalgo : null;
  const a: any = sigLux || luxalgoAnalysis;

  if (!a) {
    return (
      <section className="rounded-2xl border border-[#1d3554] bg-[#0a1526] p-4">
        <div className="flex items-center gap-2 text-[#7dd3fc]">
          <Activity size={14} />
          <span className="text-[12px] font-bold tracking-[0.12em]">LUXALGO SMC ANALYTICS</span>
        </div>
        <div className="mt-3 rounded-xl border border-[#1d3554] bg-[#07111f] p-3 text-[11.5px] leading-relaxed text-[#9bb0c9]">
          Building structure, order blocks, fair value gaps, equal highs/lows, MTF levels and premium/discount zones from completed candles…
        </div>
        <button type="button" className="btn mt-3 !text-[11px]" onClick={() => scan(false)} disabled={scanning}>
          <RefreshCw size={11} className={scanning ? "animate-spin" : ""} /> {scanning ? "Reading…" : "Run SMC scan"}
        </button>
      </section>
    );
  }

  const cfg = a.config || {};
  const pd = a.premium_discount || {};
  const internal = a.internal || {};
  const swing = a.swing || {};
  const sides = a.side_scores || {};
  const bull = sides.bullish || {};
  const bear = sides.bearish || {};
  const bias = a.bias === "bearish" ? "bearish" : "bullish";
  const activeSide = sideView || bias;
  const activeData = activeSide === "bullish" ? bull : bear;
  const checks: any[] = activeData.checks || [];
  const obs = a.order_blocks || {};
  const activeObs = [...(obs.internal || []), ...(obs.swing || [])].filter((o: any) => o?.active);
  const activeFvgs = (a.fvgs || []).filter((g: any) => g?.active);
  const eqHighs: any[] = a.equal_highs || [];
  const eqLows: any[] = a.equal_lows || [];
  const mtf = a.mtf || {};
  const spot = Number(a.spot || snapshot?.spot?.price || 0);
  const pct = Math.max(0, Math.min(100, Number(pd.position_pct || 0) * 100));

  return (
    <section className="rounded-2xl border border-[#1d3554] bg-[#081320] p-3.5 space-y-3 text-slate-100 shadow-[0_24px_70px_-42px_#000]">
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#1e4e78] bg-[#0b2238] text-[#7dd3fc]">
              <Activity size={14} />
            </span>
            <span className="text-[13px] font-extrabold tracking-[0.12em] text-[#e6f4ff]">LUXALGO SMC ANALYTICS</span>
            <Chip tone="sky">INDEPENDENT</Chip>
          </div>
          <div className="mt-1.5 text-[11px] text-[#8fa5c0]">
            Smart Money Concepts view · Sanyam engine paused · source: {snapshot?.meta?.source_label || snapshot?.meta?.source || "market feed"}
          </div>
        </div>
        <Tip text="Refresh LuxAlgo SMC analysis. Live auto-scan also re-evaluates on the configured cadence." side="left">
          <button type="button" className="btn !px-2.5 !py-1.5 !text-[11px]" onClick={() => scan(false, true)} disabled={scanning}>
            <RefreshCw size={11} className={scanning ? "animate-spin" : ""} /> Scan
          </button>
        </Tip>
      </div>

      {/* Call gate strip */}
      <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-[#1e4e78] bg-[#0a2238] px-3 py-2">
        <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Call gate</span>
        {[
          "SMC trigger (CHoCH / BOS / OB / FVG / sweep / MTF)",
          "≥ 3 of 9 confluence checks",
          "Score ≥ 70 (tier A/B)",
          "Net R:R ≥ 2R internal · 3R swing",
        ].map((step, i) => (
          <span key={step} className="inline-flex items-center gap-1 rounded-full border border-[#1d3554] bg-[#081320] px-2 py-0.5 text-[10px] text-slate-300">
            <span className="num text-[#7dd3fc]">{i + 1}</span>{step}
          </span>
        ))}
      </div>

      {/* Top metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <Metric label="Internal 5m" value={internal.trend || "neutral"}
          tone={internal.trend === "bullish" ? "text-emerald-300" : internal.trend === "bearish" ? "text-rose-300" : "text-slate-300"} />
        <Metric label="Swing 15m" value={swing.trend || "neutral"}
          tone={swing.trend === "bullish" ? "text-emerald-300" : swing.trend === "bearish" ? "text-rose-300" : "text-slate-300"} />
        <Metric label="Coloured trend" value={a.colored_trend || "neutral"}
          tone={a.colored_trend === "bullish" ? "text-emerald-300" : a.colored_trend === "bearish" ? "text-rose-300" : "text-slate-300"} />
        <Metric label="SMC bias" value={bias}
          tone={bias === "bullish" ? "text-emerald-300" : "text-rose-300"} />
      </div>

      {/* Premium / discount */}
      <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Premium / discount zone</span>
          <Chip tone={pd.zone === "discount" ? "up" : pd.zone === "premium" ? "down" : "sky"}>{String(pd.zone || "equilibrium").toUpperCase()}</Chip>
        </div>
        <div className="relative mt-3 h-3 rounded-full bg-gradient-to-r from-emerald-900/70 via-amber-800/60 to-rose-900/70">
          <div className="absolute top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-full bg-white shadow-[0_0_10px_#38bdf8]" style={{ left: `${pct}%` }} />
        </div>
        <div className="mt-1.5 flex justify-between text-[10px] text-[#8fa5c0] num">
          <span>Discount {fmt.num(pd.range_low, 0)}</span>
          <span>EQ {fmt.num(pd.equilibrium, 0)}</span>
          <span>Premium {fmt.num(pd.range_high, 0)}</span>
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
          <span>Spot <b className="num text-white">{fmt.num(spot, 2)}</b> · range position {fmt.num(Number(pd.position_pct || 0) * 100, 1)}%</span>
          <span className="text-[10px] text-[#8fa5c0]">Favors long in discount/EQ · short in premium/EQ</span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-2.5">
        {/* Structure */}
        <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
          <div className="mb-2 flex items-center gap-1.5">
            <ShieldCheck size={12} className="text-[#7dd3fc]" />
            <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Market structure</span>
          </div>
          <div className="space-y-2">
            <StructureRow label="Internal structure · 5m" st={internal} />
            <StructureRow label="Swing structure · 15m" st={swing} />
          </div>
          <div className="mt-2 text-[10.5px] leading-relaxed text-[#8fa5c0]">
            Internal structure tracks 5m BOS/CHoCH; swing structure tracks 15m major breaks. Coloured trend is{" "}
            <b className={a.colored_trend === "bullish" ? "text-emerald-300" : "text-rose-300"}>{a.colored_trend}</b>.
          </div>
        </div>

        {/* Confluence */}
        <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <Target size={12} className="text-[#7dd3fc]" />
              <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Confluence filter</span>
            </div>
            <span className="text-[10px] text-[#8fa5c0]">9 checks · weighted 100</span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            {(["bullish", "bearish"] as const).map((side) => {
              const s = side === "bullish" ? bull : bear;
              const on = activeSide === side;
              return (
                <button
                  key={side}
                  type="button"
                  onClick={() => setSideView(side)}
                  className={clsx(
                    "rounded-xl border px-2.5 py-2 text-left transition-colors",
                    on ? "border-[#38bdf8]/70 bg-[#0d243b]" : "border-[#1d3554] bg-[#07111f] hover:border-[#2b5b88]",
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className={clsx("text-[10.5px] font-bold uppercase tracking-[0.06em]", side === "bullish" ? "text-emerald-300" : "text-rose-300")}>
                      {side === "bullish" ? "Bullish CE" : "Bearish PE"}
                    </span>
                    <span className="text-[9.5px] text-[#8fa5c0]">Tier {s.tier || "—"}</span>
                  </div>
                  <div className="mt-1 flex items-end justify-between">
                    <span className="text-[22px] font-bold leading-none num text-white">{fmt.num(s.score, 0)}<span className="text-[10px] text-[#8fa5c0]">/100</span></span>
                    <span className="text-[10px] text-slate-300 num">{s.passed ?? 0}/{s.total ?? 0}</span>
                  </div>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#132844]">
                    <div className={clsx("h-full rounded-full", side === "bullish" ? "bg-emerald-400" : "bg-rose-400")} style={{ width: `${Math.max(0, Math.min(100, Number(s.score || 0)))}%` }} />
                  </div>
                  <div className="mt-1.5 text-[9.5px] text-[#8fa5c0]">Room {fmt.num(s.room, 1)} pts</div>
                </button>
              );
            })}
          </div>
          <div className="mt-2.5 space-y-1.5">
            {checks.map((chk: any) => (
              <div key={chk.name} className={clsx(
                "rounded-lg border px-2.5 py-1.5",
                chk.ok ? "border-emerald-900/50 bg-emerald-950/20" : "border-[#25415f] bg-[#07111f]",
              )}>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    {chk.ok ? <Check size={10} className="shrink-0 text-emerald-300" /> : <XCircle size={10} className="shrink-0 text-[#6f8aaa]" />}
                    <span className={clsx("truncate text-[11px] font-semibold", chk.ok ? "text-emerald-100" : "text-slate-300")}>{chk.label}</span>
                  </div>
                  <span className={clsx("shrink-0 text-[9.5px] font-semibold num", chk.ok ? "text-emerald-300" : "text-[#7f96b3]")}>
                    {chk.ok ? "PASS" : "FAIL"} · {chk.weight}
                  </span>
                </div>
                <div className="mt-0.5 text-[10px] leading-relaxed text-[#9bb0c9]">{chk.detail}</div>
              </div>
            ))}
            {!checks.length && <div className="text-[11px] text-[#8fa5c0]">No confluence data yet.</div>}
          </div>
        </div>

        {/* Order blocks */}
        <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <Layers size={12} className="text-[#7dd3fc]" />
              <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Order blocks</span>
            </div>
            <span className="text-[9.5px] text-[#8fa5c0]">ATR filter · {String(cfg.ob_mitigation || "high_low").replace("_", "/")} mitigation</span>
          </div>
          {activeObs.length === 0 ? (
            <div className="rounded-lg border border-[#25415f] bg-[#07111f] px-3 py-2 text-[11px] text-[#8fa5c0]">
              No active internal or swing order block near price.
            </div>
          ) : (
            <div className="space-y-1.5">
              {activeObs.slice(-6).reverse().map((ob: any) => (
                <div key={`${ob.kind}-${ob.id}`} className="flex items-center justify-between gap-2 rounded-lg border border-[#1d3554] bg-[#07111f] px-2.5 py-1.5">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className={clsx("text-[11px] font-bold", ob.bias === "bullish" ? "text-emerald-300" : "text-rose-300")}>
                        {ob.bias === "bullish" ? "Bullish" : "Bearish"}
                      </span>
                      <span className="text-[9.5px] uppercase tracking-[0.08em] text-[#8fa5c0]">{ob.kind} OB · {ob.event_type}</span>
                    </div>
                    <div className="mt-0.5 text-[10.5px] text-slate-300 num">{fmt.num(ob.low, 0)} – {fmt.num(ob.high, 0)}</div>
                  </div>
                  <span className="shrink-0 text-[9.5px] text-[#8fa5c0]">{ob.touched ? "retested" : `${ob.age_bars} bars`}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* FVG + equal levels */}
        <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">FVG & equal liquidity</span>
            <span className="text-[9.5px] text-[#8fa5c0]">auto threshold · confirm {cfg.equal_bar_confirm ?? 5}</span>
          </div>
          <div className="space-y-2">
            <div>
              <div className="text-[9.5px] font-semibold uppercase tracking-[0.1em] text-[#8fa5c0]">Fair value gaps ({activeFvgs.length})</div>
              {activeFvgs.length === 0 ? (
                <div className="mt-1 text-[10.5px] text-[#8fa5c0]">No unfilled significant FVG.</div>
              ) : (
                <div className="mt-1 space-y-1">
                  {activeFvgs.slice(-4).reverse().map((g: any) => (
                    <div key={g.id} className="flex items-center justify-between gap-2 rounded-lg border border-[#1d3554] bg-[#07111f] px-2.5 py-1.5 text-[10.5px]">
                      <span className={g.bias === "bullish" ? "text-emerald-300" : "text-rose-300"}>{g.bias === "bullish" ? "Bull" : "Bear"} FVG</span>
                      <span className="num text-slate-300">{fmt.num(g.low, 0)} – {fmt.num(g.high, 0)}</span>
                      <span className="text-[9.5px] text-[#8fa5c0]">{g.touched ? "tapped" : `${g.age_bars}b`}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <div className="text-[9.5px] font-semibold uppercase tracking-[0.1em] text-[#8fa5c0]">Equal highs / lows ({eqHighs.length} / {eqLows.length})</div>
              {eqHighs.length === 0 && eqLows.length === 0 ? (
                <div className="mt-1 text-[10.5px] text-[#8fa5c0]">No equal highs/lows in the recent swing window.</div>
              ) : (
                <div className="mt-1 space-y-1">
                  {eqHighs.slice(-2).map((x: any, i: number) => (
                    <div key={`eqh-${i}`} className="flex items-center justify-between rounded-lg border border-[#1d3554] bg-[#07111f] px-2.5 py-1.5 text-[10.5px]">
                      <span className="text-rose-300">Equal highs</span>
                      <span className="num text-slate-300">{fmt.num(x.level, 2)}</span>
                      <span className="text-[9.5px] text-[#8fa5c0]">{x.touches} touches{x.swept_recent ? " · swept" : x.broken ? " · broken" : ""}</span>
                    </div>
                  ))}
                  {eqLows.slice(-2).map((x: any, i: number) => (
                    <div key={`eql-${i}`} className="flex items-center justify-between rounded-lg border border-[#1d3554] bg-[#07111f] px-2.5 py-1.5 text-[10.5px]">
                      <span className="text-emerald-300">Equal lows</span>
                      <span className="num text-slate-300">{fmt.num(x.level, 2)}</span>
                      <span className="text-[9.5px] text-[#8fa5c0]">{x.touches} touches{x.swept_recent ? " · swept" : x.broken ? " · broken" : ""}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* MTF levels */}
      <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">MTF highs / lows</span>
          <span className="text-[9.5px] text-[#8fa5c0]">previous completed day · week · month</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          {(["daily", "weekly", "monthly"] as const).map((k) => {
            const lv = mtf[k] || {};
            return (
              <div key={k} className="rounded-xl border border-[#1d3554] bg-[#07111f] px-3 py-2.5">
                <div className="text-[9.5px] font-semibold uppercase tracking-[0.11em] text-[#8fa5c0]">{lv.label || k}</div>
                {lv.available ? (
                  <>
                    <div className="mt-1 grid grid-cols-2 gap-2 text-[10.5px]">
                      <div>
                        <div className="text-rose-300">High</div>
                        <div className="num font-semibold text-slate-100">{fmt.num(lv.high, 2)}</div>
                        <div className="text-[9.5px] text-[#8fa5c0]">{spot ? `${fmt.num(lv.high - spot, 1)} pts away` : "—"}</div>
                      </div>
                      <div>
                        <div className="text-emerald-300">Low</div>
                        <div className="num font-semibold text-slate-100">{fmt.num(lv.low, 2)}</div>
                        <div className="text-[9.5px] text-[#8fa5c0]">{spot ? `${fmt.num(spot - lv.low, 1)} pts away` : "—"}</div>
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="mt-1 text-[10.5px] text-[#8fa5c0]">Unavailable in the current feed</div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="text-[10px] leading-relaxed text-[#8fa5c0]">
        Engine config: {String(cfg.timeframe || "5m")} internal len {cfg.internal_length ?? 2} · {String(cfg.htf || "15m")} swing len {cfg.swing_length ?? 3} ·
        {" "}OB {cfg.ob_filter || "atr"} filter, {cfg.swing_order_blocks_max ?? 3} swing OBs max · FVG {cfg.fvg_auto_threshold ? "auto threshold" : "manual"} ·
        {" "}R:R {cfg.min_rr ?? 2}:1 internal / {cfg.swing_min_rr ?? 3}:1 swing · paper only, no real orders.
      </div>
    </section>
  );
}
