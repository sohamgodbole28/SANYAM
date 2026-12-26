"use client";

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, ArrowDownRight, ArrowUpRight, Ban, Check, ChevronDown, ChevronUp, Clock3, Loader2, Plus, RefreshCw, ShieldCheck, Wallet, X, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { isAutoEligibleEngineSignal, isConfirmedEngineSignal } from "@/lib/autoEligibility";
import { fmt } from "@/lib/api";
import type { Signal } from "@/lib/types";
import { Tip } from "./ui/Bits";
import ManualPaperTicket from "./ManualPaperTicket";

type LuxTab = "overview" | "checks" | "history";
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
      "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.07em] whitespace-nowrap",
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
    <div className="relative w-[70px] h-[70px] shrink-0">
      <svg viewBox="0 0 44 44" className="w-full h-full -rotate-90">
        <circle cx="22" cy="22" r="18" fill="none" stroke="#17314f" strokeWidth="3.5" />
        <circle cx="22" cy="22" r="18" fill="none" stroke={stroke} strokeWidth="3.5" strokeLinecap="round"
          strokeDasharray={`${(dash / 100) * 113} 113`} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-[19px] font-bold num text-white">{value}</span>
        <span className="text-[8.5px] text-[#8fa5c0] tracking-[0.13em] mt-0.5">SMC</span>
      </div>
    </div>
  );
}

function actionMeta(sig: Signal | null) {
  if (!sig) return { text: "NO CALL YET", tone: "sky" as const, icon: <Activity size={21} /> };
  if (sig.action === "BUY_CE") return { text: "BUY CALL", tone: "green" as const, icon: <ArrowUpRight size={23} /> };
  if (sig.action === "BUY_PE") return { text: "BUY PUT", tone: "red" as const, icon: <ArrowDownRight size={23} /> };
  return { text: "WAIT", tone: "sky" as const, icon: <Ban size={21} /> };
}

