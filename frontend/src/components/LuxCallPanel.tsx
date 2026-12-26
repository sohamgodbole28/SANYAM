"use client";

import { useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, ArrowDownRight, ArrowUpRight, Ban, Check, Clock3, History, Loader2, Plus, RefreshCw, ShieldCheck, Wallet, X, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { isAutoEligibleEngineSignal, isConfirmedEngineSignal } from "@/lib/autoEligibility";
import { fmt } from "@/lib/api";
import type { Signal } from "@/lib/types";
import { Tip } from "./ui/Bits";
import ManualPaperTicket from "./ManualPaperTicket";

type Tone = "sky" | "green" | "red" | "amber" | "slate" | "violet";

const PILL_CLASS: Record<Tone, string> = {
  sky: "text-[#7dd3fc] bg-[#0b2238] border-[#1e4e78]",
  green: "text-emerald-300 bg-emerald-950/60 border-emerald-800/70",
  red: "text-rose-300 bg-rose-950/60 border-rose-800/70",
  amber: "text-amber-300 bg-amber-950/50 border-amber-800/60",
  slate: "text-slate-300 bg-slate-900/70 border-slate-700/70",
  violet: "text-violet-300 bg-violet-950/50 border-violet-800/60",
};

function Pill({ tone = "slate", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={clsx(
      "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[9.5px] font-semibold uppercase tracking-[0.07em] whitespace-nowrap",
      PILL_CLASS[tone],
    )}>
      {children}
    </span>
  );
}

function LuxScore({ value, tone }: { value: number; tone: "green" | "red" | "sky" }) {
  const stroke = tone === "green" ? "#34d399" : tone === "red" ? "#fb7185" : "#38bdf8";
  const dash = Math.max(0, Math.min(100, value));
  return (
    <div className="relative w-[58px] h-[58px] shrink-0">
      <svg viewBox="0 0 44 44" className="w-full h-full -rotate-90">
        <circle cx="22" cy="22" r="18" fill="none" stroke="#17314f" strokeWidth="3.5" />
        <circle cx="22" cy="22" r="18" fill="none" stroke={stroke} strokeWidth="3.5" strokeLinecap="round"
          strokeDasharray={`${(dash / 100) * 113} 113`} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-[16px] font-bold num text-white">{value}</span>
        <span className="text-[8px] text-[#8fa5c0] tracking-[0.12em] mt-0.5">SMC</span>
      </div>
    </div>
  );
}

function actionMeta(sig: Signal | null) {
  if (!sig) return { text: "NO CALL YET", tone: "sky" as const, icon: <Activity size={20} /> };
  if (sig.action === "BUY_CE") return { text: "BUY CALL", tone: "green" as const, icon: <ArrowUpRight size={22} /> };
  if (sig.action === "BUY_PE") return { text: "BUY PUT", tone: "red" as const, icon: <ArrowDownRight size={22} /> };
  return { text: "WAIT", tone: "sky" as const, icon: <Ban size={20} /> };
}

export default function LuxCallPanel() {
  const {
    latestSignal, signals, signalHistory, scanning, scan, takePaper, dismiss, daily,
    setView, paperAccount, settings, setPaperMode, luxalgoAnalysis,
  } = useStore();
  const [viewMode, setViewMode] = useState<"call" | "history">("call");
  const [manualOpen, setManualOpen] = useState(false);
  const [tradeBusy, setTradeBusy] = useState(false);
  const [checkSide, setCheckSide] = useState<"bullish" | "bearish" | null>(null);

  const sig = latestSignal || signals[0] || null;
  const analysis: any = (sig as any)?.luxalgo || luxalgoAnalysis;
  const isBuy = !!sig?.action?.startsWith("BUY") && !!sig?.contract;
  const c: any = sig?.contract;
  const meta = actionMeta(sig);
  const confirmed = isConfirmedEngineSignal(sig);
  const autoEligible = isAutoEligibleEngineSignal(sig);
  const autoPaper = (settings?.paper?.mode || "manual") === "autonomous";
  const autoManagedNow = autoPaper && autoEligible && isBuy;
  const maxOpen = Math.max(1, Number((settings?.risk as any)?.max_open_positions || 1));
  const atCapacity = (paperAccount?.open_positions ?? 0) >= maxOpen;
  const tier = (sig as any)?.quality_tier || (sig as any)?.confluence?.tier;
  const rationale: string[] = sig?.rationale || [];
  const warnings: string[] = sig?.warnings || [];
  const waitReasons: string[] = sig?.no_trade_reasons || [];
  const sides = analysis?.side_scores || {};
  const activeBias = analysis?.bias === "bearish" ? "bearish" : "bullish";
  const viewSide = checkSide || activeBias;
  const viewChecks: any[] = sides?.[viewSide]?.checks || [];
  const history = useMemo(
    () => [...(signalHistory || signals || [])].filter((s: any) => !s.engine_mode || s.engine_mode === "luxalgo"),
    [signalHistory, signals],
  );
  const timestamp = sig?.created_at || sig?.generated_at;

  async function trade() {
    if (!sig?.id) return;
    setTradeBusy(true);
    try {
      await takePaper(sig.id);
      setView("paper");
    } finally {
      setTradeBusy(false);
    }
  }

  return (
    <section className="flex h-full min-h-0 flex-col overflow-hidden rounded-2xl border border-[#1d3554] bg-[#081320] text-slate-100 shadow-[0_24px_70px_-42px_#000]">
      {/* Header */}
      <div className="shrink-0 flex items-center justify-between gap-3 border-b border-[#1d3554] bg-gradient-to-r from-[#0a1b30] via-[#0b2238] to-[#081626] px-4 py-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex h-6 w-6 items-center justify-center rounded-lg border border-[#1e4e78] bg-[#0b2238] text-[#7dd3fc] shrink-0">
            <Activity size={13} />
          </span>
          <span className="text-[11.5px] font-extrabold tracking-[0.13em] text-[#e6f4ff] whitespace-nowrap">TODAY&apos;S LUX CALL</span>
          <div className="hidden md:flex items-center gap-1.5">
            <Pill tone="sky">LUXALGO SMC</Pill>
            <Pill tone="slate">5m / 15m</Pill>
            <Pill tone="slate">AI OFF</Pill>
          </div>
          <span className="text-[10px] num text-[#8fa5c0] ml-1">{timestamp ? fmt.time(timestamp) : scanning ? "reading…" : "live"}</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <div className="flex items-center rounded-lg border border-[#1d3554] bg-[#07111f] p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("call")}
              className={clsx("rounded-md px-2 py-1 text-[10px] font-semibold", viewMode === "call" ? "bg-[#12314f] text-[#bae6fd]" : "text-[#8fa5c0] hover:text-white")}
            >
              Call
            </button>
            <button
              type="button"
              onClick={() => setViewMode("history")}
              className={clsx("flex items-center gap-1 rounded-md px-2 py-1 text-[10px] font-semibold", viewMode === "history" ? "bg-[#12314f] text-[#bae6fd]" : "text-[#8fa5c0] hover:text-white")}
            >
              <History size={10} /> History <span className="num">{history.length}</span>
            </button>
          </div>
          <Tip text="Run a fresh LuxAlgo SMC scan." side="left">
            <button
              type="button"
              onClick={() => scan(false, true)}
              disabled={scanning}
              className="rounded-lg border border-[#24486d] bg-[#0d1c30] p-1.5 text-[#9fd8f7] hover:border-[#38bdf8] hover:text-white disabled:opacity-50"
              aria-label="Refresh LuxAlgo SMC"
            >
              <RefreshCw size={12} className={scanning ? "animate-spin" : ""} />
            </button>
          </Tip>
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 min-h-0 overflow-hidden">
        {viewMode === "history" ? (
          <div className="h-full overflow-y-auto overscroll-contain p-3">
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">LuxAlgo SMC history only</span>
              <span className="text-[10px] text-[#8fa5c0] num">{history.length} records</span>
            </div>
            {history.length ? (
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
                {history.slice(0, 24).map((s: any, idx: number) => {
                  const buy = String(s.action || "").startsWith("BUY");
                  return (
                    <div key={`${s.id ?? idx}-${idx}`} className="rounded-xl border border-[#1d3554] bg-[#0a1526] px-3 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 flex-wrap min-w-0">
                          <span className={clsx("text-[11px] font-bold", s.action === "BUY_CE" ? "text-emerald-300" : s.action === "BUY_PE" ? "text-rose-300" : "text-[#7dd3fc]")}>
                            {s.action === "BUY_CE" ? "CALL" : s.action === "BUY_PE" ? "PUT" : "WAIT"}
                          </span>
                          {buy && s.contract && (
                            <span className="text-[10px] text-slate-300 num">{Math.round(Number(s.contract.strike || 0))} {s.contract.option_type}</span>
                          )}
                          <Pill tone="slate">SMC</Pill>
                        </div>
                        <div className="flex items-center gap-2 shrink-0 text-[9.5px] text-[#8fa5c0] num">
                          <span className="text-white">{s.confidence}</span>
                          <span>{s.created_at ? fmt.time(s.created_at) : "—"}</span>
                        </div>
                      </div>
                      <div className="mt-1 text-[10px] text-[#9bb0c9] truncate">
                        {buy ? (s.setup?.name || "LuxAlgo SMC setup") : (s.no_trade_reasons?.[0] || "No qualified setup")}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3 text-[11px] leading-relaxed text-[#8fa5c0]">
                No LuxAlgo SMC decisions yet. Run a scan or replay; Sanyam history is kept separately.
              </div>
            )}
          </div>
        ) : (
          <div className="grid h-full min-h-0 grid-cols-1 md:grid-cols-2 xl:grid-cols-[1.12fr_1.28fr_1.08fr_0.92fr] overflow-y-auto xl:overflow-hidden">
            {/* Column 1 — call */}
            <div className="min-h-0 overflow-y-auto p-3 space-y-2.5">
              <div className={clsx(
                "rounded-xl border p-3",
                meta.tone === "green" ? "border-emerald-800/60 bg-gradient-to-br from-[#082319] via-[#0a1c16] to-[#09141f]"
                  : meta.tone === "red" ? "border-rose-800/60 bg-gradient-to-br from-[#2a1018] via-[#1b111c] to-[#09141f]"
                    : "border-[#1e4e78] bg-gradient-to-br from-[#0a2238] via-[#0a1b2f] to-[#081320]",
              )}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className={clsx(
                      "h-9 w-9 rounded-lg flex items-center justify-center shrink-0 border",
                      meta.tone === "green" ? "border-emerald-700/60 bg-emerald-950/50 text-emerald-300"
                        : meta.tone === "red" ? "border-rose-700/60 bg-rose-950/50 text-rose-300"
                          : "border-[#1e4e78] bg-[#0b2238] text-[#7dd3fc]",
                    )}>
                      {meta.icon}
                    </div>
                    <div className="min-w-0">
                      <div className={clsx(
                        "text-[24px] font-extrabold leading-none tracking-tight",
                        meta.tone === "green" ? "text-emerald-300" : meta.tone === "red" ? "text-rose-300" : "text-[#7dd3fc]",
                      )}>
                        {meta.text}
                      </div>
                      <div className="text-[10.5px] text-slate-300 mt-1 truncate">
                        {isBuy && c
                          ? `${c.moneyness ? `${c.moneyness} · ` : ""}${Math.round(Number(c.strike))} ${c.option_type} · exp ${c.expiry || "—"}`
                          : sig?.setup?.name || (analysis ? "No SMC trigger — waiting" : "Building SMC structure…")}
                      </div>
                    </div>
                  </div>
                  {sig && (
                    <Tip text="LuxAlgo SMC confluence score out of 100. Call needs ≥70 (tier A/B), ≥3/9 checks, valid SMC trigger and structural room for 2R/3R." side="left">
                      <LuxScore value={Number(sig.confidence || 0)} tone={meta.tone} />
                    </Tip>
                  )}
                </div>
                {isBuy && sig?.setup?.name && <div className="mt-1.5 text-[10.5px] text-[#8fa5c0] truncate">{sig.setup.name} · {sig.setup.timeframe}</div>}

                {isBuy && c ? (
                  <>
                    <div className="grid grid-cols-3 gap-1.5 mt-3">
                      {[
                        { label: "Entry", value: fmt.inr(c.premium, 2), tone: "text-white" },
                        { label: "Stop", value: fmt.inr(c.stop_loss?.premium, 2), tone: "text-rose-300" },
                        { label: "Target", value: fmt.inr(c.target?.premium, 2), tone: "text-emerald-300" },
                      ].map((x) => (
                        <div key={x.label} className="rounded-lg border border-[#1d3554] bg-[#07111f]/80 px-2 py-1.5">
                          <div className="text-[8.5px] uppercase tracking-[0.1em] text-[#8fa5c0]">{x.label}</div>
                          <div className={clsx("mt-0.5 text-[13.5px] font-bold num", x.tone)}>{x.value}</div>
                        </div>
                      ))}
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2 text-[10px] text-slate-300 flex-wrap">
                      <span className="num">{c.lots} lot{c.lots === 1 ? "" : "s"} · {c.quantity} qty</span>
                      <span className="num">Net R:R {fmt.num(c.fair_rr, 2)} : 1</span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1">
                      <Pill tone={confirmed ? "green" : "amber"}>{confirmed ? "CONFIRMED SMC" : "WAIT"}</Pill>
                      {tier && <Pill tone={tier === "A" ? "green" : "sky"}>Tier {tier}</Pill>}
                      <Pill tone={autoEligible ? "green" : "amber"}>{autoEligible ? (autoPaper ? "Auto paper eligible" : "Auto-eligible · Manual mode") : "Manual only"}</Pill>
                      {c.moneyness && <Pill tone="slate">{c.moneyness}</Pill>}
                    </div>
                  </>
                ) : (
                  <div className="mt-2 rounded-lg border border-[#1d3554] bg-[#07111f]/80 p-2.5">
                    <div className="text-[10.5px] font-semibold text-[#7dd3fc]">Why no call right now</div>
                    <ul className="mt-1 space-y-1">
                      {(waitReasons.length ? waitReasons.slice(0, 2) : [scanning ? "Reading completed candles and option data…" : "Waiting for a valid LuxAlgo SMC trigger."]).map((r, i) => (
                        <li key={i} className="flex gap-1.5 text-[10.5px] leading-relaxed text-slate-300">
                          <span className="mt-[5px] h-1 w-1 rounded-full bg-[#38bdf8] shrink-0" />
                          <span>{r}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] px-2.5 py-2 text-[10px] text-[#8fa5c0] leading-relaxed">
                Sanyam engine is paused in LuxAlgo mode. This call comes only from SMC structure, order blocks, FVG, equal highs/lows, MTF levels, premium/discount and net R:R gates.
              </div>
            </div>

            {/* Column 2 — confluence */}
            <div className="min-h-0 overflow-y-auto border-t md:border-t-0 md:border-l border-[#1d3554] p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Confluence filter</span>
                <span className="text-[9.5px] text-[#8fa5c0]">9 checks · weighted 100</span>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {(["bullish", "bearish"] as const).map((side) => {
                  const s = sides?.[side] || {};
                  const selected = viewSide === side;
                  return (
                    <button
                      key={side}
                      type="button"
                      onClick={() => setCheckSide(side)}
                      className={clsx(
                        "rounded-lg border px-2.5 py-1.5 text-left transition-colors",
                        selected ? "border-[#38bdf8]/70 bg-[#0d243b]" : "border-[#1d3554] bg-[#0a1526] hover:border-[#2b5b88]",
                      )}
                    >
                      <div className="flex items-center justify-between">
                        <span className={clsx("text-[9.5px] font-bold uppercase tracking-[0.05em]", side === "bullish" ? "text-emerald-300" : "text-rose-300")}>
                          {side === "bullish" ? "Bull CE" : "Bear PE"}
                        </span>
                        <span className="text-[9px] text-[#8fa5c0]">Tier {s.tier || "—"}</span>
                      </div>
                      <div className="mt-0.5 flex items-end justify-between">
                        <span className="text-[18px] font-bold leading-none num text-white">{fmt.num(s.score, 0)}<span className="text-[9px] text-[#8fa5c0]">/100</span></span>
                        <span className="text-[9.5px] text-slate-300 num">{s.passed ?? 0}/{s.total ?? 0}</span>
                      </div>
                      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-[#132844]">
                        <div className={clsx("h-full rounded-full", side === "bullish" ? "bg-emerald-400" : "bg-rose-400")} style={{ width: `${Math.max(0, Math.min(100, Number(s.score || 0)))}%` }} />
                      </div>
                    </button>
                  );
                })}
              </div>
              <div className="flex items-center justify-between px-0.5">
                <span className="text-[9.5px] text-[#8fa5c0]">Room to opposing level: {fmt.num(sides?.[viewSide]?.room, 1)} pts</span>
                <span className="text-[9.5px] text-[#8fa5c0]">Min 3 pass · score ≥70</span>
              </div>
              <div className="space-y-1">
                {viewChecks.map((chk: any) => (
                  <div key={chk.name} className={clsx(
                    "rounded-lg border px-2 py-1",
                    chk.ok ? "border-emerald-900/50 bg-emerald-950/20" : "border-[#25415f] bg-[#07111f]",
                  )}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        {chk.ok ? <Check size={10} className="shrink-0 text-emerald-300" /> : <XCircle size={10} className="shrink-0 text-[#6f8aaa]" />}
                        <span className={clsx("truncate text-[10.5px] font-semibold", chk.ok ? "text-emerald-100" : "text-slate-300")}>{chk.label}</span>
                      </div>
                      <span className={clsx("shrink-0 text-[9px] font-semibold num", chk.ok ? "text-emerald-300" : "text-[#7f96b3]")}>
                        {chk.ok ? "PASS" : "FAIL"} · {chk.weight}
                      </span>
                    </div>
                    <div className="mt-0.5 text-[9.5px] leading-snug text-[#9bb0c9] line-clamp-2" title={chk.detail}>{chk.detail}</div>
                  </div>
                ))}
                {!viewChecks.length && <div className="text-[10.5px] text-[#8fa5c0]">No analysis available yet.</div>}
              </div>
            </div>

            {/* Column 3 — rationale */}
            <div className="min-h-0 overflow-y-auto border-t md:border-t-0 md:border-l border-[#1d3554] p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Why this call</span>
                <Pill tone="slate">SMC only</Pill>
              </div>
              {isBuy && rationale.length > 0 ? (
                <div className="space-y-1.5">
                  {rationale.slice(0, 5).map((r, i) => (
                    <div key={i} className="flex gap-1.5 text-[10.5px] leading-relaxed text-slate-300">
                      <span className="mt-[2px] flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-[#1e4e78] bg-[#0b2238] text-[8.5px] font-bold text-[#7dd3fc] num">{i + 1}</span>
                      <span>{r.replace(/^(SETUP|STRUCTURE|ZONE|CONTRACT|SMC CONFLUENCE):\s*/, "")}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded-lg border border-[#1d3554] bg-[#0a1526] p-2.5 text-[10.5px] leading-relaxed text-[#9bb0c9]">
                  {waitReasons.slice(0, 3).length ? waitReasons.slice(0, 3).map((r, i) => <div key={i}>· {r}</div>) : "Waiting for a qualified SMC setup."}
                </div>
              )}
              {sig?.invalidation && (
                <div className="rounded-lg border border-amber-800/50 bg-amber-950/25 p-2">
                  <div className="text-[9.5px] font-bold uppercase tracking-[0.1em] text-amber-300">Invalidation</div>
                  <div className="mt-0.5 text-[10.5px] leading-relaxed text-amber-100/90">{sig.invalidation}</div>
                </div>
              )}
              {!!warnings.length && (
                <div className="rounded-lg border border-[#1d3554] bg-[#0a1526] p-2">
                  <div className="text-[9.5px] font-bold uppercase tracking-[0.1em] text-[#8fa5c0]">Engine notes</div>
                  <div className="mt-0.5 space-y-0.5">
                    {warnings.slice(0, 2).map((w, i) => <div key={i} className="text-[9.5px] leading-snug text-[#9bb0c9]">· {w}</div>)}
                  </div>
                </div>
              )}
              <div className="rounded-lg border border-[#1d3554] bg-[#0a1526] p-2">
                <div className="text-[9.5px] font-bold uppercase tracking-[0.1em] text-[#7dd3fc]">Gate snapshot</div>
                <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 text-[10px]">
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Score</span><span className="num text-white">{sig?.confidence ?? "—"} / min 70</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Checks</span><span className="num text-white">{sides?.[activeBias]?.passed ?? 0}/{sides?.[activeBias]?.total ?? 0} / min 3</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Net R:R</span><span className="num text-white">{c?.fair_rr != null ? `${fmt.num(c.fair_rr, 2)}R` : "2R / 3R"}</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">AI layer</span><span className="text-white">Disabled</span></div>
                </div>
              </div>
            </div>

            {/* Column 4 — execution */}
            <div className="min-h-0 overflow-y-auto border-t md:border-t-0 md:border-l border-[#1d3554] p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Paper execution</span>
                <Pill tone={autoPaper ? "green" : "slate"}>{autoPaper ? "AUTO ON" : "MANUAL"}</Pill>
              </div>
              {autoPaper && (
                <div className="rounded-lg border border-[#1e4e78] bg-[#0b2238] px-2.5 py-2 text-[10px] leading-relaxed text-slate-300">
                  <b className="text-[#bae6fd]">Autonomous paper:</b> confirmed Lux calls with tier A/B and score above the auto floor are auto-entered. AI is disabled.
                  <button type="button" className="ml-1 font-semibold text-[#7dd3fc] hover:underline" onClick={() => setPaperMode("manual")}>Switch Manual</button>
                </div>
              )}
              {isBuy ? (
                <div className="grid grid-cols-2 gap-1.5">
                  <Tip className="w-full" side="top" text={autoManagedNow
                    ? "Autonomous paper mode is ON and this confirmed Lux call is auto-eligible — the backend manages the paper entry."
                    : daily?.locked ? (daily.reason_label || "Daily paper entries are locked.")
                      : atCapacity ? `Maximum open paper positions reached (${maxOpen}).`
                        : "Open a simulated paper position at live ask plus slippage. No real order is sent."}>
                    <button
                      type="button"
                      className="btn btn-primary w-full !text-[11px] !py-1.5"
                      onClick={trade}
                      disabled={!sig?.id || !!daily?.locked || atCapacity || autoManagedNow || tradeBusy}
                    >
                      {tradeBusy ? <Loader2 size={11} className="animate-spin" /> : <Wallet size={11} />}
                      {autoManagedNow ? "Auto" : "Paper Trade"}
                    </button>
                  </Tip>
                  <button type="button" className="btn w-full !text-[11px] !py-1.5" onClick={() => sig?.id && dismiss(sig.id)} disabled={!sig?.id}>
                    <Ban size={11} /> Skip
                  </button>
                  <button type="button" className="btn btn-ghost col-span-2 !text-[10px] !py-1" onClick={() => setManualOpen(true)}>
                    <Plus size={10} /> Manual Buy CE / PE
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-1.5">
                  <button type="button" className="btn w-full !text-[11px] !py-1.5" onClick={() => scan(false)} disabled={scanning}>
                    <Clock3 size={11} /> {scanning ? "Reading…" : "Check again"}
                  </button>
                  <button type="button" className="btn btn-primary w-full !text-[11px] !py-1.5" onClick={() => setManualOpen(true)}>
                    <Plus size={11} /> Manual CE / PE
                  </button>
                </div>
              )}
              <div className="rounded-lg border border-[#1d3554] bg-[#0a1526] p-2">
                <div className="text-[9.5px] font-bold uppercase tracking-[0.1em] text-[#8fa5c0]">Account today</div>
                <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 text-[10px]">
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Day P&amp;L</span><span className="num text-white">{fmt.inr(daily?.pnl_today)}</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Open</span><span className="num text-white">{paperAccount?.open_positions ?? 0}/{maxOpen}</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Equity</span><span className="num text-white">{fmt.inr(paperAccount?.equity)}</span></div>
                  <div className="flex justify-between"><span className="text-[#8fa5c0]">Mode</span><span className="text-white">Paper</span></div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 text-[9.5px] text-[#8fa5c0]">
                <ShieldCheck size={11} className="text-[#7dd3fc]" /> No real orders · Lux structural stop / R:R exit
              </div>
            </div>
          </div>
        )}
      </div>

      {manualOpen && (
        <div className="fixed inset-0 z-[140] flex items-start justify-center bg-black/80 backdrop-blur-sm p-3 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setManualOpen(false); }}>
          <div className="w-full max-w-[820px] rounded-xl border border-[#1d3554] bg-[#0a1526] p-3 shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-1 pb-2">
              <div>
                <div className="text-[10px] uppercase tracking-[0.18em] text-[#8fa5c0]">Direct paper entry</div>
                <div className="text-[18px] font-bold leading-tight text-white">Buy Call / Put manually</div>
              </div>
              <button type="button" className="rounded-lg p-1.5 text-[#8fa5c0] hover:bg-[#12273f] hover:text-white" onClick={() => setManualOpen(false)} aria-label="Close manual order"><X size={16} /></button>
            </div>
            <ManualPaperTicket compact onDone={() => { setManualOpen(false); setView("paper"); }} />
          </div>
        </div>
      )}
    </section>
  );
}
