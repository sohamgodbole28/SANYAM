"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle, ArrowDownRight, ArrowUpRight, Ban, Check, ChevronDown, CircleDollarSign, FlaskConical,
  ClipboardCopy, Clock3, Crosshair, Gauge, ScrollText, ShieldAlert, SkipForward, Sparkles,
  Target, TrendingDown, TrendingUp, Wallet, XCircle,
} from "lucide-react";
import clsx from "clsx";
import { toast } from "sonner";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import type { Signal } from "@/lib/types";
import { Chip, KV, Progress, SectionTitle, Spinner } from "./ui/Bits";

function contractName(sig: Signal | null) {
  return sig?.contract?.contract_label || "—";
}

function copyText(text: string, label: string) {
  const fallback = () => {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.focus();
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      if (ok) toast.success(`${label} copied`, { description: "Paste into your broker order window." });
      else toast.error("Clipboard unavailable", { description: "Select the order text and copy manually." });
    } catch {
      toast.error("Clipboard unavailable");
    }
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(
      () => toast.success(`${label} copied`, { description: "Paste into your broker order window." }),
      fallback,
    );
  } else {
    fallback();
  }
}

function orderText(sig: Signal) {
  const c = sig.contract!;
  return [
    `NIFTY OPTIONS — MANUAL ORDER`,
    `Contract: ${c.contract_label}`,
    `Action: BUY ${c.option_type} (${c.lots} lot${c.lots > 1 ? "s" : ""} = ${c.quantity} qty)`,
    `Order type: LIMIT near ₹${c.premium} (zone ₹${sig.entry_zone?.low}–₹${sig.entry_zone?.high})`,
    `Stop loss: ₹${c.stop_loss.premium} (${c.stop_loss.pct}% / max loss ₹${c.max_loss})`,
    `Target: ₹${c.target.premium} (net ${c.target.net_pct}%, ₹${c.target.net_profit} after charges)`,
    `Validity: ${sig.entry_validity || "—"}`,
    `Signal: ${sig.setup?.name} · confidence ${sig.confidence}/100`,
    `Generated: ${new Date().toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} IST`,
    `Sanyam is decision support only. Verify in your broker terminal.`,
  ].join("\n");
}

