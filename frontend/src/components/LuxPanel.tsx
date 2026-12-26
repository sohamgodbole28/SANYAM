"use client";

import { Activity, Check, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Tip } from "./ui/Bits";

function TrendChip({ label, value }: { label: string; value?: string | null }) {
  const v = String(value || "neutral");
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2.5 py-2">
      <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">{label}</div>
      <div className={clsx(
        "mt-0.5 text-[12px] font-semibold capitalize",
        v === "bullish" ? "text-[var(--color-up)]" : v === "bearish" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]",
      )}>
        {v}
      </div>
    </div>
  );
}

function StructureLine({ label, st }: { label: string; st: any }) {
  const ev = st?.last_event;
  const trend = String(st?.trend || "neutral");
  return (
    <div className="flex items-start justify-between gap-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2.5 py-2">
      <div className="min-w-0">
        <div className="text-[10.5px] font-semibold text-[var(--color-muted)]">{label}</div>
        <div className="text-[10px] text-[var(--color-dim)] mt-0.5 truncate">
          {ev ? `${ev.type} ${ev.bias} @ ${fmt.num(ev.level, 2)} · ${ev.time || ""}` : "No confirmed structure event yet"}
        </div>
      </div>
      <Chip tone={trend === "bullish" ? "up" : trend === "bearish" ? "down" : "muted"}>{trend.toUpperCase()}</Chip>
    </div>
  );
}

