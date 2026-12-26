"use client";

import { useEffect, useState } from "react";
import {
  ArrowDownRight, ArrowUpRight, Ban, Check, ChevronDown, ChevronUp, Clock3, Loader2, Plus, ShieldAlert, Sparkles, Wallet, X, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { isAutoEligibleEngineSignal, isConfirmedEngineSignal } from "@/lib/autoEligibility";
import { fmt } from "@/lib/api";
import type { Signal } from "@/lib/types";
import { Chip, Hint, SectionTitle, Tip } from "./ui/Bits";
import HypothesisCard from "./HypothesisCard";
import SignalTraceModal from "./SignalTraceModal";
import ManualPaperTicket from "./ManualPaperTicket";

type CallTab = "why" | "checklist" | "audit" | "recent";

function Ring({ value, label = "CONF" }: { value: number; label?: string }) {
  const tone = value >= 80 ? "#22c55e" : value >= 65 ? "#ff8a3d" : "#ef4444";
  return (
    <div className="relative w-[64px] h-[64px] shrink-0">
      <svg viewBox="0 0 44 44" className="w-full h-full -rotate-90">
        <circle cx="22" cy="22" r="18" fill="none" stroke="#2a2a32" strokeWidth="3.5" />
        <circle cx="22" cy="22" r="18" fill="none" stroke={tone} strokeWidth="3.5" strokeLinecap="round"
          strokeDasharray={`${(value / 100) * 113} 113`} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-[17px] font-semibold num">{value}</span>
        <span className="text-[10.5px] text-[var(--color-dim)] tracking-[0.14em] mt-0.5">{label}</span>
      </div>
    </div>
  );
}

function actionLabel(sig: Signal | null) {
  if (!sig) return { text: "READING MARKET", tone: "muted" as const, icon: <Sparkles size={20} /> };
  if (sig.action === "BUY_CE") return { text: "BUY CALL", tone: "up" as const, icon: <ArrowUpRight size={22} /> };
  if (sig.action === "BUY_PE") return { text: "BUY PUT", tone: "down" as const, icon: <ArrowDownRight size={22} /> };
  return { text: "WAIT", tone: "warn" as const, icon: <Ban size={20} /> };
}

export default function AICallPanel() {
  const {
    latestSignal, signals, signalHistory, snapshot, scanning, scan, takePaper, dismiss, daily, setView, paperAccount, settings, setPaperMode,
    engineMode, luxalgoAnalysis,
  } = useStore();
  const [tab, setTab] = useState<CallTab>("why");
  const [traceId, setTraceId] = useState<number | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [noticeMode, setNoticeMode] = useState<"full" | "min" | "hidden">("full");
  const [tradingHistoryId, setTradingHistoryId] = useState<number | null>(null);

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
  const isLux = engineMode === "luxalgo" || (sig as any)?.engine_mode === "luxalgo";
  const lx: any = (sig as any)?.luxalgo || luxalgoAnalysis;
  const isBuy = !!sig?.action?.startsWith("BUY") && !!sig.contract;
  const maxOpen = Math.max(1, Number((settings?.risk as any)?.max_open_positions || 1));
  const atCapacity = (paperAccount?.open_positions ?? 0) >= maxOpen;
  const autoPaper = (settings?.paper?.mode || "manual") === "autonomous";
  const fastScan = settings?.risk?.decision_trigger === "instant";
  const autoSeconds = fastScan
    ? Number(settings?.risk?.decision_scan_seconds || 5)
    : Number(settings?.paper?.autonomous_scan_seconds || 60);
  const label = actionLabel(sig);
  const c = sig?.contract;
  const ctx = sig?.context;
  const sent = ctx?.sentiment?.score;
  const tier = sig?.confluence?.tier;
  const confidenceKind = (sig as any)?.confidence_kind;
  const ringLabel = confidenceKind === "readiness" ? "READY" : confidenceKind === "preopen" ? "PRE-OPEN" : "CONF";
  const trend = isLux
    ? (lx?.colored_trend || lx?.bias || "neutral")
    : (ctx?.htf?.ema || snapshot?.indicators?.["5m"]?.ema_alignment || "neutral");
  const board: any[] = (sig as any)?.strategy_board || [];
  const switchedFrom = (sig as any)?.strategy_switch_from;
  const forming = (sig as any)?.bar_complete === false || (ctx as any)?.scalp?.bar_complete === false;
  const confirmed = isConfirmedEngineSignal(sig);
  const autoEligible = isAutoEligibleEngineSignal(sig);
  const autoManagedNow = autoPaper && autoEligible;
  const confidenceLevel = (sig as any)?.confidence_level || (confirmed ? "—" : "LOW");
  const advisoryReasons: string[] = (sig as any)?.advisory_reasons || [];
  const qualityScore = Number((sig as any)?.quality_score ?? (sig as any)?.raw_score ?? sig?.confidence ?? 0);
  const qualityTier = (sig as any)?.quality_tier || null;
  const qualityPassed = (sig as any)?.quality_passed;
  const qualityTotal = (sig as any)?.quality_total;
  const highQualityAdvisory = !confirmed && !!(sig as any)?.high_quality_advisory;
  const smallTarget = (c as any)?.small_target || (sig as any)?.small_target;
  const smallTargetOn = !!(smallTarget && smallTarget.enabled) || !!(sig as any)?.small_target_enabled;

  async function trade() {
    if (!sig?.id) return;
    await takePaper(sig.id);
    setView("paper");
  }

  async function tradeHistorySignal(s: any) {
    if (!s?.id) return;
    setTradingHistoryId(Number(s.id));
    try {
      await takePaper(Number(s.id));
    } finally {
      setTradingHistoryId(null);
    }
  }

  const validityTone = (v: any): "up" | "down" | "warn" | "muted" =>
    v?.tone === "up" ? "up" : v?.tone === "down" ? "down" : v?.tone === "warn" ? "warn" : "muted";
  const historyTradeLabel = (v: any, busy: boolean) =>
    busy ? "Buying…" : (v?.status === "stale" || v?.status === "window_closed") ? "Trade anyway" : "Paper Trade";

  const deepAi: any = settings?.ai?.deep;
  const aiEnabled = !!settings?.ai?.enabled && (
    deepAi?.provider === "mock" || deepAi?.provider === "ollama"
    || !!(deepAi?.has_key || (deepAi?.api_key && deepAi.api_key !== ""))
  );
  const tabs: { id: CallTab; label: string }[] = [
    { id: "why", label: "Why" },
    { id: "checklist", label: "Checklist" },
    { id: "recent", label: "History" },
  ];

  return (
    <aside className="panel flex flex-col h-full max-h-full min-h-0 overflow-hidden">
      <div className="px-4 py-3 border-b border-[var(--color-line)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-semibold tracking-[0.18em] text-[var(--color-muted)]">TODAY&apos;S CALL</span>
          {isLux && <Chip tone="warn">LUXALGO SMC</Chip>}
          <Hint text={isLux
            ? "LuxAlgo SMC mode is independent from Sanyam. The call is the highest-confluence Smart Money Concepts setup, or WAIT if none qualifies. AI adjustment is disabled."
            : "One decision at a time. Sanyam shows the highest-quality setup, or WAIT if none qualifies."} />
        </div>
        <div className="flex items-center gap-1.5">
          {forming && (
            <Tip text="Live forming candle: strategies are re-checked every scan and the call can switch to whichever strategy is active now. Paper entries need two consecutive confirmations.">
              <Chip tone="warn">FORMING</Chip>
            </Tip>
          )}
          <span className="text-[10.5px] text-[var(--color-dim)] num">
            {sig?.created_at || sig?.generated_at ? fmt.time(sig.created_at || sig.generated_at || "") : scanning ? "reading…" : "live"}
          </span>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-3.5 space-y-3">
        <div className={clsx(
          "rounded-xl border p-4 relative overflow-hidden",
          label.tone === "up" ? "border-[#245233] bg-[#12251a]"
            : label.tone === "down" ? "border-[#5a2a2e] bg-[#2a1518]"
              : "border-[var(--color-line)] bg-[#17171b]",
        )}>
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className={clsx(
                "w-11 h-11 rounded-lg flex items-center justify-center shrink-0 border",
                label.tone === "up" ? "bg-[#14331f] border-[#245233] text-[var(--color-up)]"
                  : label.tone === "down" ? "bg-[#2a1518] border-[#5a2a2e] text-[var(--color-down)]"
                    : "bg-[#1e1e24] border-[var(--color-line2)] text-[var(--color-warn)]",
              )}>
                {label.icon}
              </div>
              <div className="min-w-0">
                <div className={clsx("display text-[33px] leading-none tracking-tight", label.tone === "up" ? "text-[var(--color-up)]" : label.tone === "down" ? "text-[var(--color-down)]" : "text-[var(--color-warn)]")}>
                  {label.text}
                </div>
                <div className="text-[11.5px] text-[var(--color-muted)] mt-1.5 truncate">
                  {isBuy && c ? `${c.moneyness ? `${c.moneyness} · ` : ""}${c.strike} ${c.option_type} · ${c.expiry || ""}` : sig?.setup?.name || (board.length ? `Monitoring ${board.length} strateg${board.length === 1 ? "y" : "ies"} · WAIT` : "No qualified setup")}
                </div>
                {isBuy && sig?.setup?.name && (
                  <div className="text-[10.5px] text-[var(--color-dim)] mt-0.5 truncate">{sig.setup.name}</div>
                )}
              </div>
            </div>
            {sig && (
              <Tip
                text={isLux
                  ? "LuxAlgo SMC confluence score (0-100) from swing/internal structure, coloured trend, premium/discount, order block, FVG, equal highs/lows, MTF levels and R:R room. Confirmed threshold 70."
                  : confidenceKind === "readiness"
                  ? "Scalp readiness from the 8-filter checklist. Not a trade confidence until a setup triggers."
                  : !confirmed && qualityScore > 0
                    ? `Advisory confidence is capped at ${sig?.confidence}/100 by a blocked filter. Underlying setup quality ${qualityScore}/100${qualityTier ? ` · tier ${qualityTier}` : ""}${qualityPassed != null ? ` · ${qualityPassed}/${qualityTotal} checks` : ""}.${autoEligible ? " Quality rule met: auto-eligible for autonomous paper entry." : ""}`
                    : "Deterministic setup score from the active strategy and checklist. 80+ strong, 65–79 acceptable, below 65 WAIT."}
                side="left"
              >
                <Ring value={sig.confidence} label={ringLabel} />
              </Tip>
            )}
          </div>

          {isBuy && c ? (
            <>
              <div className="grid grid-cols-3 gap-2 mt-4">
                <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                  <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Entry</div>
                  <div className="text-[17px] font-semibold num mt-0.5">₹{fmt.num(c.premium, 2)}</div>
                </div>
                <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                  <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Stop</div>
                  <div className="text-[17px] font-semibold num mt-0.5 text-[var(--color-down)]">₹{fmt.num(c.stop_loss?.premium, 2)}</div>
                </div>
                <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                  <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Target</div>
                  <div className="text-[17px] font-semibold num mt-0.5 text-[var(--color-up)]">₹{fmt.num(c.target?.premium, 2)}</div>
                </div>
              </div>
              <div className="flex items-center justify-between mt-3 text-[10.5px] text-[var(--color-dim)] num">
                <span>{c.lots} lot{c.lots > 1 ? "s" : ""} · {c.quantity} qty</span>
                <span>Risk {fmt.inr(c.max_loss)} · Reward {fmt.inr(c.target?.net_profit)}</span>
              </div>
            </>
          ) : (
            <div className="mt-3.5 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3 text-[11px] leading-relaxed text-[var(--color-muted)]">
              {(sig?.no_trade_reasons?.[0] || (scanning ? "Reading price, structure and option data…" : "Waiting for a clean setup. WAIT is a valid decision.")).slice(0, 220)}
            </div>
          )}
          {isBuy && !confirmed && (
            <div className="mt-2.5 rounded-lg border border-[#5a3a22] bg-[#1a1712] px-2.5 py-2 text-[10.5px] leading-snug text-[var(--color-warn)]">
              <b>{autoEligible ? (highQualityAdvisory ? "HIGH-QUALITY AUTO-ELIGIBLE ADVISORY" : "AUTO-ELIGIBLE ADVISORY") : (highQualityAdvisory ? "HIGH-QUALITY ADVISORY" : "ADVISORY")} · confidence {sig?.confidence}/100{qualityTier ? ` · setup quality ${qualityScore}/100 (${qualityTier}${qualityPassed != null ? `, ${qualityPassed}/${qualityTotal}` : ""})` : ""}.</b>{" "}
              { autoEligible
                ? "Quality rule met (Q > 55 and tier A or B). Autonomous paper mode may take this call automatically; failed filters remain visible below and manual review is still advised."
                : highQualityAdvisory
                  ? "Strong underlying setup, but the advisory auto-entry rule is not met (needs Q > 55 and tier A or B; C/D excluded). Review the failed filter(s) below and decide manually."
                  : "Lower-confidence setup: advisory auto-entry rule not met (needs Q > 55 and tier A or B; C/D excluded). Review the failed filters below; place it manually only if you accept the risk." }
            </div>
          )}
          {isBuy && confirmed && !autoEligible && (
            <div className="mt-2.5 rounded-lg border border-[#5a3a22] bg-[#1a1712] px-2.5 py-2 text-[10.5px] leading-snug text-[var(--color-warn)]">
              <b>CONFIRMED BUT MANUAL-ONLY · tier {qualityTier || "—"}{qualityPassed != null ? ` (${qualityPassed}/${qualityTotal})` : ""}.</b>{" "}
              Auto-entry excludes C and D tiers even for confirmed setups. {(sig as any)?.auto_eligibility_reason || "Place manually if you accept the risk."}
            </div>
          )}
        </div>

        {isBuy && (
          <div className="flex flex-wrap gap-1.5">
            {c?.moneyness && (
              <Tip text={c.moneyness === "ITM" ? "In-the-money option: confidence ≥60 calls prefer 1-strike ITM for better delta and lower theta burn." : "At-the-money option."}>
                <Chip tone={c.moneyness === "ITM" ? "up" : "info"}>{c.moneyness}</Chip>
              </Tip>
            )}
            {smallTargetOn && (
              <Tip text={`Small-target mode: net target +₹${fmt.num(smallTarget?.net_profit ?? c?.target?.net_profit, 0)} / max net loss −₹${fmt.num(smallTarget?.max_loss_net ?? c?.max_loss, 0)} after charges and two-tick slippage. Spread ${fmt.num(smallTarget?.spread_points, 2)} pts vs stop room ${fmt.num(smallTarget?.stop_room_points, 2)} pts.`}>
                <Chip tone="warn">SMALL-TARGET · NET +₹{fmt.num(smallTarget?.net_profit ?? c?.target?.net_profit, 0)} / −₹{fmt.num(smallTarget?.max_loss_net ?? c?.max_loss, 0)}</Chip>
              </Tip>
            )}
            {!confirmed && qualityScore > 0 && (
              <Tip text={`Underlying setup quality before the 45 advisory confidence cap: ${qualityScore}/100${qualityTier ? ` · tier ${qualityTier}` : ""}${qualityPassed != null ? ` · ${qualityPassed}/${qualityTotal} checklist checks passed` : ""}`}>
                <Chip tone={highQualityAdvisory || autoEligible ? "warn" : "muted"}>{highQualityAdvisory ? "HQ ADVISORY " : "QUALITY "}{qualityScore}{qualityTier ? ` · ${qualityTier}` : ""}</Chip>
              </Tip>
            )}
            {!confirmed && autoEligible && (
              <Tip text="Auto-eligible advisory: quality > 55 and tier A or B. Autonomous paper mode may enter it automatically; early ignition stays manual-only.">
                <Chip tone="warn">AUTO-ELIGIBLE</Chip>
              </Tip>
            )}
            {!autoEligible && (
              <Tip text={String((sig as any)?.auto_eligibility_reason || "C and D tiers are excluded from auto-entry; place manually if you accept the risk.")}>
                <Chip tone="warn">MANUAL-ONLY{qualityTier ? ` · TIER ${qualityTier}` : ""}</Chip>
              </Tip>
            )}
            <Tip text={isLux
              ? "Confirmed LuxAlgo SMC call: SMC structure + confluence score passed the quality gate (A/B tier). Autonomous paper mode may enter it on the configured A/B rule."
              : confirmed
              ? "Confirmed calls pass every engine gate and may be auto-papered when Autonomous mode is ON."
              : autoEligible
                ? "Auto-eligible advisory: failed one or more filters, but quality > 55 and tier A or B, so autonomous paper mode may place it. Filters remain visible below."
                : "Advisory calls that do not meet the auto-entry rule are shown for manual judgement only. They are never auto-traded."}>
              <Chip tone={confirmed ? "up" : "warn"}>{confirmed ? `CONFIRMED · ${confidenceLevel}` : `${autoEligible ? "AUTO-ADVISORY" : "ADVISORY"} · ${confidenceLevel}`}</Chip>
            </Tip>
            <Tip text={isLux
              ? "Structure-coloured trend from the LuxAlgo SMC engine (internal/swing structure)."
              : "Higher-timeframe trend alignment from the 15m/5m structure."}>
              <Chip tone={trend === "bullish" ? "up" : trend === "bearish" ? "down" : "muted"}>TREND {String(trend).toUpperCase()}</Chip>
            </Tip>
            {tier && (
              <Tip text={isLux
                ? "LuxAlgo SMC confluence grade from its independent checklist. A is strongest; C/D stays WAIT."
                : "Scalp checklist grade from the 8 filters. A is strongest; D is usually a stand-aside."}>
                <Chip tone={tier === "A" ? "up" : tier === "B" ? "info" : tier === "C" ? "warn" : "down"}>{isLux ? "SMC" : "CHECKLIST"} {tier}</Chip>
              </Tip>
            )}
            {(sig as any)?.scan_meta?.trigger === "instant" && (
              <Tip text="Fast scan: the backend re-checked the live feed. The setup still uses completed candles; this is not an intrabar entry. The stop remains mandatory.">
                <Chip tone="warn">FAST SCAN</Chip>
              </Tip>
            )}

          </div>
        )}

        <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-1 flex items-center gap-0.5">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={clsx(
                "rounded-md px-2.5 py-1.5 text-[11px] font-medium transition-colors",
                tab === t.id ? "bg-[#2a2a32] text-[var(--color-fg)]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === "why" && sig && (
          <div className="space-y-2 animate-in">
            <HypothesisCard h={(sig as any).hypothesis} />
            {!confirmed && advisoryReasons.length > 0 && (
              <div className="rounded-md border border-[#5a3a22] bg-[#1a1712] px-2.5 py-2 text-[10.5px] leading-snug text-[var(--color-warn)]">
                <b>Why this is advisory:</b> {advisoryReasons.slice(0, 3).join(" · ")}
              </div>
            )}
            {switchedFrom && (
              <div className="rounded-md border border-[#5a3a22] bg-[#1a1712] px-2.5 py-2 text-[11px] leading-snug text-[var(--color-warn)]">
                <b>Adaptive switch:</b> {switchedFrom.name} is no longer the active setup. The call now uses <b>{sig?.setup?.name || "the current strategy"}</b>. All enabled strategies are re-checked every scan.
              </div>
            )}
            <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">{isLux ? "LuxAlgo SMC rationale" : "engine rationale"}</span>}>Why this call</SectionTitle>
            {(sig.rationale || []).slice(0, isLux ? 6 : 4).map((r, i) => (
              <div key={i} className="flex gap-2 text-[11px] leading-snug">
                <span className={clsx("mt-[5px] w-1 h-1 rounded-full shrink-0", i === 0 ? "bg-[var(--color-up)]" : "bg-[var(--color-warn)]")} />
                <span className="text-[var(--color-muted)]">{r.replace(/^(LEVEL|OI|PATTERN|TREND\/FLOW|SETUP|STRUCTURE|ZONE|CONTRACT|SMC CONFLUENCE):\s*/, "")}</span>
              </div>
            ))}
            {sig.invalidation && (
              <div className="rounded-md border border-[#5a2a2e] bg-[#2a1416] p-2 text-[11px] text-[#f87171]">
                <b className="font-semibold">Invalidation:</b> {sig.invalidation}
              </div>
            )}
            {!isBuy && !!(sig.no_trade_reasons || []).length && (
              <div className="rounded-md border border-[#5a3a22] bg-[#1a1712] p-2 text-[10.5px] leading-snug text-[var(--color-warn)]">
                <b className="font-semibold">Wait reasons:</b> {(sig.no_trade_reasons || []).slice(0, 3).join(" · ")}
              </div>
            )}
            {(sig.warnings || []).slice(0, 3).map((w, i) => (
              <div key={i} className="text-[10.5px] text-[var(--color-warn)] leading-snug">· {w}</div>
            ))}
            {sig.ai?.key_risk && (
              <div className="flex gap-1.5 text-[11px] leading-snug text-[var(--color-warn)]">
                <ShieldAlert size={10} className="mt-0.5 shrink-0" /> {sig.ai.key_risk}
              </div>
            )}
          </div>
        )}

        {tab === "checklist" && sig && (
          <div className="space-y-3 animate-in">
            {!!board.length && (
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Strategy monitor</span>
                  <span className="text-[9.5px] text-[var(--color-dim)]">all enabled · every scan</span>
                </div>
                <div className="space-y-1.5">
                  {board.map((b: any) => {
                    const fm = b.formation;
                    const missingStages = fm ? (fm.stages || []).filter((st: any) => !st.ok) : [];
                    const tone = b.state === "ACTIVE" ? "text-[var(--color-up)]" : b.state === "ADVISORY" || b.state === "BLOCKED" || b.state === "FORMING" ? "text-[var(--color-warn)]" : "text-[var(--color-dim)]";
                    return (
                      <div key={b.strategy_id} title={b.reason} className={clsx("rounded px-2 py-1.5 text-[11px]", b.chosen ? "border border-[#245233] bg-[#12251a]" : "border border-transparent bg-[#0e0e12]")}>
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className={clsx("w-1.5 h-1.5 rounded-full shrink-0", b.state === "ACTIVE" ? "bg-[var(--color-up)]" : b.state === "ADVISORY" || b.state === "BLOCKED" || b.state === "FORMING" ? "bg-[var(--color-warn)]" : "bg-[#3a3a44]")} />
                            <span className="truncate">{b.name}</span>
                            {(b.side || fm?.side) && <span className="text-[9.5px] text-[var(--color-dim)]">{(b.side || fm?.side) === "bullish" ? "CE" : "PE"}</span>}
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {b.chosen && <span className="text-[9.5px] font-semibold text-[var(--color-up)]">CALL</span>}
                            <span className={clsx("text-[9.5px] font-semibold", tone)}>{b.state}</span>
                            {fm ? <span className="num text-[9.5px] text-[var(--color-dim)]">{fm.formed}/{fm.total}</span> : b.score ? <span className="num text-[10px] text-[var(--color-dim)]">{b.score}</span> : null}
                          </div>
                        </div>
                        {fm && (
                          <div className="mt-1.5 space-y-1.5">
                            <div className="h-1 rounded-full bg-[#22222a] overflow-hidden">
                              <div className={clsx("h-full rounded-full transition-all", b.state === "ACTIVE" ? "bg-[var(--color-up)]" : "bg-[var(--color-warn)]")} style={{ width: `${Math.max(0, Math.min(100, Number(fm.progress || 0)))}%` }} />
                            </div>
                            <div className="grid grid-cols-2 gap-x-2 gap-y-1">
                              {(fm.stages || []).map((st: any) => (
                                <div key={st.key} className="flex items-center gap-1 min-w-0 text-[9.5px]" title={st.detail}>
                                  {st.ok ? <Check size={10} className="text-[var(--color-up)] shrink-0" /> : <span className="w-2 h-2 rounded-full border border-[var(--color-dim)] shrink-0" />}
                                  <span className={clsx("truncate", st.ok ? "text-[var(--color-muted)]" : "text-[var(--color-dim)]")}>{st.label}</span>
                                </div>
                              ))}
                            </div>
                            {b.state !== "ACTIVE" && !!missingStages.length && (
                              <div className="rounded border border-[#5a3a22] bg-[#1a1712] p-1.5 space-y-1">
                                <div className="text-[9px] uppercase tracking-[0.12em] text-[var(--color-warn)]">Missing for activation</div>
                                {missingStages.map((st: any) => (
                                  <div key={st.key} className="text-[9.5px] leading-snug text-[var(--color-muted)]">
                                    <b className="font-semibold text-[var(--color-warn)]">{st.label}:</b> {st.detail}
                                  </div>
                                ))}
                              </div>
                            )}
                            {b.state === "ACTIVE" && (
                              <div className="text-[9.5px] leading-snug text-[var(--color-up)]">All setup stages formed. Strategy is active and can set the call.</div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="mt-1.5 text-[9.5px] leading-snug text-[var(--color-dim)]">The active strategy sets the call; when it stops qualifying, the next valid strategy can take over on any scan. FORMING shows completed setup stages and the exact remaining blockers before ACTIVE.</div>
              </div>
            )}
            {isLux ? (
              <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11.5px] text-[var(--color-muted)]">
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Setup</span><span className="text-right">{sig.setup?.name || "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Timeframe</span><span>{sig.setup?.timeframe || "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Internal / Swing</span><span>{lx?.internal?.trend || "—"} / {lx?.swing?.trend || "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Coloured trend</span><span>{lx?.colored_trend || "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Premium / Discount</span><span className="num">{lx?.premium_discount?.zone || "—"} · {fmt.num(Number(lx?.premium_discount?.position_pct || 0) * 100, 1)}%</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Dealing range</span><span className="num">{fmt.num(lx?.premium_discount?.range_low, 0)} – {fmt.num(lx?.premium_discount?.range_high, 0)}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Active OBs</span><span className="num">{[...(lx?.order_blocks?.internal || []), ...(lx?.order_blocks?.swing || [])].filter((o: any) => o?.active).length}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Active FVGs</span><span className="num">{(lx?.fvgs || []).filter((g: any) => g?.active).length}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Equal H / L</span><span className="num">{(lx?.equal_highs || []).length} / {(lx?.equal_lows || []).length}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Spread</span><span className="num">{c?.spread_pct != null ? `${c.spread_pct}%` : "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Charges</span><span className="num">{c?.friction?.pct != null ? `${c.friction.pct}%` : "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Target / stop</span><span className="num">{c?.target?.points != null ? `+₹${fmt.num(c.target.points, 0)} / −₹${fmt.num(c.stop_loss?.points, 0)}` : "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Net R:R</span><span className="num">{c?.fair_rr != null ? `${fmt.num(c.fair_rr, 2)} : 1` : "—"}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">MTF daily</span><span className="num">{fmt.num(lx?.mtf?.daily?.low, 0)} – {fmt.num(lx?.mtf?.daily?.high, 0)}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">MTF weekly</span><span className="num">{fmt.num(lx?.mtf?.weekly?.low, 0)} – {fmt.num(lx?.mtf?.weekly?.high, 0)}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">MTF monthly</span><span className="num">{fmt.num(lx?.mtf?.monthly?.low, 0)} – {fmt.num(lx?.mtf?.monthly?.high, 0)}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">IV / Δ</span><span className="num">{fmt.num(c?.iv, 1)}% / {fmt.num(c?.delta, 2)}</span></div>
                <div className="flex justify-between"><span className="text-[var(--color-dim)]">Θ / DTE</span><span className="num">{fmt.num(c?.theta, 1)} / {c?.days_to_expiry ?? "—"}</span></div>
              </div>
            ) : (
            <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11.5px] text-[var(--color-muted)]">
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Setup</span><span className="text-right">{sig.setup?.name || "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Timeframe</span><span>{sig.setup?.timeframe || "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Spread</span><span className="num">{c?.spread_pct != null ? `${c.spread_pct}%` : "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Charges</span><span className="num">{c?.friction?.pct != null ? `${c.friction.pct}%` : "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Target / stop</span><span className="num">{c?.target?.points != null ? `+₹${fmt.num(c.target.points, 0)} / −₹${fmt.num(c.stop_loss?.points, 0)}` : "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">PCR</span><span className="num">{fmt.num(snapshot?.option_chain?.pcr, 2)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Max pain</span><span className="num">{fmt.num(snapshot?.option_chain?.max_pain, 0)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">IV / Δ</span><span className="num">{fmt.num(c?.iv, 1)}% / {fmt.num(c?.delta, 2)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Θ / DTE</span><span className="num">{fmt.num(c?.theta, 1)} / {c?.days_to_expiry ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">OI walls</span><span className="num">{fmt.num(snapshot?.option_chain?.walls?.support_strike, 0)} / {fmt.num(snapshot?.option_chain?.walls?.resistance_strike, 0)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">ADX / RSI</span><span className="num">{fmt.num((snapshot?.indicators?.["5m"] as any)?.adx?.adx, 1)} / {fmt.num(snapshot?.indicators?.["5m"]?.rsi14, 1)}</span></div>
            </div>
            )}
            {isBuy && (c as any)?.sizing && (
              <div className="text-[10.5px] text-[var(--color-dim)] num">
                {c?.lots} lot · risk/lot {fmt.inr((c as any)?.sizing?.risk_per_lot)} · binding {(c as any)?.sizing?.binding_constraint}
              </div>
            )}
            {ctx?.checks && (
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                <div className="flex items-center gap-1.5 flex-wrap mb-2">
                  <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">
                    {isLux ? "LuxAlgo SMC confluence" : ctx.market_scan ? "Scalp readiness" : "Checklist"} {ctx.passed}/{ctx.total}
                  </span>
                  {ctx.tier && <Chip tone={ctx.tier === "A" ? "up" : ctx.tier === "B" ? "info" : ctx.tier === "C" ? "warn" : "down"}>TIER {ctx.tier}</Chip>}
                  {ctx.bias && <Chip tone={ctx.bias === "bullish" ? "up" : "down"}>BIAS {String(ctx.bias).toUpperCase()}</Chip>}
                  {ctx.score != null && (
                    <span className="num text-[10.5px] text-[var(--color-gold)]">
                      {isLux ? "CONFLUENCE" : ctx.market_scan ? "READINESS" : "SCORE"} {fmt.num(ctx.score, 0)}/100
                    </span>
                  )}
                  <Hint text={isLux
                    ? "LuxAlgo SMC confluence checks evaluated on completed candles: swing/internal structure, coloured trend, premium/discount, order block, fair value gap, equal highs/lows, MTF highs/lows and structural R:R room."
                    : "All scalp filters are evaluated on the latest snapshot. Green = pass, red = fail; the note shows the measured values."} />
                </div>
                <div className="space-y-1.5">
                  {ctx.checks.map((chk: any, i: number) => (
                    <div key={i} className="flex items-start gap-1.5 text-[10.5px]">
                      <span className={clsx("mt-0.5 shrink-0", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                        {chk.ok ? <Check size={9} /> : <XCircle size={9} />}
                      </span>
                      <div className="min-w-0">
                        <span className={clsx("font-semibold text-[11.5px]", chk.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")}>
                          {String(chk.name || "").replaceAll("_", " ")}
                        </span>
                        <span className={clsx("ml-1 text-[10px]", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                          {chk.ok ? "PASS" : "FAIL"}
                        </span>
                        <div className="text-[10.5px] text-[var(--color-dim)] leading-snug">{chk.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "audit" && aiEnabled && sig && (
          <div className="space-y-2 animate-in text-[11px]">
            <SectionTitle right={sig.ai?.enabled ? <Chip tone="violet"><Sparkles size={8} /> {sig.ai.verdict}</Chip> : undefined}>AI review</SectionTitle>
            {sig.ai?.enabled ? (
              <>
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                    <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Verdict</div>
                    <div className="mt-0.5 font-semibold">{sig.ai.verdict}</div>
                  </div>
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2">
                    <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Confidence</div>
                    <div className="mt-0.5 font-semibold num">{sig.ai.confidence_adjustment != null ? `${sig.ai.confidence_adjustment > 0 ? "+" : ""}${sig.ai.confidence_adjustment}` : "—"}</div>
                  </div>
                </div>
                {sig.ai.key_risk && <div className="text-[var(--color-warn)] leading-snug">{sig.ai.key_risk}</div>}
                {sig.ai.grounded != null && <div className="text-[var(--color-dim)] leading-snug">Grounded in verified numbers: {sig.ai.grounded ? "yes" : "no"}</div>}
                <div className="flex flex-wrap gap-1.5">
                  {(sig.ai.nodes || []).map((n: any, i: number) => (
                    <Chip key={i} tone={n.ok ? "up" : "warn"}>{n.node || n.name} {n.ok ? "ok" : "failed"}</Chip>
                  ))}
                </div>
                <p className="text-[10.5px] text-[var(--color-dim)] leading-snug">The AI can confirm, downgrade or veto a deterministic call. It never creates prices or trades on its own.</p>
              </>
            ) : (
              <div className="text-[var(--color-dim)] leading-relaxed">AI audit is off. The deterministic engine is fully authoritative.</div>
            )}
          </div>
        )}

        {tab === "recent" && (() => {
          const history = (signalHistory && signalHistory.length ? signalHistory : signals) || [];
          return (
            <div className="space-y-1.5 animate-in">
              <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">auto + manual · latest first</span>}>Decision history</SectionTitle>
              {history.slice(0, 14).map((s, idx) => {
                const isBuy = String(s.action || "").startsWith("BUY");
                const advisory = (s as any).confirmed === false || (s as any).call_tier === "advisory";
                const wait = (s as any).no_trade_reasons?.[0] || "No qualified setup";
                const sub = isBuy ? (s.setup?.name || "Low-confidence setup") : wait;
                const v = (s as any).validity;
                const vt = validityTone(v);
                const qScore = (s as any).quality_score ?? (s as any).raw_score;
                const qTier = (s as any).quality_tier;
                const hq = !!(s as any).high_quality_advisory;
                const autoOk = isAutoEligibleEngineSignal(s);
                const busy = !!s.id && tradingHistoryId === Number(s.id);
                const alreadyPaper = String((s as any).status || "").toUpperCase() === "PAPER_OPEN";
                return (
                  <div
                    key={`${s.id ?? "live"}-${idx}`}
                    className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] hover:border-[#5a3a22]"
                  >
                    <div className="flex items-start gap-2 px-2.5 py-2">
                      <button
                        type="button"
                        onClick={() => s.id && setTraceId(Number(s.id))}
                        className="min-w-0 flex-1 text-[11px] text-left"
                      >
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className={clsx("font-semibold", s.action === "BUY_CE" ? "text-[var(--color-up)]" : s.action === "BUY_PE" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                            {s.action === "BUY_CE" ? "CALL" : s.action === "BUY_PE" ? "PUT" : "WAIT"}
                          </span>
                          {isBuy && <span className="text-[var(--color-muted)] num">{s.contract?.strike || "—"} {s.contract?.option_type || ""}{s.contract?.moneyness ? ` · ${s.contract.moneyness}` : ""}</span>}
                          {isBuy && (advisory
                            ? <span className={clsx("text-[9px] font-semibold uppercase tracking-wider", hq || autoOk ? "text-[var(--color-gold)]" : "text-[var(--color-warn)]")}>{hq ? "HQ ADVISORY" : "Advisory"}{autoOk ? " · AUTO" : " · MANUAL"} · {qScore != null ? `Q${qScore}${qTier ? ` ${qTier}` : ""}` : (s as any).confidence_level || "LOW"}</span>
                            : <span className={clsx("text-[9px] font-semibold uppercase tracking-wider", autoOk ? "text-[var(--color-up)]" : "text-[var(--color-warn)]")}>Confirmed{autoOk ? "" : " · MANUAL"} · {qScore != null ? `Q${qScore}${qTier ? ` ${qTier}` : ""}` : ""}</span>)}
                          {(s as any).strategy_switch_from && <span className="text-[9px] text-[var(--color-warn)]">SWITCH</span>}
                          {(s as any).engine_mode === "luxalgo" && <span className="text-[9px] font-semibold text-[#ff8a3d]">LUX SMC</span>}
                        </div>
                        <div className="text-[10px] text-[var(--color-dim)] truncate mt-0.5">{sub}</div>
                        {isBuy && v && (
                          <div className="text-[9.5px] text-[var(--color-dim)] leading-snug mt-1 line-clamp-2">{v.reason}</div>
                        )}
                      </button>
                      <div className="flex flex-col items-end gap-1 shrink-0 text-[var(--color-dim)] num">
                        <div className="flex items-center gap-2 text-[10px]">
                          <span>{s.id ? `#${s.id}` : "live"}</span>
                          <span>{s.confidence}</span>
                          <span>{s.created_at ? fmt.time(s.created_at) : "—"}</span>
                        </div>
                        {isBuy && v && (
                          <>
                            <div className="flex items-center gap-1.5">
                              <Chip tone={vt}>{v.label}</Chip>
                              {v.ltp != null && (
                                <span className={clsx("font-semibold text-[10px]", vt === "up" ? "text-[var(--color-up)]" : vt === "down" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                                  ₹{fmt.num(v.ltp, 2)}
                                </span>
                              )}
                              {v.change_pct != null && (
                                <span className={clsx("text-[9px]", Number(v.change_pct) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                                  {Number(v.change_pct) >= 0 ? "+" : ""}{fmt.num(v.change_pct, 1)}%
                                </span>
                              )}
                            </div>
                            {!!s.id && (
                              <Tip text={v.allow_trade
                                ? `Take this rule-based call in the paper book at the live ask (1 lot, original SL ₹${v.stop ?? "—"} / TP ₹${v.target ?? "—"}). Auto-monitored for SL/TP/reversal.`
                                : `Direct paper trade disabled: ${v.reason}`} side="left">
                                <button
                                  type="button"
                                  className={clsx(
                                    "btn !px-1.5 !py-0.5 !text-[9.5px] gap-1",
                                    !v.allow_trade || alreadyPaper ? "btn-ghost opacity-50"
                                      : vt === "up" ? "btn-primary" : "btn-ghost border-[#5a3a22] !text-[var(--color-warn)]",
                                  )}
                                  disabled={!v.allow_trade || busy || alreadyPaper}
                                  onClick={(e) => { e.stopPropagation(); tradeHistorySignal(s); }}
                                >
                                  {busy ? <Loader2 size={9} className="animate-spin" /> : <Wallet size={9} />}
                                  {alreadyPaper ? "Open" : historyTradeLabel(v, busy)}
                                </button>
                              </Tip>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
              {!history.length && <div className="text-[11px] text-[var(--color-dim)]">No decisions recorded yet. Automatic decisions appear here at the configured decision cadence.</div>}
            </div>
          );
        })()}

      </div>

      <div className="shrink-0 border-t border-[var(--color-line)] p-3 space-y-2 bg-[#111114]">
        {autoPaper && noticeMode === "full" && (
          <div className="flex items-center gap-2 rounded-md border border-[#5a3a22] bg-[#1a1712] px-2.5 py-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-orange)] animate-pulse shrink-0" />
            <span className="text-[10.5px] text-[var(--color-muted)] min-w-0">
              Autonomous paper is ON — <b>confirmed</b> calls and <b>auto-eligible advisories</b> (Q &gt; 55 and tier A or B) are placed for you while the market is open. Other advisory calls stay manual; early ignition is always manual.{fastScan ? " Fast scan only checks more often; setups still use completed candles." : ""}
            </span>
            <div className="ml-auto flex items-center gap-1.5 shrink-0">
              <button className="text-[10px] font-semibold text-[var(--color-orange)] hover:underline" onClick={() => setPaperMode("manual")}>
                Switch to Manual
              </button>
              <Tip text="Minimize this notice" side="top">
                <button type="button" onClick={() => updateNotice("min")} aria-label="Minimize autonomous notice" className="rounded p-1 text-[var(--color-dim)] hover:bg-[#2a2a32] hover:text-[var(--color-fg)]">
                  <ChevronDown size={12} />
                </button>
              </Tip>
              <Tip text="Dismiss this notice (restore by clicking the Auto chip or via Paper page)" side="top">
                <button type="button" onClick={() => updateNotice("hidden")} aria-label="Dismiss autonomous notice" className="rounded p-1 text-[var(--color-dim)] hover:bg-[#2a2a32] hover:text-[var(--color-fg)]">
                  <X size={12} />
                </button>
              </Tip>
            </div>
          </div>
        )}
        {autoPaper && noticeMode === "min" && (
          <div className="flex items-center gap-2 rounded-md border border-[var(--color-line)] bg-[#14110e] px-2.5 py-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-orange)]" />
            <button type="button" className="flex items-center gap-1 text-[10px] text-[var(--color-muted)] hover:text-[var(--color-fg)]" onClick={() => updateNotice("full")}>
              <ChevronUp size={11} /> Auto paper ON · confirmed + qualified advisory
            </button>
            <button className="ml-auto text-[10px] font-semibold text-[var(--color-orange)] hover:underline" onClick={() => setPaperMode("manual")}>
              Switch to Manual
            </button>
          </div>
        )}
        {isBuy ? (
          <div className="grid grid-cols-2 gap-2">
            <Tip className="w-full" text={autoManagedNow ? "Autonomous paper mode is ON and this call is auto-eligible (confirmed or advisory with Q > 55 and tier A or B) — the system handles it automatically. To place any call manually, switch to Manual mode." : advisoryReasons.length || !confirmed ? "Advisory call: review the failed filters and accept the risk. This places a simulated paper position at the ask plus slippage; no real order is sent." : atCapacity ? `Maximum open positions reached (${maxOpen}). Close one or raise Max open positions in Settings.` : "Open a simulated paper position at the current ask plus slippage. No real order is sent."} side="top">
              <button className="btn btn-primary w-full !text-[12px]" onClick={trade} disabled={!sig?.id || !!daily?.locked || atCapacity || autoManagedNow}>
                <Wallet size={12} /> {autoManagedNow ? "Auto-managed" : autoPaper && !confirmed ? "Paper Trade (Manual)" : "Paper Trade"}
              </button>
            </Tip>
            <Tip className="w-full" text="Skip this call. It is logged as a shadow trade so you can review what would have happened." side="top">
              <button className="btn w-full !text-[12px]" onClick={() => sig?.id && dismiss(sig.id)} disabled={!sig?.id}>
                <Ban size={12} /> Skip
              </button>
            </Tip>
            <button className="btn btn-ghost col-span-2 !text-[10.5px] !py-1.5" onClick={() => setManualOpen(true)}>
              <Plus size={11} /> Manual Buy CE / PE
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <Tip text="Run the engine again. It will re-check price, structure and option data before producing a call." side="top">
              <button className="btn w-full !text-[12px]" onClick={() => scan(true)} disabled={scanning}>
                <Clock3 size={12} /> {scanning ? "Reading market…" : "Check again"}
              </button>
            </Tip>
            <Tip text="Open the manual paper ticket to buy any CE or PE strike directly — available even when the engine is WAIT." side="top">
              <button className="btn btn-primary w-full !text-[12px]" onClick={() => setManualOpen(true)}>
                <Plus size={12} /> Manual CE / PE
              </button>
            </Tip>
          </div>
        )}
        <div className="grid grid-cols-4 gap-1 text-[10.5px] text-[var(--color-dim)]">
          <Tip text="This terminal is paper-only. No broker order endpoint exists."><span>Paper only</span></Tip>
          <Tip text="Realized and unrealized P&L for today."><span className="num text-center">Day {fmt.inr(daily?.pnl_today)}</span></Tip>
          <Tip text={`Open paper positions. Configured maximum: ${maxOpen}.`}><span className="num text-center">Open {paperAccount?.open_positions ?? 0}/{maxOpen}</span></Tip>
          <Tip text="Paper account equity including open mark-to-market."><span className="num text-right">Eq {fmt.inr(paperAccount?.equity)}</span></Tip>
        </div>
      </div>
      {manualOpen && (
        <div className="fixed inset-0 z-[140] flex items-start justify-center bg-black/80 backdrop-blur-sm p-3 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setManualOpen(false); }}>
          <div className="w-full max-w-[820px] rounded-xl border border-[var(--color-line2)] bg-[#111114] p-3 shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-1 pb-2">
              <div>
                <div className="text-[10px] uppercase tracking-[0.18em] text-[var(--color-dim)]">Direct paper entry</div>
                <div className="display text-[18px] leading-tight">Buy Call / Put manually</div>
              </div>
              <button className="btn btn-ghost !p-1.5" onClick={() => setManualOpen(false)} aria-label="Close manual order"><X size={16} /></button>
            </div>
            <ManualPaperTicket compact onDone={() => { setManualOpen(false); setView("paper"); }} />
          </div>
        </div>
      )}
      <SignalTraceModal signalId={traceId} onClose={() => setTraceId(null)} />
    </aside>
  );
}