export default function SignalFeed({ mobile = false }: { mobile?: boolean }) {
  const { latestSignal, signals, paperTrades, paperAccount, paperPositions, paperOrders, paperHistory,
    closeTrade, resetPaper, takePaper, dismiss, scan, scanning, snapshot, setDrawer, daily, runPractice } = useStore();
  const [tab, setTab] = useState<"signal" | "paper">("signal");
  const [showAi, setShowAi] = useState(false);
  const [showCandidates, setShowCandidates] = useState(false);

  const sig: Signal | null = latestSignal || signals[0] || null;
  const isBuy = !!sig?.action?.startsWith("BUY") && !!sig.contract;
  const contract = sig?.contract;
  const openPaper = paperTrades.filter((t) => t.status === "OPEN");
  const ageMin = sig?.created_at ? (Date.now() - new Date(sig.created_at).getTime()) / 60000 : null;
  const stale = ageMin != null && ageMin > 6;

  const actionTone = sig?.action === "BUY_CE" ? "up" : sig?.action === "BUY_PE" ? "down" : "muted";
  const dirIcon = sig?.action === "BUY_CE" ? <TrendingUp size={17} /> : sig?.action === "BUY_PE" ? <TrendingDown size={17} /> : <Ban size={17} />;

  const confidenceParts = sig?.confidence_breakdown || sig?.setup?.parts || {};
  const partEntries = Object.entries(confidenceParts);

  return (
    <aside className={clsx("panel shrink-0 flex flex-col overflow-hidden", mobile ? "w-full max-h-none" : "w-[390px] max-[1150px]:w-[350px] max-h-full h-full min-h-0")}>
      <div className="flex items-center border-b border-[var(--color-line)]">
        <button onClick={() => setTab("signal")} className={clsx("flex-1 px-3 py-2 text-[11.5px] font-bold tracking-wide flex items-center justify-center gap-1.5", tab === "signal" ? "text-white border-b-2 border-[var(--color-up)]" : "text-[var(--color-dim)]")}>
          <Sparkles size={12} /> SIGNAL
        </button>
        <button onClick={() => setTab("paper")} className={clsx("flex-1 px-3 py-2 text-[11.5px] font-bold tracking-wide flex items-center justify-center gap-1.5", tab === "paper" ? "text-white border-b-2 border-[var(--color-up)]" : "text-[var(--color-dim)]")}>
          <ScrollText size={12} /> PAPER BOOK {openPaper.length > 0 && <span className="chip bg-[#12251a] text-[var(--color-up)] border-[#245233]">{openPaper.length}</span>}
        </button>
      </div>

      <div className={clsx("overflow-y-auto flex-1", mobile && "max-h-[720px]")}>
        {tab === "signal" && (
          <div className="p-3">
            {!sig && <EmptyState onScan={() => scan(true)} scanning={scanning} />}
            {sig && (
              <>
                <div className={clsx("rounded-lg border p-3 relative overflow-hidden", isBuy ? (sig.action === "BUY_CE" ? "border-[#245233] bg-gradient-to-br from-[#12251a] to-[#0b0b0e]" : "border-[#5a2a2e] bg-gradient-to-br from-[#2a1416] to-[#0b0b0e]") : "border-[var(--color-line2)] bg-[#0b0b0e]")}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className={clsx("w-8 h-8 rounded-md flex items-center justify-center", sig.action === "BUY_CE" ? "bg-[#14331f] text-[var(--color-up)]" : sig.action === "BUY_PE" ? "bg-[#2a1518] text-[var(--color-down)]" : "bg-[#1e1e24] text-[var(--color-muted)]")}>
                        {dirIcon}
                      </div>
                      <div>
                        <div className="flex items-center gap-1.5">
                          <span className={clsx("text-[16px] font-bold tracking-wide", sig.action === "BUY_CE" ? "text-[var(--color-up)]" : sig.action === "BUY_PE" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                            {sig.action === "BUY_CE" ? "BUY CALL (CE)" : sig.action === "BUY_PE" ? "BUY PUT (PE)" : "NO TRADE · WAIT"}
                          </span>
                          {sig.ai_veto && <Chip tone="down"><ShieldAlert size={8} /> AI VETO</Chip>}
                        </div>
                        <div className="text-[12px] text-[var(--color-muted)] mt-0.5">
                          {sig.setup?.name || "No qualified setup"} {sig.setup?.timeframe && <span className="text-[var(--color-dim)]">· {sig.setup.timeframe}</span>}
                        </div>
                      </div>
                    </div>
                    <Confidence value={sig.confidence} label={isBuy ? "CONF" : "SCORE"} />
                  </div>

                  {isBuy && contract && (
                    <>
                      <div className="mt-3 rounded-md border border-[var(--color-line)] bg-[#0b0b0e]/80 p-2.5">
                        <div className="flex items-center justify-between">
                          <div>
                            <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-wider">CONTRACT</div>
                            <div className="text-[15px] font-bold num mt-0.5">{contractName(sig)}</div>
                          </div>
                          <div className="text-right">
                            <div className="text-[10.5px] text-[var(--color-dim)] uppercase tracking-wider">PREMIUM</div>
                            <div className="text-[16px] font-bold num mt-0.5">₹{fmt.num(contract.premium, 2)}</div>
                            <div className="text-[10.5px] text-[var(--color-dim)]">Δ {contract.delta} · IV {contract.iv}%</div>
                          </div>
                        </div>
                        <div className="grid grid-cols-3 gap-2 mt-2 pt-2 border-t border-[var(--color-line)]">
                          <div>
                            <div className="text-[10.5px] text-[var(--color-dim)] uppercase">ENTRY ZONE</div>
                            <div className="text-[11px] num font-semibold text-[var(--color-info)] whitespace-nowrap">₹{fmt.num(sig.entry_zone?.low, 1)}–{fmt.num(sig.entry_zone?.high, 1)}</div>
                          </div>
                          <div>
                            <div className="text-[10.5px] text-[var(--color-dim)] uppercase">STOP LOSS</div>
                            <div className="text-[12px] num font-semibold text-[var(--color-down)]">₹{fmt.num(contract.stop_loss.premium, 2)} <span className="text-[10.5px]">-{contract.stop_loss.pct}%</span></div>
                          </div>
                          <div>
                            <div className="text-[10.5px] text-[var(--color-dim)] uppercase">NET TARGET</div>
                            <div className="text-[12px] num font-semibold text-[var(--color-up)]">₹{fmt.num(contract.target.premium, 2)} <span className="text-[10.5px]">+{contract.target.net_pct}%</span></div>
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2 mt-2">
                        <div className="rounded-md border border-[var(--color-line)] bg-[#111114] p-2">
                          <div className="text-[10.5px] text-[var(--color-dim)] uppercase">SIZE</div>
                          <div className="text-[13px] font-bold num">{contract.lots} lot{contract.lots > 1 ? "s" : ""} · {contract.quantity} qty</div>
                          <div className="text-[10.5px] text-[var(--color-dim)] num">Capital {fmt.inr(contract.deployed_capital)}</div>
                        </div>
                        <div className="rounded-md border border-[var(--color-line)] bg-[#111114] p-2">
                          <div className="text-[10.5px] text-[var(--color-dim)] uppercase">RISK / REWARD</div>
                          <div className="text-[13px] font-bold num text-[var(--color-down)]">-{fmt.inr(contract.max_loss)}</div>
                          <div className="text-[10.5px] text-[var(--color-dim)] num">Reward {fmt.inr(contract.target.net_profit)} · {fmt.inr(contract.target.charges.total)} fees</div>
                        </div>
                      </div>

                      <div className={clsx("mt-2 flex items-start gap-1.5 rounded-md border px-2 py-1.5 text-[11px]", stale ? "border-[#4a3418] bg-[#2a1a10] text-[var(--color-warn)]" : "border-[var(--color-line)] bg-[#111114] text-[var(--color-muted)]")}>
                        <Clock3 size={11} className="mt-0.5 shrink-0" />
                        <div>
                          <div><b>{sig.entry_window?.label}</b> · {sig.entry_validity}</div>
                          <div className="text-[var(--color-dim)]">{stale ? `Signal is ${Math.round(ageMin || 0)} min old — re-scan before acting.` : "Entry window is a guide; re-scan if price has moved > 0.3×ATR."}</div>
                        </div>
                      </div>

                    </>
                  )}

                  {!isBuy && (
                    <>
                      <div className="mt-3 space-y-1.5">
                        {(sig.no_trade_reasons || []).slice(0, 5).map((r, i) => (
                          <div key={i} className="flex items-start gap-1.5 text-[11.5px] leading-snug text-[var(--color-muted)]">
                            <XCircle size={11} className="mt-0.5 text-[var(--color-dim)] shrink-0" /><span>{r}</span>
                          </div>
                        ))}
                      </div>
                      <div className="grid grid-cols-2 gap-1.5 mt-3">
                        <button className="btn !text-[11px]" onClick={() => scan(true)} disabled={scanning}>
                          {scanning ? <Spinner size={11} /> : <Crosshair size={11} />} Scan Again
                        </button>
                        <button className="btn !text-[11px]" onClick={() => setDrawer(true, "news")}>
                          <ScrollText size={11} /> News & Risk
                        </button>
                      </div>
                    </>
                  )}
                </div>

                <div className="flex items-center gap-1.5 mt-2 flex-wrap">
                  {sig.event_risk && <Chip tone={sig.event_risk.level === "RED" ? "down" : sig.event_risk.level === "AMBER" ? "warn" : "up"}>EVENT {sig.event_risk.level}</Chip>}
                  {sig.confluence && <Chip tone={sig.confluence.tier === "A" ? "up" : sig.confluence.tier === "B" ? "info" : sig.confluence.tier === "C" ? "warn" : "down"}>CONFL {sig.confluence.tier} {Math.round(sig.confluence.score)}</Chip>}
                  {sig.context?.sentiment && <Chip tone={(sig.context.sentiment.score || 0) > 0.12 ? "up" : (sig.context.sentiment.score || 0) < -0.12 ? "down" : "muted"}>SENT {(sig.context.sentiment.score || 0) >= 0 ? "+" : ""}{Number(sig.context.sentiment.score || 0).toFixed(2)}</Chip>}
                  <Chip tone="muted">SL {contract?.stop_loss.source === "atr_wider" ? "ATR-BLENDED" : "PERCENT"}</Chip>
                  {contract && <Chip tone={contract.friction.ok ? "up" : "warn"}>FEES {fmt.num(contract.friction.pct, 2)}%</Chip>}
                  {sig.ai?.enabled && <Chip tone={sig.ai.grounded === false ? "warn" : "info"}><Sparkles size={8} /> AI {sig.ai.verdict}</Chip>}
                  {snapshot?.meta.simulated && <Chip tone="warn">SIMULATED</Chip>}
                  {sig.duplicate_of && <Chip tone="info">REUSED #{sig.duplicate_of}</Chip>}
                </div>

                {isBuy && (
                  <div className="mt-3">
                    <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">quant + OI + news</span>}>Why this trade</SectionTitle>
                    <div className="space-y-1.5">
                      {(sig.rationale || []).slice(0, 3).map((r, i) => (
                        <div key={i} className="flex gap-1.5 text-[11px] leading-snug">
                          <span className={clsx("mt-[3px] w-1 h-1 rounded-full shrink-0", i === 0 ? "bg-[var(--color-up)]" : i === 1 ? "bg-[var(--color-warn)]" : "bg-[var(--color-info)]")} />
                          <span className="text-[var(--color-muted)]">{r}</span>
                        </div>
                      ))}
                    </div>
                    {sig.invalidation && (
                      <div className="mt-2 rounded-md border border-[#5a2a2e]/60 bg-[#2a1416] px-2 py-1.5 text-[11px] text-[#f87171]">
                        <b>Invalidation:</b> {sig.invalidation}
                      </div>
                    )}
                  </div>
                )}

                {partEntries.length > 0 && (
                  <div className="mt-3">
                    <SectionTitle>Confidence anatomy</SectionTitle>
                    <div className="space-y-1">
                      {partEntries.map(([k, v]: any) => (
                        <div key={k} className="grid grid-cols-[58px_1fr_34px] items-center gap-1.5">
                          <span className="text-[10.5px] uppercase text-[var(--color-dim)]">{k}</span>
                          <Progress value={v.points} max={v.max} tone={v.points / v.max > 0.7 ? "up" : v.points / v.max > 0.4 ? "warn" : "down"} height={4} />
                          <span className="text-[10.5px] num text-right text-[var(--color-muted)]">{v.points}/{v.max}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {(sig.warnings?.length || sig.ai?.warnings?.length) ? (
                  <div className="mt-3 rounded-md border border-[#4a3418]/70 bg-[#1a1712] p-2">
                    <div className="flex items-center gap-1 text-[11px] font-semibold text-[var(--color-warn)] mb-1"><AlertTriangle size={10} /> Advisory notes</div>
                    {Array.from(new Set([...(sig.warnings || []), ...(sig.ai?.warnings || [])])).slice(0, 6).map((w, i) => (
                      <div key={i} className="text-[11px] text-[#ffb27a] leading-snug mb-0.5">· {w}</div>
                    ))}
                  </div>
                ) : null}

                <button className="w-full flex items-center justify-between mt-3 border-t border-[var(--color-line)] pt-2 text-[11px] text-[var(--color-muted)]" onClick={() => setShowAi((v) => !v)}>
                  <span className="flex items-center gap-1"><Gauge size={11} /> AI audit trail</span>
                  <ChevronDown size={12} className={clsx("transition-transform", showAi && "rotate-180")} />
                </button>
                {showAi && (
                  <div className="mt-1 space-y-1.5 text-[11px]">
                    {sig.ai?.error && <div className="text-[var(--color-warn)]">AI idle: {sig.ai.error}</div>}
                    {(sig.ai?.nodes || []).map((n: any, i: number) => (
                      <div key={i} className="flex items-center justify-between rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1">
                        <span className="flex items-center gap-1">{n.ok ? <Check size={9} className="text-[var(--color-up)]" /> : <XCircle size={9} className="text-[var(--color-down)]" />} {n.node}</span>
                        <span className="text-[var(--color-dim)] num">{n.meta?.latency_ms ? `${n.meta.latency_ms}ms` : n.error ? "failed" : "—"}</span>
                      </div>
                    ))}
                    {sig.ai?.key_risk && <div className="text-[var(--color-muted)]"><b>Key risk:</b> {sig.ai.key_risk}</div>}
                    {sig.context?.checks && (
                      <div className="rounded border border-[var(--color-line)] bg-[#111114] p-1.5">
                        <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)] mb-1">
                          Confluence {sig.context.tier} · {sig.context.passed}/{sig.context.total}
                        </div>
                        <div className="grid grid-cols-2 gap-x-2 gap-y-0.5">
                          {sig.context.checks.map((c, i) => (
                            <div key={i} className={clsx("flex items-center gap-1", c.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")} title={c.detail}>
                              {c.ok ? <Check size={8} /> : <XCircle size={8} />}
                              <span className="text-[10.5px]">{c.name.replaceAll("_", " ")}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {sig.risk_gate?.checks && (
                      <div className="grid grid-cols-2 gap-1 mt-1">
                        {sig.risk_gate.checks.map((c: any, i: number) => (
                          <div key={i} className={clsx("flex items-center gap-1", c.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")}>
                            {c.ok ? <Check size={8} /> : <XCircle size={8} />}<span className="text-[10.5px]">{c.name.replaceAll("_", " ")}</span>
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="text-[var(--color-dim)] pt-1">{sig.ai?.note || "AI can confirm, downgrade or veto; it cannot alter prices or size."}</div>
                  </div>
                )}

                {sig.candidates && sig.candidates.length > 0 && (
                  <div className="mt-2">
                    <button className="w-full flex items-center justify-between text-[11px] text-[var(--color-muted)]" onClick={() => setShowCandidates((v) => !v)}>
                      <span>Engine candidates ({sig.candidates.length})</span><ChevronDown size={12} className={clsx("transition-transform", showCandidates && "rotate-180")} />
                    </button>
                    {showCandidates && (
                      <div className="mt-1 space-y-1">
                        {sig.candidates.slice(0, 6).map((c: any, i: number) => (
                          <div key={i} className="rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1">
                            <div className="flex justify-between text-[11px]"><span>{c.name} <span className="text-[var(--color-dim)]">· {c.timeframe}</span></span><span className="num">{c.score}/100</span></div>
                            <div className="text-[10.5px] text-[var(--color-dim)] truncate">{c.blocked_reasons?.[0] || `${c.trigger_level?.name} → ${c.targets?.[0]?.name || "—"}`}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </>
            )}

            {signals.length > 1 && (
              <div className="mt-4">
                <SectionTitle>Recent signals</SectionTitle>
                <div className="space-y-1">
                  {signals.slice(0, 5).map((s) => (
                    <div key={s.id} className="flex items-center justify-between rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1 text-[11px]">
                      <div className="flex items-center gap-1.5">
                        <span className={clsx("font-bold", s.action === "BUY_CE" ? "text-[var(--color-up)]" : s.action === "BUY_PE" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>{s.action}</span>
                        <span className="text-[var(--color-muted)] num">{s.contract?.strike || "—"} {s.contract?.option_type || ""}</span>
                      </div>
                      <div className="flex items-center gap-2 text-[var(--color-dim)] num">
                        <span>{s.confidence}/100</span><span>{s.created_at ? fmt.time(s.created_at) : "—"}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "paper" && (
          <div className="p-3">
            <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-[11px] font-bold tracking-wide">
                  <Wallet size={12} className="text-[var(--color-up)]" /> PAPER BROKER ACCOUNT
                </div>
                <Chip tone="info">SIMULATED FILLS</Chip>
              </div>
              <div className="grid grid-cols-3 gap-2 mt-2">
                <MiniStat label="Cash" value={fmt.inr(paperAccount?.cash)} />
                <MiniStat label="Equity" value={fmt.inr(paperAccount?.equity)} tone="up" />
                <MiniStat label="Realized" value={fmt.inr(paperAccount?.realized_pnl)} tone={(paperAccount?.realized_pnl || 0) >= 0 ? "up" : "down"} />
                <MiniStat label="Unrealized" value={fmt.inr(paperAccount?.unrealized_pnl)} tone={(paperAccount?.unrealized_pnl || 0) >= 0 ? "up" : "down"} />
                <MiniStat label="Deployed" value={fmt.inr(paperAccount?.deployed_premium)} />
                <MiniStat label="Open" value={String(paperAccount?.open_positions ?? 0)} />
              </div>
              <div className="flex items-center justify-between mt-2 text-[10.5px] text-[var(--color-dim)]">
                <span>Entry at ask + 1 tick · exit at bid · full F&amp;O charges · configurable max open positions</span>
                <button className="text-[var(--color-info)] hover:underline" onClick={() => resetPaper(paperAccount?.starting_cash || 100000)}>reset</button>
              </div>
            </div>

            <div className="mt-2 flex items-center justify-between">
              <SectionTitle>Open positions</SectionTitle>
              <span className="text-[10.5px] text-[var(--color-dim)]">{paperPositions.length} / 1</span>
            </div>

            {paperPositions.length === 0 && (
              <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-4 text-center">
                <Wallet size={20} className="mx-auto text-[var(--color-dim)]" />
                <div className="text-[12px] font-semibold mt-2">No open paper position</div>
                <p className="text-[11px] text-[var(--color-dim)] mt-1 leading-relaxed">
                  Take an actionable signal to send a simulated market order to this broker. Fills use the live chain's bid/ask and are charged in full.
                </p>
              </div>
            )}

            <div className="space-y-1.5">
              {paperPositions.map((t) => {
                const pl = Number(t.mtm || 0);
                return (
                  <div key={t.id} className="rounded-md border border-[var(--color-line2)] bg-[#17171b] p-2">
                    <div className="flex items-center justify-between">
                      <div className="text-[11px] font-semibold">{t.contract || `Position #${t.id}`}</div>
                      <Chip tone="info">OPEN</Chip>
                    </div>
                    <div className="grid grid-cols-4 gap-1 mt-1 text-[10.5px] num text-[var(--color-muted)]">
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">ENTRY</div>₹{fmt.num(t.avg_price, 2)}</div>
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">LTP</div>{t.ltp ? `₹${fmt.num(t.ltp, 2)}` : "—"}</div>
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">SL</div>₹{fmt.num(t.sl, 2)}</div>
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">TGT</div>₹{fmt.num(t.tp, 2)}</div>
                    </div>
                    <div className="flex items-center justify-between mt-1.5">
                      <div className={clsx("text-[12px] font-bold num", pl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                        {pl >= 0 ? "+" : ""}{fmt.inr(pl)} {t.mtm_pct != null && <span className="text-[10.5px]">({fmt.pct(t.mtm_pct)})</span>}
                        {t.r_multiple != null && <span className="text-[10.5px] text-[var(--color-dim)]"> · {t.r_multiple}R</span>}
                      </div>
                      <button className="btn btn-danger !py-0.5 !px-2 !text-[10.5px]" onClick={() => closeTrade(t.id, "MANUAL")}>Close at bid</button>
                    </div>
                  </div>
                );
              })}
            </div>

            {paperOrders.length > 0 && (
              <div className="mt-3">
                <SectionTitle>Broker orders</SectionTitle>
                <div className="space-y-0.5">
                  {paperOrders.slice(0, 5).map((o) => (
                    <div key={o.id} className="flex items-center justify-between rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1 text-[10.5px]">
                      <div className="flex items-center gap-1.5">
                        <Chip tone={o.side === "BUY" ? "up" : "down"}>{o.side}</Chip>
                        <span className="num text-[var(--color-muted)]">{o.qty} @ ₹{fmt.num(o.fill_price, 2)}</span>
                        <span className="text-[var(--color-dim)]">{o.order_type} · {o.status}</span>
                      </div>
                      <span className="num text-[var(--color-dim)]">₹{fmt.num(o.charges, 2)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {paperHistory.length > 0 && (
              <div className="mt-3">
                <SectionTitle>Closed paper trades</SectionTitle>
                <div className="space-y-1">
                  {paperHistory.slice(0, 5).map((t: any) => (
                    <div key={t.id} className="rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1">
                      <div className="flex items-center justify-between text-[10.5px]">
                        <span>{t.meta?.contract ? `${t.meta.contract.strike} ${t.meta.contract.option_type}` : `#${t.id}`} <span className="text-[var(--color-dim)]">{t.meta?.setup || ""}</span></span>
                        <span className={clsx("num font-bold", Number(t.realized_pnl || 0) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                          {Number(t.realized_pnl || 0) >= 0 ? "+" : ""}{fmt.inr(t.realized_pnl)}
                        </span>
                      </div>
                      <div className="text-[10.5px] text-[var(--color-dim)] num">{t.entry_ts?.slice(11, 16)} → {t.exit_ts?.slice(11, 16)} · {t.exit_reason || "CLOSE"} · entry ₹{fmt.num(t.avg_price, 2)} → exit ₹{fmt.num(t.exit_price, 2)}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <button className="btn w-full mt-3 !text-[11px]" onClick={() => runPractice("simulator", 10, paperAccount?.starting_cash || 100000)}>
              <FlaskConical size={11} /> Run paper practice
            </button>
            <button className="btn w-full mt-1 !text-[11px]" onClick={() => setDrawer(true, "practice")}>Open practice lab →</button>
          </div>
        )}
      </div>

      {tab === "signal" && isBuy && contract && (
        <div className="border-t border-[var(--color-line)] bg-[#111114] p-2 grid grid-cols-3 gap-1.5 shrink-0">
          <button className="btn btn-primary !text-[11px] !px-1" onClick={() => takePaper(sig!.id!)} disabled={!sig?.id || !!(daily?.locked)}>
            <Wallet size={11} /> Paper Trade
          </button>
          <button className="btn !text-[11px] !px-1" onClick={() => copyText(orderText(sig!), "Order details")}>
            <ClipboardCopy size={11} /> Copy
          </button>
          <button className="btn btn-danger !text-[11px] !px-1" onClick={() => dismiss(sig!.id!)} disabled={!sig?.id}>
            <SkipForward size={11} /> Skip
          </button>
        </div>
      )}
    </aside>
  );
}

function Confidence({ value, label = "CONF" }: { value: number; label?: string }) {
  const tone = value >= 80 ? "#22c55e" : value >= 65 ? "#ff8a3d" : "#ef4444";
  return (
    <div className="relative w-[52px] h-[52px] shrink-0">
      <svg viewBox="0 0 44 44" className="w-full h-full -rotate-90">
        <circle cx="22" cy="22" r="18" fill="none" stroke="#2a2a32" strokeWidth="4" />
        <circle cx="22" cy="22" r="18" fill="none" stroke={tone} strokeWidth="4" strokeLinecap="round"
          strokeDasharray={`${(value / 100) * 113} 113`} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-[14px] font-bold num">{value}</span>
        <span className="text-[10.5px] text-[var(--color-dim)] tracking-wider">{label}</span>
      </div>
    </div>
  );
}

function MiniStat({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-md border border-[var(--color-line)] bg-[#111114] p-1.5">
      <div className="text-[10.5px] text-[var(--color-dim)] uppercase">{label}</div>
      <div className={clsx("text-[12px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]", tone === "info" && "text-[var(--color-info)]")}>{value}</div>
    </div>
  );
}

function EmptyState({ onScan, scanning }: { onScan: () => void; scanning: boolean }) {
  return (
    <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-5 text-center">
      <Sparkles size={22} className="mx-auto text-[var(--color-dim)]" />
      <div className="text-[13px] font-semibold mt-2">No scan yet</div>
      <p className="text-[11.5px] text-[var(--color-dim)] mt-1 leading-relaxed">
        Run the quant engine to read the Fibonacci pivot state, candlestick confluence, VWAP/EMA, ATR and OI walls. No signal appears until all gates pass.
      </p>
      <button className="btn btn-primary mt-3 !text-[12px]" onClick={onScan} disabled={scanning}>
        {scanning ? <Spinner size={12} /> : <Crosshair size={12} />} Run first scan
      </button>
    </div>
  );
}
