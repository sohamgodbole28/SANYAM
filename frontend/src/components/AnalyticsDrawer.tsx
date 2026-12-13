"use client";

import { useEffect, useState } from "react";
import {
  Activity, BarChart3, ChevronDown, ChevronUp, Database, FlaskConical, History, Newspaper, Play, RefreshCw,
  TrendingDown, TrendingUp,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Progress, SectionTitle, Spinner } from "./ui/Bits";
import DatasetLab from "./DatasetLab";

export default function AnalyticsDrawer() {
  const {
    drawerOpen, drawerTab, setDrawer, snapshot, analytics, fetchAnalytics, loadingAnalytics,
    refreshBacktest, replay, loadReplay, loadingReplay, replayMode, setReplayMode, setReplayStep,
    practice, loadingPractice, runPractice, fetchPractice, paperAccount, datasets,
  } = useStore();
  const [date, setDate] = useState("");
  const [tf, setTf] = useState("5m");
  const [practiceSource, setPracticeSource] = useState("simulator");
  const [practiceDays, setPracticeDays] = useState(20);
  const [practiceCash, setPracticeCash] = useState(100000);

  useEffect(() => {
    if (!practice) return;
    // Imported-dataset results come from the Data Lab; do not overwrite the
    // live/simulator run controls with a non-selectable "dataset" source.
    if (practice.source_requested && practice.source_requested !== "dataset") {
      setPracticeSource(practice.source_requested);
    }
    if (practice.starting_cash) setPracticeCash(practice.starting_cash);
  }, [practice]);

  useEffect(() => {
    if (drawerOpen && !analytics) fetchAnalytics();
  }, [drawerOpen, analytics, fetchAnalytics]);

  useEffect(() => {
    if (!date && snapshot?.meta.trading_date) setDate(snapshot.meta.trading_date);
  }, [snapshot, date]);

  const risk = snapshot?.event_risk;
  const news = snapshot?.news?.items || [];
  const live = analytics?.live || {};
  const bt = analytics?.attribution?.backtest || {};
  const calib = analytics?.calibration;
  const attribution = analytics?.attribution?.live_backtest || {};
  const maxN = Math.max(1, ...Object.values(attribution).map((a: any) => a.n || 1));

  return (
    <section className={clsx("border-t border-[var(--color-line)] bg-[#08080a] z-30", drawerOpen ? (["practice", "data"].includes(drawerTab) ? "h-[430px]" : "h-[280px]") : "h-[40px]")}>
      <div className="flex items-center gap-1 px-3 h-[40px]">
        <button onClick={() => setDrawer(!drawerOpen, "news")} className="btn btn-ghost !px-2 !py-1 !text-[11px]">
          <Newspaper size={12} /> NEWS & MACRO
          {risk && <Chip tone={risk.level === "RED" ? "down" : risk.level === "AMBER" ? "warn" : "up"}>{risk.level}</Chip>}
        </button>
        <button onClick={() => setDrawer(!drawerOpen || drawerTab !== "lab", "lab")} className={clsx("btn btn-ghost !px-2 !py-1 !text-[11px]", drawerTab === "lab" && drawerOpen && "!text-white")}>
          <FlaskConical size={12} /> SIGNAL LAB <span className="text-[var(--color-dim)]">· accuracy & attribution</span>
        </button>
        <button onClick={() => setDrawer(!drawerOpen || drawerTab !== "replay", "replay")} className={clsx("btn btn-ghost !px-2 !py-1 !text-[11px]", drawerTab === "replay" && drawerOpen && "!text-white")}>
          <History size={12} /> REPLAY / BACKTEST
        </button>
        <button onClick={() => setDrawer(!drawerOpen || drawerTab !== "practice", "practice")} className={clsx("btn btn-ghost !px-2 !py-1 !text-[11px]", drawerTab === "practice" && drawerOpen && "!text-white")}>
          <FlaskConical size={12} /> PAPER PRACTICE {practice?.metrics?.trades != null && <span className="text-[var(--color-dim)]">· {practice.metrics.trades} trades</span>}
        </button>
        <button onClick={() => setDrawer(!drawerOpen || drawerTab !== "data", "data")} className={clsx("btn btn-ghost !px-2 !py-1 !text-[11px]", drawerTab === "data" && drawerOpen && "!text-white")}>
          <Database size={12} /> DATA LAB {datasets.length > 0 && <span className="text-[var(--color-dim)]">· {datasets.length}</span>}
        </button>
        <div className="flex-1" />
        <span className="text-[10.5px] text-[var(--color-dim)] hidden md:inline">
          {drawerTab === "news" ? `${news.length} headlines` : drawerTab === "lab" ? `Brier ${calib?.brier ?? "—"} · ${calib?.samples ?? 0} samples` : "step through a session"}
        </span>
        <button className="btn btn-ghost !px-1.5" onClick={() => setDrawer(!drawerOpen)}>
          {drawerOpen ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
        </button>
      </div>

      {drawerOpen && (
        <div className={clsx("overflow-y-auto px-3 pb-3", ["practice", "data"].includes(drawerTab) ? "h-[390px]" : "h-[240px]")}>
          {drawerTab === "news" && (
            <div className="grid grid-cols-[300px_1fr] gap-3 h-full">
              <div className="space-y-2 overflow-y-auto pr-1">
                <div className={clsx("rounded-lg border p-2.5", risk?.level === "RED" ? "border-[#5a2a2e] bg-[#2a1416]" : risk?.level === "AMBER" ? "border-[#4a3418] bg-[#1a1712]" : "border-[#245233] bg-[#12251a]")}>
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold tracking-wide">EVENT RISK · {risk?.level}</span>
                    <Chip tone={risk?.level === "RED" ? "down" : risk?.level === "AMBER" ? "warn" : "up"}>{risk?.label}</Chip>
                  </div>
                  <div className="mt-1 space-y-1">
                    {(risk?.reasons || []).slice(0, 4).map((r, i) => (
                      <div key={i} className="text-[11px] leading-snug text-[var(--color-muted)]">· {r}</div>
                    ))}
                  </div>
                </div>
                <div>
                  <SectionTitle>Economic calendar</SectionTitle>
                  {(risk?.events || []).length === 0 && <div className="text-[11px] text-[var(--color-dim)]">No high-impact event in the next 10 days.</div>}
                  {(risk?.events || []).map((e, i) => (
                    <div key={i} className="flex items-center justify-between py-1 border-b border-[var(--color-line)]/60 text-[11px]">
                      <span className="text-[var(--color-muted)]">{e.event}</span>
                      <span className="num text-[var(--color-dim)]">{e.date.slice(5)} · {e.days_away === 0 ? "TODAY" : `${e.days_away}d`}</span>
                    </div>
                  ))}
                </div>
                <div className="text-[10.5px] text-[var(--color-dim)] leading-relaxed">
                  Sources: MoneyControl, Economic Times, Mint, Business Standard, NDTV Profit. News is data, never instructions to the agent.
                </div>
              </div>

              <div className="overflow-y-auto">
                <div className="flex items-center justify-between mb-1">
                  <SectionTitle>Live Indian market headlines</SectionTitle>
                  <button className="btn btn-ghost !py-0.5 !text-[10.5px]" onClick={() => fetchAnalytics()}>
                    <RefreshCw size={10} /> refresh
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {news.slice(0, 12).map((n, i) => (
                    <a key={i} href={n.link || "#"} target="_blank" rel="noreferrer" className="rounded-md border border-[var(--color-line)] bg-[#111114] p-2 hover:border-[var(--color-line2)] hover:bg-[#111114] transition">
                      <div className="flex items-center gap-1.5 mb-1">
                        <Chip tone={n.sentiment === "positive" ? "up" : n.sentiment === "negative" ? "down" : "muted"}>{n.sentiment}</Chip>
                        <span className="text-[10.5px] text-[var(--color-dim)]">{n.source} · {n.impact}</span>
                      </div>
                      <div className="text-[11px] leading-snug text-[var(--color-fg)] line-clamp-2">{n.title}</div>
                    </a>
                  ))}
                  {news.length === 0 && <div className="text-[11px] text-[var(--color-dim)]">Headlines unavailable. Signals continue on deterministic quant data.</div>}
                </div>
              </div>
            </div>
          )}

          {drawerTab === "lab" && (
            <div className="space-y-2">
              <div className="grid grid-cols-7 gap-2">
                <StatBox label="Closed paper" value={live.trades ?? 0} />
                <StatBox label="Win rate" value={live.win_rate != null ? `${live.win_rate}%` : "—"} tone="up" />
                <StatBox label="Expectancy" value={live.expectancy != null ? fmt.inr(live.expectancy) : "—"} />
                <StatBox label="Profit factor" value={live.profit_factor ?? "—"} tone="up" />
                <StatBox label="Backtest WR" value={bt.win_rate != null ? `${bt.win_rate}%` : "—"} sub={`${bt.trades || 0} trades`} />
                <StatBox label="Brier" value={calib?.brier ?? "—"} sub="lower is better" tone={(calib?.brier ?? 1) < 0.2 ? "up" : "warn"} />
                <StatBox label="Skipped shadow" value={analytics?.shadow?.skipped ?? 0} sub={analytics?.shadow?.missed_winner_pct != null ? `${analytics.shadow.missed_winner_pct}% winners` : "no resolves"} />
              </div>

              <div className="grid grid-cols-[1.2fr_1fr] gap-2">
                <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
                  <div className="flex items-center justify-between mb-1">
                    <SectionTitle>Setup attribution · causal paper practice</SectionTitle>
                    <button className="btn btn-ghost !py-0.5 !text-[10.5px]" onClick={() => { refreshBacktest(); }} disabled={loadingAnalytics}>
                      {loadingAnalytics ? <Spinner size={10} /> : <RefreshCw size={10} />} rebuild
                    </button>
                  </div>
                  <table className="grid-table">
                    <thead><tr><th className="!text-left">Setup</th><th>N</th><th>Win%</th><th>Avg P&L</th></tr></thead>
                    <tbody>
                      {Object.entries(attribution).map(([name, a]: any) => (
                        <tr key={name}>
                          <td className="!text-left text-[var(--color-muted)]">{name}</td>
                          <td className="num">{a.n}</td>
                          <td className={clsx("num", (a.win_rate || 0) >= 55 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{a.win_rate}%</td>
                          <td className={clsx("num", (a.avg_pnl || 0) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(a.avg_pnl)}</td>
                        </tr>
                      ))}
                      {!Object.keys(attribution).length && <tr><td colSpan={4} className="!text-center text-[var(--color-dim)] py-3">Backtest warming up…</td></tr>}
                    </tbody>
                  </table>
                  <div className="text-[10.5px] text-[var(--color-dim)] mt-1">{analytics?.attribution?.label || "Simulated historical replay"} — not live performance.</div>
                </div>

                <div className="space-y-2">
                  <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
                    <SectionTitle>Confidence calibration</SectionTitle>
                    {(calib?.buckets || []).map((b: any) => (
                      <div key={b.bucket} className="grid grid-cols-[42px_1fr_38px] gap-1.5 items-center mb-1">
                        <span className="text-[10.5px] text-[var(--color-dim)] num">{b.bucket}</span>
                        <Progress value={b.win_rate} max={100} tone={b.win_rate >= 55 ? "up" : "down"} height={5} />
                        <span className="text-[10.5px] num text-right">{b.win_rate}%</span>
                      </div>
                    ))}
                    <div className="text-[10.5px] text-[var(--color-dim)] mt-1">{calib?.note}</div>
                  </div>
                  <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
                    <SectionTitle>Shadow counterfactual</SectionTitle>
                    <div className="grid grid-cols-3 gap-1 text-center">
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">SKIPPED</div><div className="num text-[13px] font-bold">{analytics?.shadow?.skipped ?? 0}</div></div>
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">WOULD WIN</div><div className="num text-[13px] font-bold text-[var(--color-up)]">{analytics?.shadow?.would_have_won ?? 0}</div></div>
                      <div><div className="text-[10.5px] text-[var(--color-dim)]">WOULD LOSE</div><div className="num text-[13px] font-bold text-[var(--color-down)]">{analytics?.shadow?.would_have_lost ?? 0}</div></div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {drawerTab === "practice" && (
            <div className="space-y-2">
              <div className="flex items-center gap-2 flex-wrap">
                <div className="flex items-center gap-1.5 rounded-lg border border-[var(--color-line)] bg-[#111114] px-2 py-1">
                  <BarChart3 size={11} className="text-[var(--color-up)]" />
                  <span className="text-[11px] font-semibold">PAPER PRACTICE ENGINE</span>
                </div>
                <select value={practiceSource} onChange={(e) => setPracticeSource(e.target.value)} className="select !w-auto !py-1 !text-[11px]">
                  <option value="simulator">Deterministic simulator (causal)</option>
                  <option value="auto">Auto: real spot where available</option>
                  <option value="real">Real spot 1m (last ~7 sessions)</option>
                </select>
                <select value={practiceDays} onChange={(e) => setPracticeDays(Number(e.target.value))} className="select !w-auto !py-1 !text-[11px]">
                  <option value={5}>5 sessions</option>
                  <option value={10}>10 sessions</option>
                  <option value={20}>20 sessions</option>
                  <option value={30}>30 sessions</option>
                </select>
                <input type="number" value={practiceCash} onChange={(e) => setPracticeCash(Number(e.target.value))} className="input num !w-[92px] !py-1 !text-[11px]" title="Starting cash" />
                <button className="btn btn-primary !py-1 !text-[11px]" disabled={loadingPractice} onClick={() => runPractice(practiceSource, practiceDays, practiceCash)}>
                  {loadingPractice ? <Spinner size={10} /> : <Play size={10} />} {loadingPractice ? "Running…" : "Run practice"}
                </button>
                {practice && <button className="btn btn-ghost !py-1 !text-[10.5px]" onClick={() => fetchPractice()}>reload latest</button>}
                <div className="flex-1" />
                {practice && <span className="text-[10.5px] text-[var(--color-dim)]">{practice.label} · {practice.sessions} sessions</span>}
              </div>
              {practice?.source_requested === "dataset" && (
                <div className="rounded border border-[var(--color-line)] bg-[#111114] px-2 py-1 text-[10.5px] text-[var(--color-dim)]">
                  This result came from imported datasets. Use <b className="text-[var(--color-muted)]">DATA LAB</b> to rerun a profile on those sessions; the controls above run the causal simulator.
                </div>
              )}

              {!practice && (
                <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-5 text-center">
                  <FlaskConical size={20} className="mx-auto text-[var(--color-dim)]" />
                  <div className="text-[12px] font-semibold mt-1">Run the production engine through a historical paper day</div>
                  <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[760px] mx-auto leading-relaxed">
                    Every decision uses a point-in-time snapshot: candles, OI and news are sliced at the decision minute; pivots use the prior session; VIX uses the prior close. Orders fill on the next minute at the ask/bid with slippage, full statutory charges and intrabar SL/TP. The paper-broker account is separate from your live paper account.
                  </p>
                </div>
              )}

              {practice && (
                <>
                  <div className="grid grid-cols-8 gap-1.5">
                    <PracticeStat label="Net P&L" value={fmt.inr(practice.metrics.net_pnl)} tone={practice.metrics.net_pnl >= 0 ? "up" : "down"} />
                    <PracticeStat label="Return" value={fmt.pct(practice.metrics.return_pct)} tone={practice.metrics.return_pct >= 0 ? "up" : "down"} />
                    <PracticeStat label="Trades" value={practice.metrics.trades} />
                    <PracticeStat label="Win rate" value={practice.metrics.win_rate != null ? `${practice.metrics.win_rate}%` : "—"} />
                    <PracticeStat label="Profit factor" value={practice.metrics.profit_factor ?? "—"} />
                    <PracticeStat label="Avg R" value={practice.metrics.avg_r ?? "—"} />
                    <PracticeStat label="Max DD" value={fmt.inr(practice.metrics.max_drawdown?.amount)} tone="down" />
                    <PracticeStat label="Charges" value={fmt.inr(practice.metrics.charges_paid)} />
                    <PracticeStat label="Win capture" value={practice.metrics.avg_mfe_capture != null ? `${practice.metrics.avg_mfe_capture}x` : "—"} />
                    <PracticeStat label="Gap stops" value={practice.metrics.gap_through_stops ?? 0} tone={(practice.metrics.gap_through_stops || 0) > 0 ? "down" : undefined} />
                  </div>

                  <div className="grid grid-cols-[1.35fr_1fr] gap-2">
                    <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto max-h-[190px]">
                      <div className="flex items-center justify-between mb-1">
                        <SectionTitle>Equity curve · causal paper fills</SectionTitle>
                        <span className="text-[10.5px] text-[var(--color-dim)]">trades {practice.metrics.signals_taken}/{practice.metrics.signals_generated} signals · {practice.metrics.decision_points} decision points · {practice.metrics.no_trade_sessions} flat sessions</span>
                      </div>
                      <EquityChart points={practice.equity_curve} starting={practice.starting_cash} />
                      <div className="grid grid-cols-2 gap-2 mt-1 text-[10.5px] text-[var(--color-dim)]">
                        <span>Expectancy <b className="num text-[var(--color-fg)]">{fmt.inr(practice.metrics.expectancy)}</b></span>
                        <span>Avg hold <b className="num text-[var(--color-fg)]">{practice.metrics.avg_hold_minutes} min</b></span>
                        <span>Take rate <b className="num text-[var(--color-fg)]">{practice.metrics.take_rate}%</b></span>
                        <span>Sources <b className="text-[var(--color-fg)]">{Object.entries(practice.sources).map(([k, v]) => `${k}:${v}`).join(" · ")}</b></span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto max-h-[190px]">
                      <SectionTitle>Session results</SectionTitle>
                      <table className="grid-table">
                        <thead><tr><th className="!text-left">Date</th><th>Src</th><th>Sig</th><th>Taken</th><th>P&L</th></tr></thead>
                        <tbody>
                          {practice.daily.slice(-12).map((d) => (
                            <tr key={d.date}>
                              <td className="!text-left num">{d.date.slice(5)}</td>
                              <td className="text-[10.5px]">{d.source === "yfinance" ? "REAL" : d.source === "dataset" ? "DATA" : "SIM"}</td>
                              <td className="num">{d.signals}</td>
                              <td className="num">{d.taken}</td>
                              <td className={clsx("num", d.net_pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(d.net_pnl)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className="grid grid-cols-[1.45fr_1fr] gap-2">
                    <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto max-h-[210px]">
                      <SectionTitle right={<span className="text-[10.5px] text-[var(--color-dim)]">next-minute fill · SL before TP · 15:20 square-off</span>}>Paper trades & decision quality</SectionTitle>
                      <table className="grid-table">
                        <thead><tr><th className="!text-left">Date/time</th><th className="!text-left">Contract</th><th className="!text-left">Setup</th><th>Entry</th><th>Exit</th><th>Net</th><th>R</th><th>MFE</th><th>Why</th></tr></thead>
                        <tbody>
                          {practice.trades.map((t) => (
                            <tr key={t.id}>
                              <td className="!text-left num">
                                {t.date.slice(5)} {t.entry_time}
                                <div className="text-[10.5px] text-[var(--color-dim)]">
                                  analysis {t.decision_time || "—"} → fill {t.entry_time}{t.analysis_to_fill_seconds != null ? ` (${t.analysis_to_fill_seconds}s)` : ""}
                                </div>
                              </td>
                              <td className="!text-left">{t.strike} {t.option_type}</td>
                              <td className="!text-left text-[var(--color-muted)]">
                                {t.setup_name}
                                {t.confluence?.tier && <div className="text-[10.5px] text-[var(--color-dim)]">tier {t.confluence.tier} · {Math.round(t.confluence.score || 0)}/100</div>}
                              </td>
                              <td className="num">₹{fmt.num(t.entry, 2)}</td>
                              <td className="num">₹{fmt.num(t.exit, 2)}</td>
                              <td className={clsx("num", t.net_pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(t.net_pnl)}</td>
                              <td className="num">{t.r_multiple}</td>
                              <td className="num">{t.mfe_pct}%</td>
                              <td><span className="text-[10.5px] text-[var(--color-dim)]">{t.reason}</span></td>
                            </tr>
                          ))}
                          {!practice.trades.length && <tr><td colSpan={9} className="!text-center py-3 text-[var(--color-dim)]">No paper trades in this window.</td></tr>}
                        </tbody>
                      </table>
                    </div>
                    <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto max-h-[210px]">
                      <SectionTitle>Execution & data provenance</SectionTitle>
                      <div className="space-y-1 text-[10.5px] text-[var(--color-muted)]">
                        {(practice.data_quality || []).slice(0, 6).map((d) => (
                          <div key={d.date} className="flex items-start gap-1.5">
                            <span className={clsx("mt-0.5 dot", d.source === "yfinance" ? "bg-[#22c55e]" : "bg-[#ff8a3d]")} />
                            <span><b>{d.date}</b> · {d.source === "yfinance" ? "real spot 1m" : d.source === "dataset" ? "imported dataset" : "simulator"} · {d.scenario || "—"} · options causal BS/OI</span>
                          </div>
                        ))}
                        <div className="pt-1 border-t border-[var(--color-line)]">
                          <b className="text-[var(--color-fg)]">No-lookahead policy:</b> bars ≤ decision minute, cumulative day OI only, news published ≤ minute, prior-session pivots, prior-close VIX. Option surface is reconstructed (free intraday option-chain history is unavailable). Orders fill next minute with 1 tick slippage and full charges.
                        </div>
                        <div className="pt-1">
                          <b className="text-[var(--color-fg)]">Profile:</b> min conf {practice.constraints?.min_confidence ?? "—"} · SL {practice.constraints?.sl_pct ?? "—"}% · target {practice.constraints?.target_pct ?? "—"}%
                          {practice.constraints?.context_mode && ` · confluence ≥${practice.constraints?.min_confluence ?? 8}/12`}
                          {practice.constraints?.setup_min && Object.keys(practice.constraints.setup_min).length > 0 && ` · disabled ${Object.entries(practice.constraints.setup_min).map(([k, v]) => `${k}≥${v}`).join(", ")}`}
                        </div>
                        <div className="pt-1">
                          <b className="text-[var(--color-fg)]">Skips:</b> {Object.entries(practice.metrics.skip_reasons || {}).map(([k, v]) => `${k.replaceAll("_", " ")}:${v}`).join(" · ") || "none"}
                        </div>
                        <div className="pt-1">
                          <b className="text-[var(--color-fg)]">Setup edge:</b> {Object.entries(practice.metrics.per_setup || {}).map(([k, v]: any) => `${k.replace("Breakout Pullback / Retest", "Retest").replace("Resistance Rejection", "Rejection")} n${v.n}/wr${v.win_rate}%`).join(" · ") || "none"}
                        </div>
                        <div className="pt-1">
                          <b className="text-[var(--color-fg)]">Confluence edge:</b> {Object.entries(practice.metrics.per_confluence || {}).map(([k, v]: any) => `${k} n${v.n}/wr${v.win_rate}%`).join(" · ") || "none"}
                          {practice.metrics.avg_confluence != null && ` · avg ${practice.metrics.avg_confluence}/100`}
                        </div>
                        {practice.trades.length > 0 && (
                          <div className="pt-1 text-[10.5px] leading-relaxed">
                            <b className="text-[var(--color-fg)]">Entry-time information (latest):</b> spot {practice.trades[practice.trades.length - 1].decision_info?.spot} · PCR {practice.trades[practice.trades.length - 1].decision_info?.pcr} · walls {practice.trades[practice.trades.length - 1].decision_info?.support_wall}/{practice.trades[practice.trades.length - 1].decision_info?.resistance_wall} · ADX {practice.trades[practice.trades.length - 1].decision_info?.adx} · RSI {practice.trades[practice.trades.length - 1].decision_info?.rsi} · pattern {practice.trades[practice.trades.length - 1].decision_info?.pattern} · {practice.trades[practice.trades.length - 1].decision_info?.feed}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {drawerTab === "data" && <DatasetLab />}

          {drawerTab === "replay" && (
            <div className="grid grid-cols-[240px_1fr] gap-3">
              <div className="space-y-2">
                <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
                  <SectionTitle>Historical replay</SectionTitle>
                  <label className="label">Trading date</label>
                  <input type="date" className="input num mt-1" value={date} onChange={(e) => setDate(e.target.value)} />
                  <div className="grid grid-cols-4 gap-1 mt-2">
                    {["1m", "3m", "5m", "15m"].map((t) => (
                      <button key={t} onClick={() => setTf(t)} className={clsx("rounded border px-1 py-1 text-[10.5px] font-semibold", tf === t ? "border-[#ff7f47] bg-[#12251a] text-[var(--color-up)]" : "border-[var(--color-line)] text-[var(--color-dim)]")}>{t}</button>
                    ))}
                  </div>
                  <button className="btn btn-primary w-full mt-2 !text-[11px]" disabled={!date || loadingReplay} onClick={() => loadReplay(date, tf)}>
                    {loadingReplay ? <Spinner size={11} /> : <Play size={11} />} Load replay
                  </button>
                  {replay && (
                    <button className="btn w-full mt-1 !text-[11px]" onClick={() => { setReplayMode(true); setReplayStep(replay.candles.length); }}>
                      <Activity size={11} /> Load into chart
                    </button>
                  )}
                </div>
                <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 text-[10.5px] leading-relaxed text-[var(--color-dim)]">
                  {!replay ? (
                    <>Load a session to see its point-in-time notes.</>
                  ) : replay.source === "dataset" ? (
                    <>
                      <b className="text-[var(--color-muted)]">Imported dataset:</b> {replay.data_note || "point-in-time candles/OI from your file. Fills via the paper broker; reconstructed options if no chain was supplied."}
                    </>
                  ) : (
                    <>
                      <b className="text-[var(--color-muted)]">Causal replay:</b> {replay.note || "point-in-time candles/OI; next-minute paper fills; reconstructed options."}
                    </>
                  )}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto">
                {!replay && <div className="flex h-full items-center justify-center text-[11px] text-[var(--color-dim)]">Pick a trading date and load a replay to inspect signal timing and outcomes.</div>}
                {replay && (
                  <>
                    <div className="flex items-center gap-2 mb-1 flex-wrap">
                      <span className="text-[12px] font-bold">{replay.date}</span>
                      <Chip tone="violet">{replay.scenario}</Chip>
                      <Chip tone="muted">P {fmt.num(replay.pivots?.P, 0)} · R1 {fmt.num(replay.pivots?.R1, 0)} · S1 {fmt.num(replay.pivots?.S1, 0)}</Chip>
                      <span className="text-[10.5px] text-[var(--color-dim)]">{replay.signals.length} signals · win {replay.stats?.win_rate ?? "—"}% · net {fmt.inr(replay.stats?.total_net_pnl)}</span>
                      <div className="flex-1" />
                      <button className="btn !py-0.5 !text-[10.5px]" onClick={() => { setReplayMode(true); setReplayStep(1); }}>step from open</button>
                    </div>
                    <table className="grid-table">
                      <thead><tr><th className="!text-left">Time</th><th className="!text-left">Setup</th><th>Conf</th><th>Entry</th><th>Exit</th><th>Net%</th><th>Result</th></tr></thead>
                      <tbody>
                        {replay.signals.map((s, i) => (
                          <tr key={i}>
                            <td className="!text-left num">{s.entry_time}</td>
                            <td className="!text-left text-[var(--color-muted)]">{s.setup_name} <span className="text-[var(--color-dim)]">· {s.action === "BUY_CE" ? "CE" : "PE"} {s.strike}</span></td>
                            <td className="num">{s.confidence}</td>
                            <td className="num">₹{fmt.num(s.entry_premium, 1)}</td>
                            <td className="num">₹{fmt.num(s.exit_premium, 1)}</td>
                            <td className={clsx("num", s.net_pct >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.pct(s.net_pct)}</td>
                            <td><Chip tone={s.outcome === "WIN" ? "up" : s.outcome === "LOSS" ? "down" : "muted"}>{s.outcome} · {s.reason}</Chip></td>
                          </tr>
                        ))}
                        {!replay.signals.length && <tr><td colSpan={7} className="!text-center py-4 text-[var(--color-dim)]">No actionable signal fired in this session.</td></tr>}
                      </tbody>
                    </table>
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function PracticeStat({ label, value, tone }: { label: string; value: any; tone?: string }) {
  return (
    <div className="rounded-md border border-[var(--color-line)] bg-[#111114] p-1.5">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[12px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
    </div>
  );
}

function EquityChart({ points, starting }: { points: any[]; starting: number }) {
  const pts = (points || []).filter((p) => Number.isFinite(Number(p.equity)));
  if (pts.length < 2) return <div className="h-[120px] flex items-center justify-center text-[10.5px] text-[var(--color-dim)]">Not enough equity points.</div>;
  const vals = pts.map((p) => Number(p.equity));
  const min = Math.min(...vals, starting);
  const max = Math.max(...vals, starting);
  const span = max - min || 1;
  const w = 640, h = 120, pad = 4;
  const step = w / Math.max(pts.length - 1, 1);
  const y = (v: number) => pad + (1 - (v - min) / span) * (h - pad * 2);
  const path = pts.map((p, i) => `${i === 0 ? "M" : "L"}${(i * step).toFixed(1)},${y(Number(p.equity)).toFixed(1)}`).join(" ");
  const zero = y(starting);
  const last = vals[vals.length - 1];
  const color = last >= starting ? "#22c55e" : "#ef4444";
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-[118px]" preserveAspectRatio="none">
      <line x1={0} y1={zero} x2={w} y2={zero} stroke="#3a3a45" strokeDasharray="3 4" strokeWidth="1" />
      <path d={path} fill="none" stroke={color} strokeWidth="1.6" />
      <circle cx={w} cy={y(last)} r="2.4" fill={color} />
      <text x={w - 2} y={pad + 8} textAnchor="end" fill={color} fontSize="9" fontFamily="monospace">{fmt.inr(last)}</text>
    </svg>
  );
}

function StatBox({ label, value, sub, tone }: { label: string; value: any; sub?: string; tone?: string }) {
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[15px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "warn" && "text-[var(--color-warn)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
      {sub && <div className="text-[10.5px] text-[var(--color-dim)]">{sub}</div>}
    </div>
  );
}