export default function LuxCallPanel() {
  const {
    latestSignal, signals, signalHistory, snapshot, scanning, scan, takePaper, dismiss, daily,
    setView, paperAccount, settings, setPaperMode, luxalgoAnalysis,
  } = useStore();
  const [tab, setTab] = useState<LuxTab>("overview");
  const [manualOpen, setManualOpen] = useState(false);
  const [tradeBusy, setTradeBusy] = useState(false);
  const [checkSide, setCheckSide] = useState<"bullish" | "bearish" | null>(null);
  const [noticeMode, setNoticeMode] = useState<"full" | "min" | "hidden">("full");

  useEffect(() => {
    try {
      const v = window.localStorage.getItem("sanyam.autoNotice");
      if (v === "min" || v === "hidden") setNoticeMode(v);
    } catch {}
  }, []);

  function updateNotice(v: "full" | "min" | "hidden") {
    setNoticeMode(v);
    try { window.localStorage.setItem("sanyam.autoNotice", v); } catch {}
  }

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
    <aside className="flex flex-col h-full max-h-full min-h-0 overflow-hidden rounded-2xl border border-[#1d3554] bg-[#081320] text-slate-100 shadow-[0_24px_70px_-42px_#000]">
      {/* Distinct LuxAlgo header */}
      <div className="shrink-0 border-b border-[#1d3554] bg-gradient-to-r from-[#0a1b30] via-[#0b2238] to-[#081626] px-4 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#1e4e78] bg-[#0b2238] text-[#7dd3fc]">
                <Activity size={14} />
              </span>
              <div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-[12px] font-extrabold tracking-[0.14em] text-[#e6f4ff]">LUXALGO SMC</span>
                  <Pill tone="sky">PAPER ONLY</Pill>
                </div>
                <div className="text-[10px] text-[#8fa5c0] mt-0.5">Smart Money Concepts decision desk</div>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <span className="text-[10px] num text-[#8fa5c0]">{timestamp ? fmt.time(timestamp) : scanning ? "reading…" : "live"}</span>
            <Tip text="Run a fresh LuxAlgo SMC scan. Only SMC structure and levels are evaluated." side="left">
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
        <div className="mt-2 flex items-center gap-1.5 flex-wrap">
          <Pill tone="slate">5m internal</Pill>
          <Pill tone="slate">15m swing</Pill>
          <Pill tone="slate">2R / 3R net</Pill>
          <Pill tone="sky">≥ 70 score</Pill>
          <Pill tone="slate">Sanyam off</Pill>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-3.5 space-y-3">
        {/* Hero call card */}
        <div className={clsx(
          "rounded-2xl border p-4 relative overflow-hidden",
          meta.tone === "green" ? "border-emerald-800/60 bg-gradient-to-br from-[#082319] via-[#0a1c16] to-[#09141f]"
            : meta.tone === "red" ? "border-rose-800/60 bg-gradient-to-br from-[#2a1018] via-[#1b111c] to-[#09141f]"
              : "border-[#1e4e78] bg-gradient-to-br from-[#0a2238] via-[#0a1b2f] to-[#081320]",
        )}>
          <div className="absolute right-0 top-0 h-28 w-28 rounded-full bg-[#38bdf8]/10 blur-2xl pointer-events-none" />
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className={clsx(
                "h-12 w-12 rounded-xl flex items-center justify-center shrink-0 border",
                meta.tone === "green" ? "border-emerald-700/60 bg-emerald-950/50 text-emerald-300"
                  : meta.tone === "red" ? "border-rose-700/60 bg-rose-950/50 text-rose-300"
                    : "border-[#1e4e78] bg-[#0b2238] text-[#7dd3fc]",
              )}>
                {meta.icon}
              </div>
              <div className="min-w-0">
                <div className={clsx(
                  "text-[31px] font-extrabold leading-none tracking-tight",
                  meta.tone === "green" ? "text-emerald-300" : meta.tone === "red" ? "text-rose-300" : "text-[#7dd3fc]",
                )}>
                  {meta.text}
                </div>
                <div className="text-[12px] text-slate-300 mt-1.5 truncate">
                  {isBuy && c
                    ? `${c.moneyness ? `${c.moneyness} · ` : ""}${Math.round(Number(c.strike))} ${c.option_type} · exp ${c.expiry || "—"}`
                    : sig?.setup?.name || (analysis ? "No SMC trigger — waiting for a qualified setup" : "Building SMC structure from completed candles…")}
                </div>
                {isBuy && sig?.setup?.name && (
                  <div className="text-[11px] text-[#8fa5c0] mt-0.5 truncate">{sig.setup.name} · {sig.setup.timeframe}</div>
                )}
              </div>
            </div>
            {sig && (
              <Tip text="LuxAlgo SMC confluence score out of 100. A call needs ≥70 (tier A or B), at least 3/9 confluence checks, a valid SMC trigger and structural room for 2R/3R." side="left">
                <LuxScore value={Number(sig.confidence || 0)} tone={meta.tone} />
              </Tip>
            )}
          </div>

          {isBuy && c ? (
            <>
              <div className="grid grid-cols-3 gap-2 mt-4">
                {[
                  { label: "Entry premium", value: fmt.inr(c.premium, 2), tone: "text-white" },
                  { label: "Structural stop", value: fmt.inr(c.stop_loss?.premium, 2), tone: "text-rose-300" },
                  { label: "R:R target", value: fmt.inr(c.target?.premium, 2), tone: "text-emerald-300" },
                ].map((x) => (
                  <div key={x.label} className="rounded-xl border border-[#1d3554] bg-[#07111f]/80 px-2.5 py-2">
                    <div className="text-[9.5px] uppercase tracking-[0.1em] text-[#8fa5c0]">{x.label}</div>
                    <div className={clsx("mt-1 text-[16px] font-bold num", x.tone)}>{x.value}</div>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-slate-300 flex-wrap">
                <span className="num">{c.lots} lot{c.lots === 1 ? "" : "s"} · {c.quantity} qty</span>
                <span className="num">Risk {fmt.inr(c.max_loss)} · Reward {fmt.inr(c.target?.net_profit)}</span>
                <span className="num text-[#7dd3fc]">Net R:R {fmt.num(c.fair_rr, 2)} : 1</span>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Pill tone={confirmed ? "green" : "amber"}>{confirmed ? "CONFIRMED SMC" : "WAIT / UNCALLED"}</Pill>
                {tier && <Pill tone={tier === "A" ? "green" : "sky"}>Tier {tier}</Pill>}
                <Pill tone={autoEligible ? "green" : "amber"}>{autoEligible ? (autoPaper ? "Auto paper eligible" : "Manual paper") : "Manual only"}</Pill>
                {c.moneyness && <Pill tone="slate">{c.moneyness}</Pill>}
                {(c.spread_pct != null) && <Pill tone="slate">Spread {fmt.num(c.spread_pct, 2)}%</Pill>}
              </div>
            </>
          ) : (
            <div className="mt-3 rounded-xl border border-[#1d3554] bg-[#07111f]/80 p-3">
              <div className="text-[11.5px] font-semibold text-[#7dd3fc]">Why no call right now</div>
              <ul className="mt-1.5 space-y-1">
                {(waitReasons.length ? waitReasons.slice(0, 3) : [scanning ? "Reading completed candles and option data…" : "Waiting for a valid LuxAlgo SMC trigger."]).map((r, i) => (
                  <li key={i} className="flex gap-2 text-[11px] leading-relaxed text-slate-300">
                    <span className="mt-[5px] h-1 w-1 rounded-full bg-[#38bdf8] shrink-0" />
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {/* Quick metrics */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
          {[
            { label: "Internal 5m", value: analysis?.internal?.trend || "—", tone: analysis?.internal?.trend === "bullish" ? "text-emerald-300" : analysis?.internal?.trend === "bearish" ? "text-rose-300" : "text-slate-300" },
            { label: "Swing 15m", value: analysis?.swing?.trend || "—", tone: analysis?.swing?.trend === "bullish" ? "text-emerald-300" : analysis?.swing?.trend === "bearish" ? "text-rose-300" : "text-slate-300" },
            { label: "Zone", value: analysis?.premium_discount?.zone || "—", tone: analysis?.premium_discount?.zone === "discount" ? "text-emerald-300" : analysis?.premium_discount?.zone === "premium" ? "text-rose-300" : "text-amber-300" },
            { label: "ATR 5m", value: fmt.num(analysis?.atr, 1), tone: "text-slate-200" },
          ].map((x) => (
            <div key={x.label} className="rounded-xl border border-[#1d3554] bg-[#0a1526] px-2.5 py-2">
              <div className="text-[9px] uppercase tracking-[0.11em] text-[#8fa5c0]">{x.label}</div>
              <div className={clsx("mt-0.5 text-[12px] font-semibold capitalize num", x.tone)}>{x.value}</div>
            </div>
          ))}
        </div>

        {/* Tabs */}
        <div className="flex items-center gap-1 rounded-xl border border-[#1d3554] bg-[#07111f] p-1">
          {([
            { id: "overview", label: "Why" },
            { id: "checks", label: "Confluence" },
            { id: "history", label: "History" },
          ] as { id: LuxTab; label: string }[]).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={clsx(
                "flex-1 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition-colors",
                tab === t.id ? "bg-[#12314f] text-[#bae6fd] shadow-[inset_0_0_0_1px_rgba(56,189,248,0.25)]" : "text-[#8fa5c0] hover:text-white",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === "overview" && (
          <div className="space-y-2.5">
            {isBuy && rationale.length > 0 && (
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[10.5px] font-bold uppercase tracking-[0.13em] text-[#7dd3fc]">LuxAlgo SMC rationale</span>
                  <Pill tone="slate">SMC only</Pill>
                </div>
                <div className="space-y-2">
                  {rationale.slice(0, 6).map((r, i) => (
                    <div key={i} className="flex gap-2 text-[11.5px] leading-relaxed text-slate-300">
                      <span className="mt-[3px] flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-[#1e4e78] bg-[#0b2238] text-[9px] font-bold text-[#7dd3fc] num">{i + 1}</span>
                      <span>{r.replace(/^(SETUP|STRUCTURE|ZONE|CONTRACT|SMC CONFLUENCE):\s*/, "")}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {sig?.invalidation && (
              <div className="rounded-xl border border-amber-800/50 bg-amber-950/25 p-3">
                <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-amber-300">Invalidation</div>
                <div className="mt-1 text-[11.5px] leading-relaxed text-amber-100/90">{sig.invalidation}</div>
              </div>
            )}

            {!!waitReasons.length && !isBuy && (
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
                <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">What is missing</div>
                <div className="mt-1.5 space-y-1">
                  {waitReasons.slice(0, 4).map((r, i) => (
                    <div key={i} className="text-[11.5px] leading-relaxed text-slate-300">· {r}</div>
                  ))}
                </div>
              </div>
            )}

            {!!warnings.length && (
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
                <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#8fa5c0]">Engine notes</div>
                <div className="mt-1 space-y-1">
                  {warnings.slice(0, 3).map((w, i) => <div key={i} className="text-[11px] leading-relaxed text-slate-400">· {w}</div>)}
                </div>
              </div>
            )}

            <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
              <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">Call gate snapshot</div>
              <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]">
                <div className="flex justify-between"><span className="text-[#8fa5c0]">Score</span><span className="num text-white">{sig?.confidence ?? "—"} / 100</span></div>
                <div className="flex justify-between"><span className="text-[#8fa5c0]">Minimum</span><span className="num text-white">70</span></div>
                <div className="flex justify-between"><span className="text-[#8fa5c0]">Checks</span><span className="num text-white">{sides?.[activeBias]?.passed ?? 0}/{sides?.[activeBias]?.total ?? 0}</span></div>
                <div className="flex justify-between"><span className="text-[#8fa5c0]">Minimum</span><span className="num text-white">3 / 9</span></div>
                <div className="flex justify-between"><span className="text-[#8fa5c0]">Net R:R</span><span className="num text-white">{c?.fair_rr != null ? `${fmt.num(c.fair_rr, 2)}R` : "≥ 2R"}</span></div>
                <div className="flex justify-between"><span className="text-[#8fa5c0]">AI layer</span><span className="text-white">Disabled</span></div>
              </div>
            </div>
          </div>
        )}

        {tab === "checks" && (
          <div className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2">
              {(["bullish", "bearish"] as const).map((side) => {
                const s = sides?.[side] || {};
                const selected = viewSide === side;
                return (
                  <button
                    key={side}
                    type="button"
                    onClick={() => setCheckSide(side)}
                    className={clsx(
                      "rounded-xl border p-3 text-left transition-colors",
                      selected ? "border-[#38bdf8]/70 bg-[#0d243b]" : "border-[#1d3554] bg-[#0a1526] hover:border-[#2b5b88]",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={clsx("text-[11px] font-bold uppercase tracking-[0.08em]", side === "bullish" ? "text-emerald-300" : "text-rose-300")}>
                        {side === "bullish" ? "Bullish CE" : "Bearish PE"}
                      </span>
                      <span className="text-[10px] text-[#8fa5c0] num">Tier {s.tier || "—"}</span>
                    </div>
                    <div className="mt-1.5 flex items-end justify-between">
                      <span className="text-[24px] font-bold num text-white leading-none">{fmt.num(s.score, 0)}<span className="text-[10px] text-[#8fa5c0]">/100</span></span>
                      <span className="text-[10.5px] text-slate-300 num">{s.passed ?? 0}/{s.total ?? 0}</span>
                    </div>
                    <div className="mt-2 h-1.5 rounded-full bg-[#132844] overflow-hidden">
                      <div
                        className={clsx("h-full rounded-full", side === "bullish" ? "bg-emerald-400" : "bg-rose-400")}
                        style={{ width: `${Math.max(0, Math.min(100, Number(s.score || 0)))}%` }}
                      />
                    </div>
                    <div className="mt-1.5 text-[10px] text-[#8fa5c0]">Room {fmt.num(s.room, 1)} pts</div>
                  </button>
                );
              })}
            </div>
            <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3">
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">
                  {viewSide === "bullish" ? "Bullish" : "Bearish"} confluence checks
                </span>
                <span className="text-[10px] text-[#8fa5c0] num">weighted 100</span>
              </div>
              <div className="space-y-2">
                {viewChecks.map((chk: any) => (
                  <div key={chk.name} className={clsx(
                    "rounded-lg border px-2.5 py-2",
                    chk.ok ? "border-emerald-900/50 bg-emerald-950/20" : "border-[#25415f] bg-[#07111f]",
                  )}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        {chk.ok ? <Check size={11} className="text-emerald-300 shrink-0" /> : <XCircle size={11} className="text-[#6f8aaa] shrink-0" />}
                        <span className={clsx("text-[11.5px] font-semibold truncate", chk.ok ? "text-emerald-100" : "text-slate-300")}>{chk.label}</span>
                      </div>
                      <span className={clsx("text-[10px] font-semibold num shrink-0", chk.ok ? "text-emerald-300" : "text-[#7f96b3]")}>
                        {chk.ok ? "PASS" : "FAIL"} · {chk.weight}
                      </span>
                    </div>
                    <div className="mt-1 text-[10.5px] leading-relaxed text-[#9bb0c9]">{chk.detail}</div>
                  </div>
                ))}
                {!viewChecks.length && <div className="text-[11px] text-[#8fa5c0]">No analysis available yet.</div>}
              </div>
            </div>
          </div>
        )}

        {tab === "history" && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between px-1">
              <span className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#7dd3fc]">LuxAlgo SMC history only</span>
              <span className="text-[10px] text-[#8fa5c0] num">{history.length} records</span>
            </div>
            {history.slice(0, 16).map((s: any, idx: number) => {
              const buy = String(s.action || "").startsWith("BUY");
              return (
                <div key={`${s.id ?? idx}-${idx}`} className="rounded-xl border border-[#1d3554] bg-[#0a1526] px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 flex-wrap min-w-0">
                      <span className={clsx("text-[11px] font-bold", s.action === "BUY_CE" ? "text-emerald-300" : s.action === "BUY_PE" ? "text-rose-300" : "text-[#7dd3fc]")}>
                        {s.action === "BUY_CE" ? "CALL" : s.action === "BUY_PE" ? "PUT" : "WAIT"}
                      </span>
                      {buy && s.contract && (
                        <span className="text-[10.5px] text-slate-300 num">{Math.round(Number(s.contract.strike || 0))} {s.contract.option_type}</span>
                      )}
                      <Pill tone="slate">LUX SMC</Pill>
                      {s.engine_mode && s.engine_mode !== "luxalgo" && <Pill tone="amber">{s.engine_mode}</Pill>}
                    </div>
                    <div className="flex items-center gap-2 shrink-0 text-[10px] text-[#8fa5c0] num">
                      <span className="text-white">{s.confidence}</span>
                      <span>{s.created_at ? fmt.time(s.created_at) : "—"}</span>
                    </div>
                  </div>
                  <div className="mt-1 text-[10.5px] text-[#9bb0c9] truncate">
                    {buy ? (s.setup?.name || "LuxAlgo SMC setup") : (s.no_trade_reasons?.[0] || "No qualified setup")}
                  </div>
                </div>
              );
            })}
            {!history.length && (
              <div className="rounded-xl border border-[#1d3554] bg-[#0a1526] p-3 text-[11px] leading-relaxed text-[#8fa5c0]">
                No LuxAlgo SMC decisions yet. Automatic decisions appear here at the configured scan cadence; Sanyam history is kept separately.
              </div>
            )}
          </div>
        )}
      </div>

      {/* Footer actions */}
      <div className="shrink-0 border-t border-[#1d3554] bg-[#07111f] p-3 space-y-2">
        {autoPaper && noticeMode === "full" && (
          <div className="flex items-start gap-2 rounded-xl border border-[#1e4e78] bg-[#0b2238] px-2.5 py-2">
            <ShieldCheck size={12} className="mt-0.5 shrink-0 text-[#7dd3fc]" />
            <span className="text-[10.5px] leading-relaxed text-slate-300 min-w-0">
              <b className="text-[#bae6fd]">Autonomous paper is ON.</b> Confirmed LuxAlgo SMC calls with tier A/B and score above the auto floor are paper-entered automatically; Lux advisory calls are manual-only and AI is disabled.
            </span>
            <button type="button" className="ml-auto shrink-0 text-[10px] font-semibold text-[#7dd3fc] hover:underline" onClick={() => setPaperMode("manual")}>
              Manual
            </button>
            <button type="button" onClick={() => updateNotice("min")} className="shrink-0 text-[#8fa5c0] hover:text-white" aria-label="Minimize notice"><ChevronDown size={12} /></button>
          </div>
        )}
        {autoPaper && noticeMode === "min" && (
          <div className="flex items-center gap-2 rounded-lg border border-[#1e4e78] bg-[#0b2238] px-2.5 py-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-[#38bdf8] animate-pulse" />
            <button type="button" className="text-[10px] text-slate-300 hover:text-white" onClick={() => updateNotice("full")}>
              <ChevronUp size={10} className="inline mr-1" /> Lux auto paper ON
            </button>
            <button type="button" className="ml-auto text-[10px] font-semibold text-[#7dd3fc] hover:underline" onClick={() => setPaperMode("manual")}>Manual</button>
          </div>
        )}

        {isBuy ? (
          <div className="grid grid-cols-2 gap-2">
            <Tip className="w-full" side="top" text={autoManagedNow
              ? "Autonomous paper mode is ON and this confirmed LuxAlgo call is auto-eligible — the backend manages the paper entry."
              : daily?.locked ? (daily.reason_label || "Daily paper entries are locked.")
                : atCapacity ? `Maximum open paper positions reached (${maxOpen}). Close one or raise Max open positions in Settings.`
                  : "Open a simulated paper position at the live ask plus slippage. No real order is sent."}>
              <button
                type="button"
                className="btn btn-primary w-full !text-[12px]"
                onClick={trade}
                disabled={!sig?.id || !!daily?.locked || atCapacity || autoManagedNow || tradeBusy}
              >
                {tradeBusy ? <Loader2 size={12} className="animate-spin" /> : <Wallet size={12} />}
                {autoManagedNow ? "Auto-managed" : "Paper Trade"}
              </button>
            </Tip>
            <button type="button" className="btn w-full !text-[12px]" onClick={() => sig?.id && dismiss(sig.id)} disabled={!sig?.id}>
              <Ban size={12} /> Skip
            </button>
            <button type="button" className="btn btn-ghost col-span-2 !text-[10.5px] !py-1.5" onClick={() => setManualOpen(true)}>
              <Plus size={11} /> Manual Buy CE / PE
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className="btn w-full !text-[12px]" onClick={() => scan(false)} disabled={scanning}>
              <Clock3 size={12} /> {scanning ? "Reading market…" : "Check again"}
            </button>
            <button type="button" className="btn btn-primary w-full !text-[12px]" onClick={() => setManualOpen(true)}>
              <Plus size={12} /> Manual CE / PE
            </button>
          </div>
        )}

        <div className="grid grid-cols-4 gap-1 text-[10px] text-[#8fa5c0] pt-0.5">
          <span>Paper only</span>
          <span className="num text-center">Day {fmt.inr(daily?.pnl_today)}</span>
          <span className="num text-center">Open {paperAccount?.open_positions ?? 0}/{maxOpen}</span>
          <span className="num text-right">Eq {fmt.inr(paperAccount?.equity)}</span>
        </div>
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
    </aside>
  );
}
