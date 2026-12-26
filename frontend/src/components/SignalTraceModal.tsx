"use client";

import { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import clsx from "clsx";
import { api, fmt } from "@/lib/api";
import { Chip, SectionTitle, Spinner } from "./ui/Bits";
import HypothesisCard from "./HypothesisCard";

export type TraceExecution = {
  contract?: string;
  side?: string;
  entry?: number;
  stop?: number;
  target?: number;
  qty?: number;
  lots?: number;
  exit?: number;
  pnl?: number;
  reason?: string;
  opened_at?: string;
  closed_at?: string;
  position_id?: number;
};

type Props = {
  signalId: number | null;
  execution?: TraceExecution | null;
  onClose: () => void;
};

function actionLabel(action?: string) {
  if (action === "BUY_CE") return { text: "BUY CALL", tone: "up" as const };
  if (action === "BUY_PE") return { text: "BUY PUT", tone: "down" as const };
  return { text: "WAIT / NO TRADE", tone: "warn" as const };
}

function TraceRow({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-[var(--color-line)]/60 pb-0.5">
      <span className="text-[var(--color-dim)]">{k}</span>
      <span className="num text-right">{v}</span>
    </div>
  );
}

function ScoreParts({ parts }: { parts?: Record<string, any> }) {
  const rows = Object.entries(parts || {});
  if (!rows.length) {
    return <div className="text-[10.5px] text-[var(--color-dim)]">No score breakdown stored for this signal.</div>;
  }
  return (
    <div className="space-y-1.5">
      {rows.map(([name, p]: any) => {
        const pts = Number(p?.points ?? 0);
        const max = Math.max(Number(p?.max ?? 0), 1);
        const pct = Math.max(0, Math.min(100, (pts / max) * 100));
        return (
          <div key={name}>
            <div className="flex items-center justify-between text-[10.5px]">
              <span className="capitalize text-[var(--color-muted)]">{name.replaceAll("_", " ")}</span>
              <span className="num text-[var(--color-dim)]">{pts}/{max}</span>
            </div>
            <div className="mt-0.5 h-1.5 rounded-full bg-[#24242b] overflow-hidden">
              <div className="h-full rounded-full bg-[var(--color-orange)]" style={{ width: `${pct}%` }} />
            </div>
            {p?.note && <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5 leading-snug">{p.note}</div>}
          </div>
        );
      })}
    </div>
  );
}

export default function SignalTraceModal({ signalId, execution, onClose }: Props) {
  const [sig, setSig] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!signalId) return;
    let alive = true;
    setLoading(true);
    setError(null);
    setSig(null);
    api.signal(signalId)
      .then((data) => { if (alive) setSig(data); })
      .catch((e: any) => { if (alive) setError(String(e?.message || e)); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [signalId]);

  const setup = sig?.setup || {};
  const contract = sig?.contract || {};
  const conflu = sig?.confluence || setup?.confluence || {};
  const ctxChecks = sig?.context?.checks || setup?.context?.checks || [];
  const parts = useMemo(() => sig?.confidence_breakdown || setup?.parts || {}, [sig, setup]);
  const rationale: string[] = sig?.rationale || [];
  const market = sig?.market || {};
  const ai = sig?.ai || {};
  const label = actionLabel(sig?.action);
  const created = sig?.created_at || sig?.generated_at || "";

  if (!signalId) return null;

  return (
    <div
      className="fixed inset-0 z-[130] flex items-start justify-center bg-black/80 backdrop-blur-sm p-3 md:p-8 overflow-y-auto"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="w-full max-w-[1040px] rounded-xl border border-[var(--color-line2)] bg-[#111114] shadow-2xl">
        <div className="flex items-start justify-between gap-3 px-4 py-3 border-b border-[var(--color-line)]">
          <div>
            <div className="text-[10px] uppercase tracking-[0.18em] text-[var(--color-dim)]">Trade decision trace</div>
            <div className="flex items-center gap-2 mt-1 flex-wrap">
              <Chip tone={label.tone}>{label.text}</Chip>
              <span className="text-[17px] font-black">{setup.name || "No qualified setup"}</span>
              {sig?.confidence != null && <span className="num text-[13px] text-[var(--color-gold)]">{sig.confidence}/100</span>}
              {sig?.call_tier === "advisory" && <Chip tone="warn">{sig?.auto_eligible ? "AUTO-ADVISORY" : "ADVISORY"} · {sig?.confidence_level || "LOW"}</Chip>}
              {sig?.call_tier === "advisory" && sig?.auto_eligible && <Chip tone="warn">QUALITY AUTO-ELIGIBLE</Chip>}
              {sig?.call_tier === "confirmed" && <Chip tone="up">CONFIRMED</Chip>}
              {(sig as any)?.engine_mode === "luxalgo" && <Chip tone="warn">LUXALGO SMC</Chip>}
              {sig?.status && <Chip tone="muted">{sig.status}</Chip>}
            </div>
            <div className="text-[10.5px] text-[var(--color-dim)] mt-1">
              Signal #{signalId}{created ? ` · ${String(created).replace("T", " ").slice(0, 19)}` : ""}
              {setup.setup_id ? ` · ${setup.setup_id}` : ""}
              {sig?.origin ? ` · ${sig.origin}` : ""}
            </div>
          </div>
          <button className="btn btn-ghost !p-1.5" onClick={onClose} aria-label="Close trace"><X size={16} /></button>
        </div>

        {loading && (
          <div className="p-8 flex items-center justify-center gap-2 text-[12px] text-[var(--color-dim)]">
            <Spinner size={14} /> Loading the decision record…
          </div>
        )}
        {error && <div className="m-4 rounded-lg border border-[#5a2a2e] bg-[#2a1416] px-3 py-2 text-[11px] text-[var(--color-down)]">{error}</div>}

        {sig && !loading && (
          <div className="p-4 grid grid-cols-1 lg:grid-cols-2 gap-3 max-h-[calc(100vh-180px)] overflow-y-auto">
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle right={execution ? <Chip tone="up">FILLED PAPER TRADE</Chip> : <Chip tone="muted">PLANNED LEVELS</Chip>}>
                  Execution
                </SectionTitle>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <TraceRow k="Contract" v={execution?.contract || contract.contract_label || `${contract.strike || "—"} ${contract.option_type || ""}`} />
                  <TraceRow k="Side" v={execution?.side || contract.option_type || "—"} />
                  <TraceRow k="Qty / lots" v={execution ? `${execution.qty ?? "—"} / ${execution.lots ?? "—"}` : `${contract.quantity ?? "—"} / ${contract.lots ?? "—"}`} />
                  <TraceRow k="Entry" v={fmt.inr(execution?.entry ?? contract.premium, 2)} />
                  <TraceRow k="Stop" v={fmt.inr(execution?.stop ?? contract.stop_loss?.premium, 2)} />
                  <TraceRow k="Target" v={fmt.inr(execution?.target ?? contract.target?.premium, 2)} />
                  {execution?.exit != null && <TraceRow k="Exit" v={fmt.inr(execution.exit, 2)} />}
                  {execution?.pnl != null && <TraceRow k="Net P&L" v={fmt.inr(execution.pnl)} />}
                  {execution?.reason && <TraceRow k="Exit reason" v={execution.reason.replaceAll("_", " ")} />}
                  {execution?.opened_at && <TraceRow k="Opened" v={String(execution.opened_at).slice(11, 19)} />}
                  {execution?.closed_at && <TraceRow k="Closed" v={String(execution.closed_at).slice(11, 19)} />}
                  {execution?.position_id != null && <TraceRow k="Position" v={`#${execution.position_id}`} />}
                </div>
                {!execution && (
                  <div className="text-[9.5px] text-[var(--color-dim)] mt-2">
                    This is the signal plan. Open or closed paper trades carry the actual fill and exit.
                  </div>
                )}
              </div>

              <HypothesisCard h={(sig as any).hypothesis} />
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle>Why this call was taken</SectionTitle>
                {rationale.length ? rationale.map((x, i) => (
                  <div key={i} className="text-[10.5px] text-[var(--color-muted)] leading-snug mb-1.5">· {x}</div>
                )) : <div className="text-[10.5px] text-[var(--color-dim)]">No rationale stored for this signal.</div>}

                {sig.invalidation && (
                  <div className="mt-2 rounded-md border border-[#5a3a22] bg-[#1a1712] px-2 py-1.5 text-[10px] text-[var(--color-warn)]">
                    <b>Invalidation:</b> {sig.invalidation}
                  </div>
                )}
                {!!(sig.advisory_reasons || []).length && (
                  <div className="mt-2 rounded-md border border-[#5a3a22] bg-[#1a1712] px-2 py-1.5 text-[10px] text-[var(--color-warn)]">
                    <b>Advisory reasons:</b> {(sig.advisory_reasons || []).slice(0, 4).join(" · ")}
                  </div>
                )}
                {!!(sig.no_trade_reasons || []).length && (
                  <div className="mt-2 text-[10.5px] text-[var(--color-warn)]">
                    <b>No-trade reasons:</b> {sig.no_trade_reasons.join(" · ")}
                  </div>
                )}
                {!!(sig.warnings || []).length && (
                  <div className="mt-1 text-[10px] text-[var(--color-dim)]">
                    <b>Warnings:</b> {sig.warnings.join(" · ")}
                  </div>
                )}
                {(sig.entry_window || sig.entry_zone) && (
                  <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px]">
                    {sig.entry_window && <TraceRow k="Entry window" v={sig.entry_window.label || `${sig.entry_window.start}–${sig.entry_window.end}`} />}
                    {sig.entry_zone && <TraceRow k="Entry zone" v={`₹${fmt.num(sig.entry_zone.low, 2)} – ₹${fmt.num(sig.entry_zone.high, 2)}`} />}
                    {sig.entry_validity && <TraceRow k="Validity" v={sig.entry_validity} />}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle right={<Chip tone={conflu.tier === "A" ? "up" : conflu.tier === "B" ? "info" : conflu.tier === "C" ? "warn" : "muted"}>{conflu.tier || "—"} · {conflu.passed ?? "—"}/{conflu.total ?? "—"}</Chip>}>
                  {(sig as any)?.engine_mode === "luxalgo" ? "LuxAlgo SMC confluence" : "Scalp checklist"}
                </SectionTitle>
                {Array.isArray(sig.strategy_board) && !!sig.strategy_board.length && (
                  <div className="mb-2 space-y-1">
                    {sig.strategy_board.map((b: any) => (
                      <div key={b.strategy_id} className={clsx("flex items-center justify-between gap-2 rounded px-2 py-1 text-[10.5px]", b.chosen ? "border border-[#245233] bg-[#12251a]" : "bg-[#0e0e12]")} title={b.reason}>
                        <span className="truncate">{b.name}{b.side ? ` · ${b.side === "bullish" ? "CE" : "PE"}` : ""}</span>
                        <span className={clsx("text-[9.5px] font-semibold", b.state === "ACTIVE" ? "text-[var(--color-up)]" : b.state === "BLOCKED" ? "text-[var(--color-warn)]" : "text-[var(--color-dim)]")}>
                          {b.chosen ? "CALL · " : ""}{b.state}{b.score ? ` ${b.score}` : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {sig.strategy_switch_from && (
                  <div className="mb-2 text-[10.5px] text-[var(--color-warn)]">
                    Adaptive switch from <b>{sig.strategy_switch_from.name}</b> to <b>{sig.setup?.name || "current strategy"}</b>.
                  </div>
                )}
                {conflu.score != null && <div className="text-[10.5px] text-[var(--color-muted)] mb-1">Weighted score <b className="num">{conflu.score}</b></div>}
                {conflu.tier == null && conflu.passed == null ? (
                  <div className="text-[10.5px] text-[var(--color-dim)]">No confluence summary stored for this signal.</div>
                ) : !!(conflu.failed || []).length ? (
                  <div className="flex flex-wrap gap-1">
                    {conflu.failed.map((f: string) => (
                      <span key={f} className="rounded border border-[#5a2a2e] bg-[#2a1416] px-1.5 py-0.5 text-[9.5px] text-[var(--color-down)]">{f.replaceAll("_", " ")}</span>
                    ))}
                  </div>
                ) : (
                  <div className="text-[10.5px] text-[var(--color-up)]">All stored checks passed.</div>
                )}
                {Array.isArray(ctxChecks) && !!ctxChecks.length && (
                  <div className="mt-2 space-y-1">
                    {ctxChecks.map((c: any, i: number) => (
                      <div key={i} className={clsx("text-[10px]", c.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")}>
                        {c.ok ? "✓" : "✕"} <b className="capitalize">{String(c.name || "").replaceAll("_", " ")}</b> · {c.detail}
                      </div>
                    ))}
                  </div>
                )}
                <div className="text-[9.5px] text-[var(--color-dim)] mt-2">
                  {(sig as any)?.engine_mode === "luxalgo"
                    ? "LuxAlgo SMC mode is independent of Sanyam: structure, order blocks, FVG, equal highs/lows, MTF levels, premium/discount and R:R room drive this call."
                    : "The engine's score parts are below. The 8-filter scalping checklist is shown when the signal carries the full context snapshot."}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle>Confidence anatomy</SectionTitle>
                <ScoreParts parts={parts} />
              </div>
            </div>

            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle right={contract.moneyness ? <Chip tone="info">{contract.moneyness}</Chip> : undefined}>Contract and sizing</SectionTitle>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <TraceRow k="Premium" v={fmt.inr(contract.premium, 2)} />
                  <TraceRow k="Bid / ask" v={`₹${fmt.num(contract.bid, 2)} / ₹${fmt.num(contract.ask, 2)}`} />
                  <TraceRow k="Spread" v={contract.spread_pct != null ? `${fmt.num(contract.spread_pct, 3)}%` : "—"} />
                  <TraceRow k="IV / delta" v={`${fmt.num(contract.iv, 1)} / ${fmt.num(contract.delta, 3)}`} />
                  <TraceRow k="Deployed" v={fmt.inr(contract.deployed_capital)} />
                  <TraceRow k="Max loss" v={fmt.inr(contract.max_loss)} />
                  <TraceRow k="Fair R:R" v={contract.fair_rr != null ? `${contract.fair_rr}:1` : "—"} />
                  <TraceRow k="Target net" v={contract.target?.net_profit != null ? `${fmt.inr(contract.target.net_profit)} (${fmt.num(contract.target.net_pct, 2)}%)` : "—"} />
                  <TraceRow k="Expiry" v={contract.expiry || "—"} />
                  <TraceRow k="OI / chg OI" v={`${fmt.num(contract.oi, 0)} / ${fmt.num(contract.chg_oi, 0)}`} />
                </div>
                {contract.sizing?.binding_constraint && (
                  <div className="text-[9.5px] text-[var(--color-dim)] mt-2">
                    Size binding constraint: <b>{contract.sizing.binding_constraint}</b>. {contract.sizing.max_lots_by_risk} lot(s) by risk, {contract.sizing.max_lots_by_budget} by budget.
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle right={ai.enabled ? <Chip tone="violet">AI</Chip> : <Chip tone="muted">OFF</Chip>}>AI audit</SectionTitle>
                <div className="space-y-1 text-[11px] text-[var(--color-muted)]">
                  <TraceRow k="Verdict" v={ai.verdict || "—"} />
                  <TraceRow k="Adjustment" v={String(ai.confidence_adjustment ?? 0)} />
                  <TraceRow k="Grounded" v={ai.grounded ? "yes" : "no"} />
                  <TraceRow k="Model" v={ai.model_deep || ai.model_fast || "—"} />
                  {ai.key_risk && <div><b className="text-[var(--color-warn)]">Key risk:</b> {ai.key_risk}</div>}
                  {ai.note && <div className="text-[var(--color-dim)]">{ai.note}</div>}
                  {ai.error && <div className="text-[var(--color-warn)]">{ai.error}</div>}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle>Market context at decision</SectionTitle>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <TraceRow k="Spot" v={fmt.num(market.spot, 2)} />
                  <TraceRow k="VIX" v={fmt.num(market.vix, 2)} />
                  <TraceRow k="PCR" v={fmt.num(market.pcr, 3)} />
                  <TraceRow k="Max pain" v={fmt.num(market.max_pain, 0)} />
                  <TraceRow k="Session" v={market.session || "—"} />
                  <TraceRow k="Expiry" v={market.expiry || contract.expiry || "—"} />
                  <TraceRow k="Support wall" v={fmt.num(market.support_wall, 0)} />
                  <TraceRow k="Resistance wall" v={fmt.num(market.resistance_wall, 0)} />
                  <TraceRow k="RSI 5m / 15m" v={`${fmt.num(market.rsi_5m, 1)} / ${fmt.num(market.rsi_15m, 1)}`} />
                  <TraceRow k="ATR 5m" v={fmt.num(market.atr_5m, 2)} />
                  <TraceRow k="Feed" v={(sig.scan_meta?.feed_health?.feed_label) || (sig.scan_meta?.source) || "—"} />
                  <TraceRow k="Simulated" v={sig.scan_meta?.simulated ? "yes" : "no"} />
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle>Setup detail</SectionTitle>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <TraceRow k="Setup" v={setup.name || "—"} />
                  <TraceRow k="Timeframe" v={setup.timeframe || "—"} />
                  <TraceRow k="Trigger" v={setup.trigger_level ? `${setup.trigger_level.name} ${fmt.num(setup.trigger_level.price, 2)}` : "—"} />
                  <TraceRow k="Pattern" v={setup.pattern?.name || "—"} />
                  <TraceRow k="Pattern bias" v={setup.pattern?.bias || "—"} />
                  <TraceRow k="Bar time" v={setup.bar_time || "—"} />
                </div>
                {setup.logic && <div className="text-[10.5px] text-[var(--color-muted)] mt-2">{setup.logic}</div>}
              </div>

              <details className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <summary className="cursor-pointer text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">Raw signal payload</summary>
                <pre className="mt-2 max-h-[320px] overflow-auto text-[9.5px] leading-relaxed text-[var(--color-muted)] whitespace-pre-wrap">
                  {JSON.stringify(sig, null, 2)}
                </pre>
              </details>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
