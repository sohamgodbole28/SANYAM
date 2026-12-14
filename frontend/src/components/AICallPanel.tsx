"use client";

import { useState } from "react";
import {
  ArrowDownRight, ArrowUpRight, Ban, Check, Clock3, ShieldAlert, Sparkles, Wallet, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import type { Signal } from "@/lib/types";
import { Chip, Hint, SectionTitle, Tip } from "./ui/Bits";
import HypothesisCard from "./HypothesisCard";

type CallTab = "why" | "context" | "audit" | "recent";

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
    latestSignal, signals, snapshot, scanning, scan, takePaper, dismiss, daily, setView, paperAccount, settings, setPaperMode,
  } = useStore();
  const [tab, setTab] = useState<CallTab>("why");
  const sig = latestSignal || signals[0] || null;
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
  const trend = ctx?.htf?.ema || snapshot?.indicators?.["5m"]?.ema_alignment || "neutral";
  const pattern = sig?.setup?.pattern?.name || snapshot?.patterns?.["5m"]?.slice(-1)?.[0]?.name || "—";

  async function trade() {
    if (!sig?.id) return;
    await takePaper(sig.id);
    setView("paper");
  }

  const tabs: { id: CallTab; label: string; tip: string }[] = [
    { id: "why", label: "Why", tip: "The plain-language rationale, invalidation and warnings." },
    { id: "context", label: "Context", tip: "Setup, confluence checks, market regime, option greeks and risk settings." },
    { id: "audit", label: "AI audit", tip: "What the optional AI reviewer said, and whether its output was grounded in verified numbers." },
    { id: "recent", label: "Recent", tip: "The most recent calls from this session." },
  ];

  return (
    <aside className="panel flex flex-col h-full min-h-0 overflow-hidden">
      <div className="px-4 py-3 border-b border-[var(--color-line)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-semibold tracking-[0.18em] text-[var(--color-muted)]">TODAY&apos;S CALL</span>
          <Hint text="One decision at a time. Sanyam shows the highest-quality setup, or WAIT if none qualifies." />
        </div>
        <span className="text-[10.5px] text-[var(--color-dim)] num">
          {sig?.created_at || sig?.generated_at ? fmt.time(sig.created_at || sig.generated_at || "") : scanning ? "reading…" : "live"}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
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
                  {isBuy && c ? `${c.strike} ${c.option_type} · ${c.expiry || ""}` : sig?.setup?.name || "No qualified setup"}
                </div>
              </div>
            </div>
            {sig && (
              <Tip
                text={confidenceKind === "readiness"
                  ? "Scalp checklist: 9/21 EMA, VWAP, ADX, RSI, ATR, futures volume and the session window. This is not a trade confidence until a setup triggers."
                  : "Confidence score from the deterministic engine: setup quality, confluence, trend and option-chain confirmation. 80+ is strong, 65–79 is acceptable, below 65 is usually WAIT."}
                side="left"
              >
                <Ring value={sig.confidence} label={ringLabel} />
              </Tip>
            )}
          </div>

          {isBuy && c ? (
            <>
              <div className="grid grid-cols-3 gap-2 mt-4">
                <Tip className="w-full" text="Suggested option premium. Paper fills use the live ask plus one tick of slippage.">
                  <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                    <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Entry</div>
                    <div className="text-[17px] font-semibold num mt-0.5">₹{fmt.num(c.premium, 2)}</div>
                  </div>
                </Tip>
                <Tip className="w-full" text="Hard stop for this option premium. The broker also respects the wider ATR stop when needed.">
                  <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                    <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Stop</div>
                    <div className="text-[17px] font-semibold num mt-0.5 text-[var(--color-down)]">₹{fmt.num(c.stop_loss?.premium, 2)}</div>
                  </div>
                </Tip>
                <Tip className="w-full" text="Net target after statutory charges. A 1:1 reward mode, if enabled, sets this from the rupee risk instead of the default percentage.">
                  <div className="w-full rounded-lg bg-[#0b0b0e] border border-[var(--color-line)] p-2.5 text-left">
                    <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-[0.12em]">Target</div>
                    <div className="text-[17px] font-semibold num mt-0.5 text-[var(--color-up)]">₹{fmt.num(c.target?.premium, 2)}</div>
                  </div>
                </Tip>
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
        </div>

        {isBuy && (
          <div className="flex flex-wrap gap-1.5">
            <Tip text="Higher-timeframe trend alignment from the 15m/5m structure.">
              <Chip tone={trend === "bullish" ? "up" : trend === "bearish" ? "down" : "muted"}>TREND {String(trend).toUpperCase()}</Chip>
            </Tip>
            {tier && (
              <Tip text="Scalp checklist grade from the 8 filters. A is strongest; D is usually a stand-aside.">
                <Chip tone={tier === "A" ? "up" : tier === "B" ? "info" : tier === "C" ? "warn" : "down"}>CHECKLIST {tier}</Chip>
              </Tip>
            )}
            {(sig as any)?.scan_meta?.trigger === "instant" && (
              <Tip text="Fast scan: the backend re-checked the live feed. The setup still uses completed candles; this is not an intrabar entry. The stop remains mandatory.">
                <Chip tone="warn">FAST SCAN</Chip>
              </Tip>
            )}
            {sent != null && (
              <Tip text="Deterministic sentiment from news, PCR, VIX and event risk. Positive means tailwind for calls.">
                <Chip tone={sent > 0.12 ? "up" : sent < -0.12 ? "down" : "muted"}>SENT {sent >= 0 ? "+" : ""}{Number(sent).toFixed(2)}</Chip>
              </Tip>
            )}
            <Tip text="The rejection/trigger candle pattern that armed this setup.">
              <Chip tone="muted">PATTERN {String(pattern).slice(0, 18)}</Chip>
            </Tip>
          </div>
        )}

        <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-1 flex items-center gap-0.5">
          {tabs.map((t) => (
            <Tip key={t.id} text={t.tip} side="bottom">
              <button
                onClick={() => setTab(t.id)}
                className={clsx(
                  "rounded-md px-2.5 py-1.5 text-[11px] font-medium transition-colors",
                  tab === t.id ? "bg-[#2a2a32] text-[var(--color-fg)]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]",
                )}
              >
                {t.label}
              </button>
            </Tip>
          ))}
        </div>

        {tab === "why" && sig && (
          <div className="space-y-2 animate-in">
            <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">engine rationale</span>}>Why this call</SectionTitle>
            {(sig.rationale || []).slice(0, 4).map((r, i) => (
              <div key={i} className="flex gap-2 text-[11px] leading-snug">
                <span className={clsx("mt-[5px] w-1 h-1 rounded-full shrink-0", i === 0 ? "bg-[var(--color-up)]" : "bg-[var(--color-warn)]")} />
                <span className="text-[var(--color-muted)]">{r.replace(/^(LEVEL|OI|PATTERN|TREND\/FLOW):\s*/, "")}</span>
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

        {tab === "context" && sig && (
          <div className="space-y-3 animate-in">
            <HypothesisCard h={(sig as any).hypothesis} />
            <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px] text-[var(--color-muted)]">
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Setup</span><span className="text-right">{sig.setup?.name || "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Timeframe</span><span>{sig.setup?.timeframe || "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Spread</span><span className="num">{c?.spread_pct != null ? `${c.spread_pct}%` : "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Charges</span><span className="num">{c?.friction?.pct != null ? `${c.friction.pct}%` : "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Reward mode</span><span className="num">{c?.target?.target_rr ? `${c.target.target_rr}:1 net` : "premium points"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Exit policy</span><span className="num text-right">{Number((settings?.risk as any)?.profit_lock_trigger_pct) > 0 ? `lock ${(settings!.risk as any).profit_lock_trigger_pct}% / give ${(settings!.risk as any).profit_lock_giveback_pct || 0}%` : "SL / target"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Momentum exit</span><span className="num">{(settings?.risk as any)?.momentum_exit ? `${(settings!.risk as any).momentum_minutes || 1}m · gate ${(settings!.risk as any).momentum_score_min ?? 0.1}` : "off"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">PCR</span><span className="num">{fmt.num(snapshot?.option_chain?.pcr, 2)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Max pain</span><span className="num">{fmt.num(snapshot?.option_chain?.max_pain, 0)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">IV / Δ</span><span className="num">{fmt.num(c?.iv, 1)}% / {fmt.num(c?.delta, 2)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">Θ / DTE</span><span className="num">{fmt.num(c?.theta, 1)} / {c?.days_to_expiry ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">OI walls</span><span className="num">{fmt.num(snapshot?.option_chain?.walls?.support_strike, 0)} / {fmt.num(snapshot?.option_chain?.walls?.resistance_strike, 0)}</span></div>
              <div className="flex justify-between"><span className="text-[var(--color-dim)]">ADX / RSI</span><span className="num">{fmt.num((snapshot?.indicators?.["5m"] as any)?.adx?.adx, 1)} / {fmt.num(snapshot?.indicators?.["5m"]?.rsi14, 1)}</span></div>
            </div>
            {isBuy && (c as any)?.sizing && (
              <div className="rounded-md border border-[var(--color-line)] bg-[#0e0c09] p-2.5">
                <div className="label flex items-center gap-1.5">
                  Why this size
                  <Hint text="Lots are the smaller of the budget limit and the risk limit. The binding constraint is the one that decided the final size." />
                </div>
                <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px] text-[var(--color-muted)]">
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Risk / lot</span><span className="num">{fmt.inr((c as any).sizing.risk_per_lot)}</span></div>
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Cost / lot</span><span className="num">{fmt.inr((c as any).sizing.cost_per_lot)}</span></div>
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Budget allows</span><span className="num">{(c as any).sizing.max_lots_by_budget} lots</span></div>
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Risk allows</span><span className="num">{(c as any).sizing.max_lots_by_risk} lots</span></div>
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Binding</span><span className="num capitalize">{(c as any).sizing.binding_constraint}</span></div>
                  <div className="flex justify-between"><span className="text-[var(--color-dim)]">Deployed</span><span className="num">{fmt.inr((c as any).sizing.deployed_capital)}</span></div>
                </div>
              </div>
            )}
            {ctx?.checks && (
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                <div className="flex items-center gap-1.5 flex-wrap mb-2">
                  <span className="text-[10.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">
                    {ctx.market_scan ? "Scalp readiness" : "Checklist"} {ctx.passed}/{ctx.total}
                  </span>
                  {ctx.tier && <Chip tone={ctx.tier === "A" ? "up" : ctx.tier === "B" ? "info" : ctx.tier === "C" ? "warn" : "down"}>TIER {ctx.tier}</Chip>}
                  {ctx.bias && <Chip tone={ctx.bias === "bullish" ? "up" : "down"}>BIAS {String(ctx.bias).toUpperCase()}</Chip>}
                  {ctx.score != null && (
                    <span className="num text-[10.5px] text-[var(--color-gold)]">
                      {ctx.market_scan ? "READINESS" : "SCORE"} {fmt.num(ctx.score, 0)}/100
                    </span>
                  )}
                  <Hint text="All scalp filters are evaluated on the latest snapshot. Green = pass, red = fail; the note shows the measured values." />
                </div>
                <div className="space-y-1.5">
                  {ctx.checks.map((chk: any, i: number) => (
                    <div key={i} className="flex items-start gap-1.5 text-[10.5px]">
                      <span className={clsx("mt-0.5 shrink-0", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                        {chk.ok ? <Check size={9} /> : <XCircle size={9} />}
                      </span>
                      <div className="min-w-0">
                        <span className={clsx("font-semibold", chk.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")}>
                          {String(chk.name || "").replaceAll("_", " ")}
                        </span>
                        <span className={clsx("ml-1 text-[9.5px]", chk.ok ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                          {chk.ok ? "PASS" : "FAIL"}
                        </span>
                        <div className="text-[9.5px] text-[var(--color-dim)] leading-snug">{chk.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "audit" && sig && (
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

        {tab === "recent" && (
          <div className="space-y-1.5 animate-in">
            <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">latest first</span>}>Recent calls</SectionTitle>
            {signals.slice(0, 6).map((s) => (
              <div key={s.id} className="flex items-center justify-between rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2.5 py-2 text-[11px]">
                <div className="flex items-center gap-2">
                  <span className={clsx("font-semibold", s.action === "BUY_CE" ? "text-[var(--color-up)]" : s.action === "BUY_PE" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                    {s.action === "BUY_CE" ? "CALL" : s.action === "BUY_PE" ? "PUT" : "WAIT"}
                  </span>
                  <span className="text-[var(--color-muted)] num">{s.contract?.strike || "—"} {s.contract?.option_type || ""}</span>
                </div>
                <div className="flex items-center gap-3 text-[var(--color-dim)] num">
                  <span>{s.confidence}</span>
                  <span>{s.created_at ? fmt.time(s.created_at) : "—"}</span>
                </div>
              </div>
            ))}
            {!signals.length && <div className="text-[11px] text-[var(--color-dim)]">No calls recorded yet.</div>}
          </div>
        )}
      </div>

      <div className="shrink-0 border-t border-[var(--color-line)] p-3 space-y-2 bg-[#111114]">
        {autoPaper && (
          <div className="flex items-center gap-2 rounded-md border border-[#5a3a22] bg-[#1a1712] px-2.5 py-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-orange)] animate-pulse" />
            <span className="text-[10.5px] text-[var(--color-muted)]">
              Autonomous paper is ON — entries are placed for you every {autoSeconds}s while the market is open.{fastScan ? " Fast scan only checks more often; setups still use completed candles." : ""}
            </span>
            <button className="ml-auto text-[10px] font-semibold text-[var(--color-orange)] hover:underline" onClick={() => setPaperMode("manual")}>
              Switch to Manual
            </button>
          </div>
        )}
        {isBuy ? (
          <div className="grid grid-cols-2 gap-2">
            <Tip className="w-full" text={autoPaper ? "Autonomous paper mode is ON. Switch to Manual in the header or Paper page to place this order yourself." : atCapacity ? `Maximum open positions reached (${maxOpen}). Close one or raise Max open positions in Settings.` : "Open a simulated paper position at the current ask plus slippage. No real order is sent."} side="top">
              <button className="btn btn-primary w-full !text-[12px]" onClick={trade} disabled={!sig?.id || !!daily?.locked || atCapacity || autoPaper}>
                <Wallet size={12} /> Paper Trade
              </button>
            </Tip>
            <Tip className="w-full" text="Skip this call. It is logged as a shadow trade so you can review what would have happened." side="top">
              <button className="btn w-full !text-[12px]" onClick={() => sig?.id && dismiss(sig.id)} disabled={!sig?.id}>
                <Ban size={12} /> Skip
              </button>
            </Tip>
          </div>
        ) : (
          <Tip text="Run the engine again. It will re-check price, structure and option data before producing a call." side="top">
            <button className="btn w-full !text-[12px]" onClick={() => scan(true)} disabled={scanning}>
              <Clock3 size={12} /> {scanning ? "Reading market…" : "Check again"}
            </button>
          </Tip>
        )}
        <div className="grid grid-cols-4 gap-1 text-[10.5px] text-[var(--color-dim)]">
          <Tip text="This terminal is paper-only. No broker order endpoint exists."><span>Paper only</span></Tip>
          <Tip text="Realized and unrealized P&L for today."><span className="num text-center">Day {fmt.inr(daily?.pnl_today)}</span></Tip>
          <Tip text={`Open paper positions. Configured maximum: ${maxOpen}.`}><span className="num text-center">Open {paperAccount?.open_positions ?? 0}/{maxOpen}</span></Tip>
          <Tip text="Paper account equity including open mark-to-market."><span className="num text-right">Eq {fmt.inr(paperAccount?.equity)}</span></Tip>
        </div>
      </div>
    </aside>
  );
}
