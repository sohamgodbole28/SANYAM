"use client";

import { useEffect, useState } from "react";
import {
  Database, FlaskConical, Info, RefreshCw, RotateCcw, ScrollText, ShieldCheck, Wallet,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import DataWorkspace from "./DataWorkspace";
import PaperSessionCard from "./PaperSessionCard";
import PaperModeToggle from "./PaperModeToggle";
import PaperSessionLogs from "./PaperSessionLogs";
import SignalTraceModal, { TraceExecution } from "./SignalTraceModal";
import ManualPaperTicket from "./ManualPaperTicket";
import { Chip, SectionTitle, Spinner, Tip } from "./ui/Bits";
import { PRESETS } from "@/lib/presets";

export default function PaperWorkspace() {
  const {
    paperAccount, paperPositions, paperOrders, paperHistory, closeTrade, resetPaper,
    practice, loadingPractice, datasets, fetchDatasets, runDatasetPractice, runPractice,
    fetchPractice, daily, settings,
  } = useStore();
  const maxOpen = Math.max(1, Number((settings?.risk as any)?.max_open_positions || 1));
  const [tab, setTab] = useState<"account" | "logs" | "practice" | "data">("account");
  const [presetId, setPresetId] = useState(PRESETS[0].id);
  const selectedPreset = PRESETS.find((p) => p.id === presetId) || PRESETS[0];
  const [trace, setTrace] = useState<{ id: number; execution?: TraceExecution } | null>(null);

  const openTrace = (signalId: any, execution?: TraceExecution) => {
    if (signalId == null) return;
    setTrace({ id: Number(signalId), execution });
  };

  useEffect(() => {
    if (!datasets.length) fetchDatasets();
    if (!practice) fetchPractice();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run() {
    if (!datasets.length) return;
    await runDatasetPractice(datasets.map((d) => d.id), selectedPreset.patch);
  }

  const m = practice?.metrics;
  const equity = paperAccount?.equity || 0;
  const ret = paperAccount?.return_pct || 0;

  return (
    <div className="h-full w-full min-h-0 flex-1 overflow-y-auto overscroll-contain p-3">
      <div className="flex items-center gap-2 flex-wrap mb-3">
        <div>
          <h2 className="display text-[26px] leading-none flex items-center gap-2"><Wallet size={17} className="text-[var(--color-gold)]" /> Paper</h2>
          <p className="text-[10.5px] text-[var(--color-dim)] mt-1">Simulated fills, day-wise logs and backtests.</p>
        </div>
        <Tip text="Every fill is simulated against the live option bid/ask. No real broker order is ever sent.">
          <Chip tone="info">SIMULATED FILLS</Chip>
        </Tip>
        <Tip text={daily?.locked ? daily.reason_label || "New entries are locked for today." : "Risk guards are active: daily loss cap, trade cap and loss-streak pause."}>
          <Chip tone={daily?.locked ? "down" : "up"}>{daily?.locked ? "DAILY LOCK" : "RISK ARMED"}</Chip>
        </Tip>
        <div className="flex-1" />
        <nav className="flex items-center gap-0.5">
          {[
            { id: "account", label: "Account", icon: <Wallet size={11} />, tip: "Open positions, orders and closed trades." },
            { id: "logs", label: "Sessions", icon: <ScrollText size={11} />, tip: "Every decision, feed snapshot, order and event is kept day-wise." },
            { id: "practice", label: "Backtest", icon: <FlaskConical size={11} />, tip: "Replay the production engine over imported sessions with full charges." },
            { id: "data", label: "Data", icon: <Database size={11} />, tip: "Upstox imports, datasets, chain archive and data quality." },
          ].map((t) => (
            <Tip key={t.id} text={t.tip} side="bottom">
              <button onClick={() => setTab(t.id as any)} className={clsx("rounded-md px-3 py-2 text-[11.5px] font-medium flex items-center gap-1.5 border-b-2 transition-colors", tab === t.id ? "text-[var(--color-fg)] border-[var(--color-gold)]" : "text-[var(--color-muted)] border-transparent hover:text-[var(--color-fg)]")}>
                {t.icon}{t.label}
              </button>
            </Tip>
          ))}
        </nav>
        <PaperModeToggle compact />
        <Tip text="Reset the paper account to its starting cash. This clears paper positions, orders and closed paper history." side="bottom">
          <button className="btn btn-ghost !px-2 !py-1.5" onClick={() => resetPaper(paperAccount?.starting_cash || 100000)} aria-label="Reset paper account">
            <RotateCcw size={12} />
          </button>
        </Tip>
      </div>

      {tab === "account" && (
        <div className="space-y-3">
          <PaperSessionCard />
          <ManualPaperTicket />
          <div className="grid grid-cols-1 xl:grid-cols-[1.1fr_1fr] gap-3">
            <div className="space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <Stat label="Equity" value={fmt.inr(equity)} tone="up" />
                <Stat label="Cash" value={fmt.inr(paperAccount?.cash)} />
                <Stat label="Realized" value={fmt.inr(paperAccount?.realized_pnl)} tone={(paperAccount?.realized_pnl || 0) >= 0 ? "up" : "down"} />
                <Stat label="Open" value={String(paperAccount?.open_positions ?? 0)} />
              </div>

            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <div className="flex items-center justify-between">
                <SectionTitle hint={`The paper positions currently open. Maximum configured: ${maxOpen}. Each position is monitored independently.`}>Open positions</SectionTitle>
                <span className="text-[10.5px] text-[var(--color-dim)]">{paperPositions.length} / {maxOpen}</span>
              </div>
              {paperPositions.length === 0 && (
                <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-5 text-center">
                  <Wallet size={20} className="mx-auto text-[var(--color-dim)]" />
                  <div className="text-[12px] font-semibold mt-2">No open paper position</div>
                  <p className="text-[11px] text-[var(--color-dim)] mt-1">Use the Manual paper order ticket above, or take a call from the Signals view.</p>
                </div>
              )}
              <div className="space-y-2">
                {paperPositions.map((p) => {
                  const pl = Number(p.mtm || 0);
                  const isManual = !!(p as any).meta?.manual || (p as any).meta?.origin === "manual" || (p as any).tag === "MANUAL";
                  const cur = Number(p.ltp ?? p.avg_price ?? 0);
                  return (
                    <div key={p.id} className="rounded-lg border border-[var(--color-line2)] bg-[#17171b] p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <div className="text-[12px] font-semibold">{p.contract || `Position #${p.id}`}</div>
                            <Chip tone={isManual ? "warn" : "info"}>{isManual ? "MANUAL" : "AUTO"}</Chip>
                            <Chip tone="info">OPEN</Chip>
                          </div>
                          <div className="text-[9.5px] text-[var(--color-dim)] mt-1">
                            Auto-monitor active: stop loss / target / {settings?.risk?.momentum_exit ? "reversal exit" : "time exit"} · checks every {Number((settings?.risk as any)?.exit_monitor_seconds || 10)}s
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div className="text-[9.5px] uppercase tracking-[0.12em] text-[var(--color-dim)]">Net P&amp;L</div>
                          <div className={clsx("text-[17px] font-bold num leading-tight", pl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            {pl >= 0 ? "+" : ""}{fmt.inr(pl)}
                          </div>
                          {p.mtm_pct != null && <div className={clsx("text-[10px] num", pl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.pct(p.mtm_pct)}</div>}
                        </div>
                      </div>
                      <div className="grid grid-cols-4 gap-2 mt-2.5 text-[11px] num">
                        <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5">
                          <div className="text-[9.5px] text-[var(--color-dim)]">ENTRY</div>
                          <div className="font-semibold mt-0.5">₹{fmt.num(p.avg_price, 2)}</div>
                        </div>
                        <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5">
                          <div className="text-[9.5px] text-[var(--color-dim)]">CURRENT PRICE</div>
                          <div className={clsx("font-bold mt-0.5", pl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            {cur ? `₹${fmt.num(cur, 2)}` : "—"}
                          </div>
                          {p.bid != null && <div className="text-[9px] text-[var(--color-dim)] mt-0.5">Bid ₹{fmt.num(p.bid, 2)}</div>}
                        </div>
                        <div className="rounded-md border border-[#4a2024] bg-[#160d0f] px-2 py-1.5">
                          <div className="text-[9.5px] text-[var(--color-down)]">STOP LOSS</div>
                          <div className="font-semibold mt-0.5 text-[var(--color-down)]">₹{fmt.num(p.sl, 2)}</div>
                        </div>
                        <div className="rounded-md border border-[#245233] bg-[#0d1711] px-2 py-1.5">
                          <div className="text-[9.5px] text-[var(--color-up)]">TARGET</div>
                          <div className="font-semibold mt-0.5 text-[var(--color-up)]">₹{fmt.num(p.tp, 2)}</div>
                        </div>
                      </div>
                      <div className="flex items-center justify-between mt-2.5 gap-2">
                        <div className="text-[10px] text-[var(--color-dim)] num">
                          {p.lots || 1} lot · {p.qty} qty · MTM vs entry
                        </div>
                        <div className="flex items-center gap-1.5">
                          {p.signal_id != null && (
                            <Tip text="Open the decision that produced this paper position: setup, scoring, confluence, AI and market context." side="left">
                              <button className="btn btn-ghost !py-1 !px-2 !text-[10.5px]" onClick={() => openTrace(p.signal_id, {
                                contract: p.contract, side: p.option_type, entry: Number(p.avg_price),
                                stop: Number(p.sl), target: Number(p.tp), qty: Number(p.qty), lots: Number(p.lots),
                                opened_at: p.entry_ts, position_id: Number(p.id),
                              })}>
                                <Info size={11} /> Why
                              </button>
                            </Tip>
                          )}
                          <Tip text="Close this paper position at the current bid, minus one tick of slippage. Manual positions are also monitored and auto-closed on SL/TP/reversal." side="left"><button className="btn btn-danger !py-1 !px-2 !text-[10.5px]" onClick={() => closeTrade(p.id, "MANUAL")}>Close at bid</button></Tip>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="space-y-3">
            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <SectionTitle hint="Every simulated buy and sell fill, including statutory charges.">Recent paper orders</SectionTitle>
              {paperOrders.length === 0 && <div className="text-[11px] text-[var(--color-dim)]">No orders yet.</div>}
              <div className="space-y-1">
                {paperOrders.slice(0, 8).map((o) => (
                  <div key={o.id} className="flex items-center justify-between rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5 text-[10.5px]">
                    <div className="flex items-center gap-1.5">
                      <Chip tone={o.side === "BUY" ? "up" : "down"}>{o.side}</Chip>
                      <span className="num text-[var(--color-muted)]">{o.qty} @ ₹{fmt.num(o.fill_price, 2)}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="num text-[var(--color-dim)]">₹{fmt.num(o.charges, 2)}</span>
                      {((o as any).signal_id ?? (o as any).meta?.signal_id) != null && (
                        <button className="btn btn-ghost !px-1.5 !py-0.5 !text-[9px]" onClick={() => openTrace((o as any).signal_id ?? (o as any).meta?.signal_id)}>Why</button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <SectionTitle hint="Closed paper positions with the broker exit reason and net P&L.">Closed paper trades</SectionTitle>
              {paperHistory.length === 0 && <div className="text-[11px] text-[var(--color-dim)]">No closed trades yet.</div>}
              <div className="space-y-1">
                {paperHistory.slice(0, 8).map((t: any) => {
                  const qty = Number(t.qty || 0);
                  const gross = (Number(t.exit_price || 0) - Number(t.avg_price || 0)) * qty;
                  const charges = Number(t.entry_charges || 0) + Number(t.exit_charges || 0);
                  const net = Number(t.realized_pnl || 0);
                  return (
                    <div key={t.id} className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5">
                      <div className="flex items-start justify-between gap-2 text-[10.5px]">
                        <div className="min-w-0">
                          <div className="truncate">
                            {t.meta?.contract ? `${t.meta.contract.strike} ${t.meta.contract.option_type}` : `#${t.id}`}{" "}
                            <span className="text-[var(--color-dim)]">{t.meta?.setup || ""}</span>
                          </div>
                          <div className="text-[9.5px] text-[var(--color-dim)] num mt-0.5">
                            {t.entry_ts?.slice(11, 16)} → {t.exit_ts?.slice(11, 16)} · {t.exit_reason || "CLOSE"} · qty {qty}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div className={clsx("num font-bold", net >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            Net {net >= 0 ? "+" : ""}{fmt.inr(net)}
                          </div>
                          <div className="text-[9px] text-[var(--color-dim)] num mt-0.5">
                            Gross {gross >= 0 ? "+" : ""}{fmt.inr(gross)} · Chg −{fmt.inr(charges)}
                          </div>
                        </div>
                      </div>
                      {t.signal_id != null && (
                        <div className="flex justify-end mt-0.5">
                          <button className="btn btn-ghost !px-1.5 !py-0.5 !text-[9px]" onClick={() => openTrace(t.signal_id, {
                            contract: `NIFTY ${t.expiry || ""} ${t.strike || ""} ${t.option_type || ""}`.trim(),
                            side: t.option_type, entry: Number(t.avg_price), stop: Number(t.initial_sl ?? t.sl),
                            target: Number(t.tp), qty: Number(t.qty), lots: Number(t.lots),
                            exit: Number(t.exit_price), pnl: Number(t.realized_pnl),
                            reason: t.exit_reason, opened_at: t.entry_ts, closed_at: t.exit_ts, position_id: Number(t.id),
                          })}>
                            Why
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
        </div>
      )}

      {tab === "logs" && <PaperSessionLogs onTrace={(id) => openTrace(id)} />}

      {tab === "practice" && (
        <div className="space-y-3">
          <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 flex items-end gap-2 flex-wrap">
            <div>
              <div className="label">Profile</div>
              <select className="select mt-1 !py-1.5 !text-[11px]" value={presetId} onChange={(e) => setPresetId(e.target.value)}>
                {PRESETS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
            <button className="btn btn-primary !py-1.5 !text-[11px]" onClick={run} disabled={loadingPractice || !datasets.length} title="Run the real engine over the imported sessions. No simulated fill shortcuts.">
              {loadingPractice ? <Spinner size={11} /> : <FlaskConical size={11} />} Run backtest
            </button>
            <button className="btn !py-1.5 !text-[11px]" onClick={fetchPractice} disabled={loadingPractice}>
              <RefreshCw size={11} /> Reload
            </button>
            <div className="text-[10.5px] text-[var(--color-dim)] ml-auto text-right">
              <div>{selectedPreset.tagline}</div>
              <div>{selectedPreset.evidence.trades} trades · {selectedPreset.evidence.win}% win · {selectedPreset.evidence.net >= 0 ? "+" : "−"}₹{Math.abs(selectedPreset.evidence.net).toLocaleString("en-IN")} · PF {selectedPreset.evidence.pf ?? "—"}</div>
              <div>{datasets.length ? `${datasets.length} imported sessions · ` : "No datasets yet · "}next-minute fills · full charges</div>
            </div>
          </div>

          {m ? (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
                <Stat label="Net P&L" value={fmt.inr(m.net_pnl)} tone={(m.net_pnl || 0) >= 0 ? "up" : "down"} />
                <Stat label="Return" value={`${m.return_pct ?? 0}%`} tone={(m.return_pct || 0) >= 0 ? "up" : "down"} />
                <Stat label="Trades" value={String(m.trades)} />
                <Stat label="Win rate" value={`${m.win_rate ?? "—"}%`} />
                <Stat label="PF" value={String(m.profit_factor ?? "—")} />
                <Stat label="Max DD" value={fmt.inr(m.max_drawdown?.amount)} tone="down" />
                <Stat label="Charges" value={fmt.inr(m.charges_paid)} />
              </div>

              <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 overflow-x-auto">
                <SectionTitle hint="Every trade in the selected backtest, including entry, exit, R multiple and outcome." right={<span className="text-[10.5px] text-[var(--color-dim)]">analysis → next-minute fill</span>}>Backtest trades</SectionTitle>
                <table className="grid-table">
                  <thead><tr><th className="!text-left">Date</th><th className="!text-left">Contract</th><th className="!text-left">Setup</th><th>Entry</th><th>Exit</th><th>Net</th><th>R</th><th>Result</th></tr></thead>
                  <tbody>
                    {(practice?.trades || []).map((t) => (
                      <tr key={t.id}>
                        <td className="!text-left num">{t.date.slice(5)} {t.entry_time}</td>
                        <td className="!text-left">{t.strike} {t.option_type}</td>
                        <td className="!text-left text-[var(--color-muted)]">{t.setup_name}</td>
                        <td className="num">₹{fmt.num(t.entry, 2)}</td>
                        <td className="num">₹{fmt.num(t.exit, 2)}</td>
                        <td className={clsx("num", t.net_pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(t.net_pnl)}</td>
                        <td className="num">{t.r_multiple}</td>
                        <td><span className="text-[10.5px] text-[var(--color-dim)]">{t.reason}</span></td>
                      </tr>
                    ))}
                    {!practice?.trades?.length && <tr><td colSpan={8} className="!text-center py-4 text-[var(--color-dim)]">No trades in this run.</td></tr>}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <div className="rounded-xl border border-dashed border-[var(--color-line2)] p-8 text-center text-[12px] text-[var(--color-dim)]">
              Run a backtest to see the paper-P&L of the selected profile.
            </div>
          )}
        </div>
      )}

      {tab === "data" && <DataWorkspace onPractice={() => setTab("practice")} />}

      <SignalTraceModal
        signalId={trace?.id ?? null}
        execution={trace?.execution}
        onClose={() => setTrace(null)}
      />
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-2.5">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[15px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
    </div>
  );
}