export default function LuxPanel() {
  const { latestSignal, luxalgoAnalysis, snapshot, scanning, scan } = useStore();
  const sigLux = (latestSignal as any)?.luxalgo;
  const a: any = sigLux || luxalgoAnalysis;

  if (!a) {
    return (
      <section className="panel p-4 h-full min-h-[260px] overflow-y-auto overscroll-contain">
        <div className="flex items-center gap-2">
          <Activity size={14} className="text-[#ff8a3d]" />
          <span className="text-[12px] font-semibold tracking-[0.12em] text-[var(--color-muted)]">LUXALGO SMC ENGINE</span>
        </div>
        <div className="mt-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3 text-[11px] leading-relaxed text-[var(--color-muted)]">
          LuxAlgo Smart Money Concepts mode is active. Building structure, order blocks, fair value gaps, equal highs/lows and MTF levels from completed candles…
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
  const activeBias = a.bias === "bearish" ? "bearish" : "bullish";
  const activeSide = activeBias === "bullish" ? bull : bear;
  const activeChecks: any[] = activeSide.checks || [];
  const obs = a.order_blocks || {};
  const activeObs = [...(obs.internal || []), ...(obs.swing || [])].filter((o: any) => o?.active);
  const activeFvgs = (a.fvgs || []).filter((g: any) => g?.active);
  const mtf = a.mtf || {};
  const spot = Number(a.spot || snapshot?.spot?.price || 0);
  const pctPct = Math.max(0, Math.min(100, Number(pd.position_pct || 0) * 100));
  const eqHighs: any[] = a.equal_highs || [];
  const eqLows: any[] = a.equal_lows || [];

  return (
    <section className="panel p-3.5 h-full min-h-0 overflow-y-auto overscroll-contain space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <Activity size={14} className="text-[#ff8a3d]" />
            <span className="text-[12px] font-semibold tracking-[0.12em] text-[var(--color-fg)]">LUXALGO SMC ENGINE</span>
            <Chip tone="warn">INDEPENDENT</Chip>
          </div>
          <div className="text-[10px] text-[var(--color-dim)] mt-1 leading-snug">
            Sanyam engine paused. Calls use only LuxAlgo Smart Money Concepts structure and levels.
          </div>
        </div>
        <Tip text="Refresh the LuxAlgo SMC analysis. Live auto-scan also re-evaluates on the configured cadence." side="left">
          <button type="button" className="btn !px-2 !py-1 !text-[10.5px]" onClick={() => scan(false)} disabled={scanning}>
            <RefreshCw size={10} className={scanning ? "animate-spin" : ""} /> Scan
          </button>
        </Tip>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
        <TrendChip label="Coloured trend" value={a.colored_trend} />
        <TrendChip label="Internal 5m" value={internal.trend} />
        <TrendChip label="Swing 15m" value={swing.trend} />
        <TrendChip label="SMC bias" value={activeBias} />
      </div>

      <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Premium / discount zones</span>
          <Chip tone={pd.zone === "discount" ? "up" : pd.zone === "premium" ? "down" : "muted"}>
            {String(pd.zone || "equilibrium").toUpperCase()}
          </Chip>
        </div>
        <div className="relative h-2.5 rounded-full bg-gradient-to-r from-[#12351f] via-[#3a3420] to-[#4a1d20] mt-2.5">
          <div className="absolute top-1/2 -translate-y-1/2 w-[2px] h-4 bg-[var(--color-fg)]" style={{ left: `${pctPct}%` }} />
        </div>
        <div className="flex justify-between text-[9px] text-[var(--color-dim)] mt-1 num">
          <span>Discount {fmt.num(pd.range_low, 0)}</span>
          <span>EQ {fmt.num(pd.equilibrium, 0)}</span>
          <span>Premium {fmt.num(pd.range_high, 0)}</span>
        </div>
        <div className="flex items-center justify-between text-[10px] text-[var(--color-muted)] mt-1.5">
          <span>Spot <b className="num text-[var(--color-fg)]">{fmt.num(spot, 2)}</b> · range position {fmt.num(Number(pd.position_pct || 0) * 100, 1)}%</span>
          <span className="text-[9.5px] text-[var(--color-dim)]">Buy discount / avoid premium</span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-1.5">
        {[
          { key: "bullish", label: "Bullish confluence (CE)", data: bull },
          { key: "bearish", label: "Bearish confluence (PE)", data: bear },
        ].map(({ key, label, data }) => (
          <div key={key} className={clsx(
            "rounded-lg border p-2.5",
            key === activeBias ? "border-[#5a4322] bg-[#17140f]" : "border-[var(--color-line)] bg-[#0b0b0e]",
          )}>
            <div className="text-[9.5px] uppercase tracking-[0.1em] text-[var(--color-dim)]">{label}</div>
            <div className="flex items-end justify-between gap-2 mt-1">
              <span className={clsx("num text-[20px] font-semibold leading-none",
                key === "bullish" ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                {fmt.num(data.score, 0)}<span className="text-[10px] text-[var(--color-dim)]">/100</span>
              </span>
              <span className="text-[10px] text-[var(--color-muted)] num">
                {data.passed ?? 0}/{data.total ?? 0} · tier {data.tier || "—"}
              </span>
            </div>
            <div className="text-[9.5px] text-[var(--color-dim)] mt-1">
              Room {fmt.num(data.room, 1)} pts · {key === activeBias ? "active side" : "alternate side"}
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
        <div className="flex items-center justify-between gap-2 mb-2">
          <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">
            Confluence filter · {activeBias === "bullish" ? "bullish CE" : "bearish PE"} {activeSide.passed ?? 0}/{activeSide.total ?? 0}
          </span>
          <span className="num text-[10.5px] text-[var(--color-gold)]">{fmt.num(activeSide.score, 0)}/100 · tier {activeSide.tier || "—"}</span>
        </div>
        <div className="space-y-1.5">
          {activeChecks.map((chk: any) => (
            <div key={chk.name} className="flex items-start gap-1.5 text-[10.5px]">
              <span className={clsx("mt-0.5 shrink-0", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                {chk.ok ? <Check size={10} /> : <XCircle size={10} />}
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold text-[var(--color-muted)]">{chk.label}</span>
                  <span className={clsx("text-[9px]", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                    {chk.ok ? "PASS" : "FAIL"} · {chk.weight}
                  </span>
                </div>
                <div className="text-[9.5px] leading-snug text-[var(--color-dim)]">{chk.detail}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-2">
        <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
          <div className="flex items-center gap-1.5 mb-1.5">
            <ShieldCheck size={11} className="text-[#ff8a3d]" />
            <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Structure</span>
          </div>
          <div className="space-y-1.5">
            <StructureLine label="Internal structure · 5m" st={internal} />
            <StructureLine label="Swing structure · 15m" st={swing} />
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Order blocks</span>
            <span className="text-[9.5px] text-[var(--color-dim)]">ATR filter · {String(cfg.ob_mitigation || "high_low").replace("_", "/")} mitigation</span>
          </div>
          {activeObs.length === 0 ? (
            <div className="text-[10px] text-[var(--color-dim)]">No active internal/swing order block near price.</div>
          ) : (
            <div className="space-y-1">
              {activeObs.slice(-6).reverse().map((ob: any) => (
                <div key={`${ob.kind}-${ob.id}`} className="flex items-center justify-between gap-2 text-[10px]">
                  <span className="min-w-0 truncate">
                    <span className={ob.bias === "bullish" ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>
                      {ob.bias === "bullish" ? "Bull" : "Bear"}
                    </span>{" "}
                    <span className="text-[var(--color-dim)]">{ob.kind} OB</span>{" "}
                    <span className="num text-[var(--color-muted)]">{fmt.num(ob.low, 0)}–{fmt.num(ob.high, 0)}</span>
                  </span>
                  <span className="shrink-0 text-[9px] text-[var(--color-dim)]">
                    {ob.touched ? "retested" : `${ob.age_bars} bars`} · {ob.event_type}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Fair value gaps</span>
            <span className="text-[9.5px] text-[var(--color-dim)]">auto threshold · {activeFvgs.length} active</span>
          </div>
          {activeFvgs.length === 0 ? (
            <div className="text-[10px] text-[var(--color-dim)]">No unfilled significant FVG.</div>
          ) : (
            <div className="space-y-1">
              {activeFvgs.slice(-5).reverse().map((g: any) => (
                <div key={g.id} className="flex items-center justify-between gap-2 text-[10px]">
                  <span>
                    <span className={g.bias === "bullish" ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>
                      {g.bias === "bullish" ? "Bull" : "Bear"} FVG
                    </span>{" "}
                    <span className="num text-[var(--color-muted)]">{fmt.num(g.low, 0)}–{fmt.num(g.high, 0)}</span>
                  </span>
                  <span className="shrink-0 text-[9px] text-[var(--color-dim)]">
                    {g.touched ? "tapped" : `${g.age_bars} bars`} · {g.range_atr ? `${g.range_atr}×ATR` : ""}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Equal highs / lows</span>
            <span className="text-[9.5px] text-[var(--color-dim)]">confirm {cfg.equal_bar_confirm ?? 5} · sens {cfg.equal_sensitivity ?? 0.15}</span>
          </div>
          {eqHighs.length === 0 && eqLows.length === 0 ? (
            <div className="text-[10px] text-[var(--color-dim)]">No equal highs/lows detected in the recent swing window.</div>
          ) : (
            <div className="space-y-1">
              {eqHighs.slice(-3).map((x: any, i: number) => (
                <div key={`eh-${i}`} className="flex items-center justify-between text-[10px]">
                  <span className="text-[var(--color-down)]">Equal highs <span className="num text-[var(--color-muted)]">{fmt.num(x.level, 2)}</span></span>
                  <span className="text-[9px] text-[var(--color-dim)]">{x.touches} touches{x.swept_recent ? " · swept" : x.broken ? " · broken" : ""}</span>
                </div>
              ))}
              {eqLows.slice(-3).map((x: any, i: number) => (
                <div key={`el-${i}`} className="flex items-center justify-between text-[10px]">
                  <span className="text-[var(--color-up)]">Equal lows <span className="num text-[var(--color-muted)]">{fmt.num(x.level, 2)}</span></span>
                  <span className="text-[9px] text-[var(--color-dim)]">{x.touches} touches{x.swept_recent ? " · swept" : x.broken ? " · broken" : ""}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">MTF highs / lows</span>
          <span className="text-[9.5px] text-[var(--color-dim)]">daily · weekly · monthly previous completed</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
          {(["daily", "weekly", "monthly"] as const).map((k) => {
            const lv = mtf[k] || {};
            return (
              <div key={k} className="rounded-lg border border-[var(--color-line)] bg-[#111114] px-2 py-1.5">
                <div className="text-[9.5px] uppercase tracking-[0.1em] text-[var(--color-dim)]">{lv.label || k}</div>
                {lv.available ? (
                  <>
                    <div className="num text-[10.5px] text-[var(--color-muted)] mt-0.5">H {fmt.num(lv.high, 2)} · L {fmt.num(lv.low, 2)}</div>
                    <div className="text-[9px] text-[var(--color-dim)] mt-0.5">
                      High {spot ? `${fmt.num(lv.high - spot, 1)} pts` : "—"} · Low {spot ? `${fmt.num(spot - lv.low, 1)} pts` : "—"}
                    </div>
                  </>
                ) : (
                  <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5">Unavailable in current feed</div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="text-[9.5px] leading-snug text-[var(--color-dim)]">
        LuxAlgo SMC settings: {String(cfg.timeframe || "5m")} internal len {cfg.internal_length ?? 2} · {String(cfg.htf || "15m")} swing len {cfg.swing_length ?? 3} ·
        {" "}OB {cfg.ob_filter || "atr"} filter, {cfg.swing_order_blocks_max ?? 3} swing OBs max · FVG {cfg.fvg_auto_threshold ? "auto threshold" : "manual"} ·
        {" "}R:R {cfg.min_rr ?? 2}:1 day / {cfg.swing_min_rr ?? 3}:1 swing · paper only.
      </div>
    </section>
  );
}
