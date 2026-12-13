"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ArrowDownRight, ArrowUpRight, Ban, ChevronRight, History, Pause, Play,
  RotateCcw, SkipForward, Sparkles, StepForward, X,
} from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Hint, Progress, SectionTitle, Spinner, Tip } from "./ui/Bits";

const PROFILES: Record<string, { label: string; patch: any }> = {
  balanced: { label: "Balanced", patch: { context_mode: true, min_confluence: 8 } },
  loss_control: { label: "Loss-control", patch: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 22 } },
  max_profit: { label: "Max-profit", patch: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 25 } },
  baseline: { label: "Baseline", patch: { context_mode: false, min_confluence: 6 } },
};

function mins(t?: string | null) {
  if (!t) return -1;
  const [h, m] = String(t).split(":").map(Number);
  return (h || 0) * 60 + (m || 0);
}

type Row = { decision: any; trade?: any; key: string };

export default function AutonomousReplay() {
  const {
    practice, datasets, loadingPractice, importingDataset, runDatasetPractice,
    fetchYahooDataset, fetchUpstoxDataset, fetchDatasets, fetchPractice, paperAccount, settings, snapshot, setView, scan, setReplayMode, saveRisk, setDecisionMode, setDecisionCadence,
  } = useStore();
  const [date, setDate] = useState("");
  const [profile, setProfile] = useState("max_profit");
  const [aiAudit, setAiAudit] = useState(false);
  const [aiPolicy, setAiPolicy] = useState("advisory");
  const [aiMaxCalls, setAiMaxCalls] = useState(4);
  const [customMinutes, setCustomMinutes] = useState(5);
  const [customConfirm, setCustomConfirm] = useState(false);
  const [capital, setCapital] = useState(100000);
  const [maxLoss, setMaxLoss] = useState(3000);
  const [dailyLoss, setDailyLoss] = useState(8000);
  const [speed, setSpeed] = useState(1);
  const [timeline, setTimeline] = useState<Row[]>([]);
  const [cursor, setCursor] = useState(0);
  const [running, setRunning] = useState(false);
  const [started, setStarted] = useState(false);
  const [error, setError] = useState("");
  const [previous, setPrevious] = useState<any>(null);
  const [traceRow, setTraceRow] = useState<Row | null>(null);

  const chronological = useMemo(() => [...datasets].sort((a, b) => a.date.localeCompare(b.date)), [datasets]);
  const latestDate = chronological[chronological.length - 1]?.date || snapshot?.meta.trading_date || new Date().toISOString().slice(0, 10);

  useEffect(() => {
    if (!datasets.length) fetchDatasets();
    if (!practice) fetchPractice();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!date) setDate(snapshot?.meta.trading_date || latestDate);
  }, [date, snapshot, latestDate]);

  const dataset = chronological.find((d) => d.date === date && d.source === "upstox_1m")
    || chronological.find((d) => d.date === date);
  const decisionMode: "5m" | "1m" | "hybrid" | "custom" = ((settings?.risk as any)?.decision_mode || "5m");
  const decisionMinutes = Number((settings?.risk as any)?.decision_minutes || (decisionMode === "1m" ? 1 : 5));
  const deep: any = settings?.ai?.deep;
  const aiConfigured = !!settings?.ai?.enabled && (
    deep?.provider === "mock" || deep?.provider === "ollama" ||
    !!(deep?.has_key || (deep?.api_key && deep.api_key !== ""))
  );

  async function ensureDataset() {
    if (dataset) return dataset;
    // Upstox is the primary source. Yahoo is only a fallback for recent dates.
    if (settings?.broker?.provider === "upstox" && settings?.broker?.access_token) {
      try {
        return await fetchUpstoxDataset({ date });
      } catch {
        // fall through to Yahoo
      }
    }
    try {
      return await fetchYahooDataset({ date });
    } catch {
      return null;
    }
  }

  async function start() {
    setRunning(false);
    setStarted(false);
    setTimeline([]);
    setCursor(0);
    setError("");
    setPrevious(practice?.metrics ? {
      net: practice.metrics.net_pnl,
      trades: practice.metrics.trades,
      win: practice.metrics.win_rate,
      capital: practice.starting_cash,
      maxLoss: practice.constraints?.max_loss_per_trade,
      date: practice.data_quality?.[0]?.date,
      ai: practice.ai?.requested ? (practice.ai?.enabled ? "on" : "idle") : "off",
      aiPolicy: practice.ai?.policy || "advisory",
      mode: practice.constraints?.decision_mode || "5m",
    } : null);
    const ds = await ensureDataset();
    if (!ds) {
      setError(`No 1-minute data for ${date}. Upstox history starts in 2022; Yahoo keeps roughly the last seven sessions. Import a CSV/JSON in Paper → Data for older dates.`);
      return;
    }
    const cap = Math.max(1000, Number(capital) || 100000);
    const ml = Math.max(100, Number(maxLoss) || 3000);
    const dl = Math.max(ml, Number(dailyLoss) || 8000);
    const constraints = {
      ...PROFILES[profile].patch,
      capital: cap,
      budget: cap,
      max_loss_per_trade: ml,
      daily_max_loss: dl,
      ai_policy: aiPolicy,
      ai_max_calls: Math.max(1, Math.min(20, Number(aiMaxCalls) || 4)),
      decision_mode: decisionMode,
      decision_minutes: decisionMinutes,
    };
    const result = await runDatasetPractice([ds.id], constraints, cap, aiAudit);
    if (!result) {
      setError("Backtest produced no result.");
      return;
    }
    const trades = result.trades || [];
    const rows: Row[] = (result.decisions || []).map((d: any, i: number) => {
      let trade: any = undefined;
      if (d.taken) {
        trade = trades.find((t: any) =>
          t.date === d.date &&
          Math.abs(mins(t.entry_time) - mins(d.time)) <= 2 &&
          (!d.setup_id || !t.setup_id || t.setup_id === d.setup_id),
        );
      }
      return { decision: d, trade, key: `${d.date}-${d.time}-${i}` };
    });
    if (!rows.length) {
      setError("No decision points in this backtest.");
      return;
    }
    setTimeline(rows);
    setCursor(0);
    setStarted(true);
    setRunning(true);
  }

  useEffect(() => {
    if (!running || !timeline.length) return;
    const ms = Math.max(30, Math.round(220 / speed));
    const step = speed >= 4 ? 2 : 1;
    const id = setInterval(() => {
      setCursor((c) => Math.min(c + step, timeline.length - 1));
    }, ms);
    return () => clearInterval(id);
  }, [running, speed, timeline.length]);

  useEffect(() => {
    if (running && timeline.length && cursor >= timeline.length - 1) setRunning(false);
  }, [cursor, running, timeline.length]);

  const current = timeline[Math.min(cursor, Math.max(timeline.length - 1, 0))];
  const nowMin = current ? mins(current.decision.time) : -1;
  const nowDate = current?.decision.date;

  const revealed = useMemo(() => timeline.slice(0, cursor + 1), [timeline, cursor]);
  const calls = revealed.filter((r) => r.trade);
  const closed = revealed.filter((r) => r.trade && r.trade.exit_time && (
    r.trade.date < nowDate || (r.trade.date === nowDate && mins(r.trade.exit_time) <= nowMin)
  ));
  const active = [...calls].reverse().find((r) => !closed.includes(r));
  const net = closed.reduce((s, r) => s + Number(r.trade.net_pnl || 0), 0);
  const wins = closed.filter((r) => Number(r.trade.net_pnl || 0) > 0).length;
  const winRate = closed.length ? (wins / closed.length) * 100 : null;
  const startCash = practice?.starting_cash || capital;
  const equity = startCash + net;
  const progress = timeline.length ? ((cursor + 1) / timeline.length) * 100 : 0;
  const complete = started && cursor >= timeline.length - 1;
  const curveVals = [startCash];
  closed.forEach((r) => curveVals.push(curveVals[curveVals.length - 1] + Number(r.trade.net_pnl || 0)));
  const curveMin = Math.min(...curveVals);
  const curveMax = Math.max(...curveVals);
  const curvePoints = curveVals.map((v, i) => {
    const x = curveVals.length === 1 ? 0 : (i / (curveVals.length - 1)) * 300;
    const y = 58 - ((v - curveMin) / Math.max(curveMax - curveMin, 1)) * 50;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");

  const action = current?.decision?.action || "NO_TRADE";
  const taken = !!current?.trade;
  const label = action === "BUY_CE" ? "BUY CALL" : action === "BUY_PE" ? "BUY PUT" : "WAIT";
  const tone = action === "BUY_CE" ? "up" : action === "BUY_PE" ? "down" : "warn";
  const info = current?.decision?.info || {};
  const conf = current?.decision?.confidence;
  const tier = current?.decision?.confluence?.tier;
  const dq = practice?.data_quality?.[0];

  function nextCall() {
    const idx = timeline.findIndex((r, i) => i > cursor && String(r.decision.action).startsWith("BUY"));
    if (idx >= 0) setCursor(idx);
  }

  function nextDay() {
    const base = timeline[cursor]?.decision.date;
    const idx = timeline.findIndex((r, i) => i > cursor && r.decision.date !== base);
    if (idx >= 0) setCursor(idx);
  }

  function step() {
    setRunning(false);
    setCursor((c) => Math.min(c + 1, Math.max(timeline.length - 1, 0)));
  }

  function reset() {
    setRunning(false);
    setCursor(0);
    setStarted(!!timeline.length);
  }

  function live() {
    setReplayMode(false);
    setView("signals");
    scan(false, false);
  }

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="display text-[26px] leading-none flex items-center gap-2">
                <Sparkles size={17} className="text-[var(--color-gold)]" /> Replay studio
              </h2>
              <div className="flex items-center rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-0.5">
                <button onClick={live} title="Return to the live Signals view and run a fresh scan." className="rounded-md px-2.5 py-1 text-[11px] font-bold text-[var(--color-muted)] hover:text-white flex items-center gap-1">
                  <Play size={9} /> LIVE CALLS
                </button>
                <button title="You are in replay mode. Pick a date and run." className="rounded-md px-2.5 py-1 text-[11px] font-bold bg-[#2a2a32] text-white flex items-center gap-1">
                  <History size={9} /> REPLAY
                </button>
              </div>
            </div>
            <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[720px]">
              Pick a date, set the capital and loss you can tolerate, and watch every 5-minute decision. The same engine, risk gates and paper broker are used in live mode. AI audit runs during the backtest; the playback then shows those recorded decisions.
            </p>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <div className="flex items-center rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-0.5" title="AI audit runs after the deterministic engine and can confirm, downgrade or veto a call">
              <button onClick={() => setAiAudit(false)} className={clsx("rounded-md px-2 py-1 text-[10.5px] font-bold flex items-center gap-1", !aiAudit ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}>AI OFF</button>
              <button onClick={() => setAiAudit(true)} className={clsx("rounded-md px-2 py-1 text-[10.5px] font-bold flex items-center gap-1", aiAudit ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}><Sparkles size={8} /> AI ON</button>
            </div>
            {aiAudit && (
              <>
                <select className="select !w-auto !py-1.5 !text-[11px]" value={aiPolicy} onChange={(e) => setAiPolicy(e.target.value)} title="What a DOWNGRADE does">
                  <option value="advisory">AI: advisory</option>
                  <option value="veto_downgrade">AI: veto downgrades</option>
                  <option value="half_size">AI: half size</option>
                </select>
                <label className="flex items-center gap-1 text-[10.5px] text-[var(--color-dim)]" title="Maximum AI-audited calls per replay. Reasoning calls can take 20–40s each.">
                  cap
                  <input type="number" min={1} max={20} value={aiMaxCalls} onChange={(e) => setAiMaxCalls(Number(e.target.value))} className="input num !w-[48px] !py-1 !text-[10.5px]" />
                </label>
              </>
            )}
            {aiAudit && !aiConfigured && <Chip tone="warn">NO KEY</Chip>}
            <div className="flex items-center rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-0.5" title={`Global mode: ${decisionMode === "custom" ? `${decisionMinutes}m custom` : decisionMode === "hybrid" ? `${decisionMinutes}m + 1m confirm` : decisionMode}. Applies to live scan cadence and every replay/backtest.`}>
              <button onClick={() => setDecisionMode("5m")} className={clsx("rounded-md px-2 py-1 text-[10.5px] font-bold", decisionMode === "5m" ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}>5m</button>
              <button onClick={() => setDecisionMode("1m")} className={clsx("rounded-md px-2 py-1 text-[10.5px] font-bold", decisionMode === "1m" ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}>1m</button>
              <button onClick={() => setDecisionMode("hybrid")} className={clsx("rounded-md px-2 py-1 text-[10.5px] font-bold", decisionMode === "hybrid" ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}>5m+1m</button>
            </div>
            <div className="flex items-center gap-1" title="Custom decision cadence, 1–15 minutes">
              <input type="number" min={1} max={15} value={customMinutes} onChange={(e) => setCustomMinutes(Number(e.target.value))} className="input num !w-[48px] !py-1 !text-[10.5px]" />
              <label className="flex items-center gap-1 text-[10.5px] text-[var(--color-dim)]">
                <input type="checkbox" checked={customConfirm} onChange={(e) => setCustomConfirm(e.target.checked)} className="accent-[#22c55e]" />
                1m
              </label>
              <button className="btn !py-1 !px-2 !text-[10.5px]" title="Apply the custom decision cadence globally." onClick={() => setDecisionCadence(Math.max(1, Math.min(15, customMinutes)), customConfirm)}>Set</button>
            </div>
            <select className="select !w-auto !py-1.5 !text-[11px]" title="Strategy profile: changes confluence, stop and target settings." value={profile} onChange={(e) => setProfile(e.target.value)}>
              {Object.entries(PROFILES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
            <button className="btn btn-primary !py-1.5 !text-[11px]" title="Fetch the session if needed, run the causal backtest, then load the decisions for playback." onClick={start} disabled={loadingPractice || importingDataset}>
              {loadingPractice || importingDataset ? <Spinner size={11} /> : <Play size={11} />}
              {loadingPractice ? (aiAudit ? "AI auditing…" : "Running…") : importingDataset ? "Fetching…" : dataset ? "Run replay" : "Fetch & run"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2 mt-3">
          <Field label="Date" tip="Session to replay. If it is not imported, Sanyam fetches the day first.">
            <input type="date" className="input num mt-1 !py-1.5 !text-[11px]" value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Capital" tip="Starting paper capital for this replay.">
            <input type="number" step={5000} className="input num mt-1 !py-1.5 !text-[11px]" value={capital} onChange={(e) => setCapital(Number(e.target.value))} />
          </Field>
          <Field label="Max loss / trade" tip="Net rupee risk allowed on one trade in this replay.">
            <input type="number" step={500} className="input num mt-1 !py-1.5 !text-[11px]" value={maxLoss} onChange={(e) => setMaxLoss(Number(e.target.value))} />
          </Field>
          <Field label="Daily loss limit" tip="Stop new entries after this much realised loss in the replay day.">
            <input type="number" step={500} className="input num mt-1 !py-1.5 !text-[11px]" value={dailyLoss} onChange={(e) => setDailyLoss(Number(e.target.value))} />
          </Field>
          <div className="flex items-end">
            <Tip className="w-full" text="Copy the risk settings saved in Strategy & Risk into this replay." side="top">
              <button className="btn w-full !py-1.5 !text-[11px]" onClick={() => { setCapital(Number(settings?.risk?.capital || 100000)); setMaxLoss(Number(settings?.risk?.max_loss_per_trade || 3000)); setDailyLoss(Number(settings?.risk?.daily_max_loss || 8000)); }}>
                Use saved risk
              </button>
            </Tip>
          </div>
          <div className="flex items-end text-[10.5px] text-[var(--color-dim)] leading-snug">
            {dataset ? (
              <span><b className="text-[var(--color-up)]">Imported</b> · {dataset.source === "upstox_1m" ? "Upstox" : dataset.source === "yahoo_1m" ? "Yahoo" : dataset.source} · {dataset.candles_count ?? dataset.quality?.candles ?? 0} bars · {dataset.quality?.score ?? "—"}/100</span>
            ) : (
              <span>Not imported · Yahoo 1m will be fetched for this date on run.</span>
            )}
          </div>
        </div>

        {aiAudit && (
          <div className="mt-2 text-[10.5px] text-[var(--color-dim)] leading-snug">
            {aiPolicy === "advisory"
              ? "Advisory: AI CONFIRM/DOWNGRADE changes confidence only. P&L is identical unless the AI returns WAIT (veto)."
              : aiPolicy === "veto_downgrade"
                ? "Veto downgrades: any AI DOWNGRADE skips the call. This can remove winners as well as losers."
                : "Half size: AI DOWNGRADE halves lots when the trade is at least 2 lots; 1-lot trades cannot be reduced."}
            {" "}Reasoning calls can take 20–40s; this run audits at most {aiMaxCalls} calls.
          </div>
        )}

        <div className="flex items-center gap-2 mt-2 flex-wrap">
          <button
            className="btn !py-1 !text-[10.5px]"
            onClick={() => saveRisk({
              capital, budget: capital, max_loss_per_trade: maxLoss, daily_max_loss: dailyLoss,
              ...PROFILES[profile].patch,
            })}
            title="Use the same capital, loss limits and strategy profile for live calls"
          >
            Apply these risk settings to Live
          </button>
          <span className="text-[10.5px] text-[var(--color-dim)]">
            Live calls will use ₹{Number(capital).toLocaleString("en-IN")} capital, ₹{Number(maxLoss).toLocaleString("en-IN")} max/trade, ₹{Number(dailyLoss).toLocaleString("en-IN")} daily stop.
          </span>
        </div>

        {error && <div className="mt-2 text-[11px] text-[var(--color-down)]">{error}</div>}

        {started && (
          <div className="mt-3 flex items-center gap-2 flex-wrap">
            <button className="btn !py-1.5 !text-[11px]" onClick={() => setRunning((v) => !v)} disabled={complete}>
              {running ? <Pause size={11} /> : <Play size={11} />} {running ? "Pause" : "Resume"}
            </button>
            <button className="btn !py-1.5 !text-[11px]" onClick={step} disabled={complete}><StepForward size={11} /> Step</button>
            <button className="btn !py-1.5 !text-[11px]" onClick={reset}><RotateCcw size={11} /> Restart</button>
            <button className="btn !py-1.5 !text-[11px]" onClick={nextCall}><SkipForward size={11} /> Next call</button>
            <button className="btn !py-1.5 !text-[11px]" onClick={nextDay}><ChevronRight size={11} /> Next day</button>
            <div className="flex items-center rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-0.5">
              {[0.5, 1, 2, 4, 8].map((s) => (
                <button key={s} onClick={() => setSpeed(s)} className={clsx("px-2 py-1 text-[10.5px] font-bold rounded", speed === s ? "bg-[#2a2a32] text-white" : "text-[var(--color-dim)]")}>{s}×</button>
              ))}
            </div>
            <div className="flex-1 min-w-[140px]">
              <div className="flex justify-between text-[10.5px] text-[var(--color-dim)] mb-1">
                <span>
                  {current ? `${current.decision.date} · ${current.decision.time}` : "—"}
                  {dq ? ` · ${dq.bars} bars · ${String(dq.dataset_name || "").includes("Upstox") ? "Upstox" : String(dq.dataset_name || "").includes("Yahoo") ? "Yahoo" : "local data"}` : ""}
                </span>
                <span className="num">{Math.min(cursor + 1, timeline.length)} / {timeline.length}</span>
              </div>
              <Progress value={progress} max={100} tone={complete ? "up" : "info"} height={4} />
            </div>
          </div>
        )}
      </div>

      {!started && (
        <div className="rounded-xl border border-dashed border-[var(--color-line2)] p-10 text-center">
          <Sparkles size={24} className="mx-auto text-[var(--color-dim)]" />
          <div className="text-[14px] font-semibold mt-2">Watch the engine think</div>
          <p className="text-[11px] text-[var(--color-dim)] mt-1 max-w-[620px] mx-auto leading-relaxed">
            This runs the full causal backtest once, then steps through every decision at 0.5×–8×. 5m cadence gives 72 decisions per session; 1m gives 375; 5m+1m uses the 5m signal, waits for the next 1m close to confirm, then fills on the following minute. Change the date, capital, loss limits or cadence and run again to compare.
          </p>
        </div>
      )}

      {started && current && (
        <div className="grid grid-cols-1 xl:grid-cols-[1.25fr_1fr] gap-3">
          <div className="space-y-3">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <Mini label="Calls taken" value={String(calls.length)} />
              <Mini label="Closed" value={String(closed.length)} />
              <Mini label="Net P&L" value={fmt.inr(net)} tone={net >= 0 ? "up" : "down"} />
              <Mini label="Equity" value={fmt.inr(equity)} tone={equity >= startCash ? "up" : "down"} />
            </div>

            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <div className="flex items-center justify-between">
                <span className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">Paper equity · revealed</span>
                <span className={clsx("text-[11px] font-bold num", equity >= startCash ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(equity)}</span>
              </div>
              <svg viewBox="0 0 300 64" className="w-full h-[58px] mt-1" preserveAspectRatio="none">
                <line x1="0" y1="58" x2="300" y2="58" stroke="#2a2a32" strokeWidth="1" />
                {curvePoints && <polyline points={curvePoints} fill="none" stroke={equity >= startCash ? "#22c55e" : "#ef4444"} strokeWidth="1.6" />}
              </svg>
            </div>

            <div className={clsx(
              "rounded-xl border p-3",
              tone === "up" ? "border-[#245233] bg-gradient-to-br from-[#12251a] to-[#111114]"
                : tone === "down" ? "border-[#5a2a2e] bg-gradient-to-br from-[#2a1416] to-[#111114]"
                  : "border-[var(--color-line2)] bg-[#0b0b0e]",
            )}>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className={clsx("w-9 h-9 rounded-lg flex items-center justify-center", tone === "up" ? "bg-[#14331f] text-[var(--color-up)]" : tone === "down" ? "bg-[#2a1518] text-[var(--color-down)]" : "bg-[#1e1e24] text-[var(--color-warn)]")}>
                    {tone === "up" ? <ArrowUpRight size={18} /> : tone === "down" ? <ArrowDownRight size={18} /> : <Ban size={16} />}
                  </div>
                  <div>
                    <div className={clsx("text-[20px] font-black leading-none", tone === "up" ? "text-[var(--color-up)]" : tone === "down" ? "text-[var(--color-down)]" : "text-[var(--color-warn)]")}>
                      {complete ? "REPLAY COMPLETE" : label}
                    </div>
                    <div className="text-[11px] text-[var(--color-muted)] mt-1">
                      {current.decision.date} {current.decision.time} · spot {fmt.num(info.spot, 2)} · {current.decision.setup || "no qualified setup"}
                      {current.decision.ai?.enabled && current.decision.confidence_raw != null && current.decision.confidence_raw !== conf && (
                        <span className="text-[var(--color-dim)]"> · AI adjusted {current.decision.confidence_raw} → {conf}</span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  {current.decision.ai?.enabled && (
                    <Chip tone={current.decision.ai.verdict === "CONFIRM" ? "violet" : current.decision.ai.verdict === "WAIT" ? "down" : "warn"}>
                      AI {current.decision.ai.verdict}
                    </Chip>
                  )}
                  {conf != null && <Chip tone={conf >= 80 ? "up" : conf >= 65 ? "warn" : "down"}>CONF {conf}</Chip>}
                </div>
              </div>

              {taken && current.trade ? (
                <div className="mt-3 grid grid-cols-3 gap-2">
                  <Cell label="Contract" value={`${current.trade.strike} ${current.trade.option_type}`} />
                  <Cell label="Entry" value={`₹${fmt.num(current.trade.entry, 2)}`} />
                  <Cell label={active === current ? "Status" : "Result"} value={active === current ? "OPEN" : fmt.inr(current.trade.net_pnl)} tone={active === current ? undefined : Number(current.trade.net_pnl) >= 0 ? "up" : "down"} />
                  <Cell label="Stop" value={`₹${fmt.num(current.trade.sl, 2)}`} />
                  <Cell label="Target" value={`₹${fmt.num(current.trade.tp, 2)}`} />
                  <Cell label="Outcome" value={current.trade.exit_time && closed.includes(current) ? `${current.trade.reason} · ${fmt.inr(current.trade.net_pnl)}` : "pending"} tone={current.trade.exit_time && closed.includes(current) ? (Number(current.trade.net_pnl) >= 0 ? "up" : "down") : undefined} />
                </div>
              ) : (
                <div className="mt-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e]/70 p-2.5 text-[11px] text-[var(--color-muted)] leading-relaxed">
                  {current.decision.skip_reason
                    ? `Signal skipped: ${current.decision.skip_reason.replaceAll("_", " ")}`
                    : current.decision.no_trade_reasons?.[0] || "No qualified setup at this decision point. The engine is waiting for confluence."}
                </div>
              )}

              <div className="flex flex-wrap gap-1.5 mt-3">
                <Chip tone={info.htf_ema === "bullish" ? "up" : info.htf_ema === "bearish" ? "down" : "muted"}>TREND {String(info.htf_ema || info.ema_alignment || "neutral").toUpperCase()}</Chip>
                {tier && <Chip tone={tier === "A" ? "up" : tier === "B" ? "info" : tier === "C" ? "warn" : "down"}>CONFLUENCE {tier}</Chip>}
                {info.sentiment_score != null && <Chip tone={info.sentiment_score > 0.12 ? "up" : info.sentiment_score < -0.12 ? "down" : "muted"}>SENT {info.sentiment_score >= 0 ? "+" : ""}{Number(info.sentiment_score).toFixed(2)}</Chip>}
                <Chip tone="muted">PATTERN {String(info.pattern || "—").slice(0, 20)}</Chip>
                <Chip tone="muted">RSI {fmt.num(info.rsi, 1)}</Chip>
                <Chip tone="muted">ADX {fmt.num(info.adx, 1)}</Chip>
                <Chip tone="muted">PCR {fmt.num(info.pcr, 2)}</Chip>
              </div>

              {(current.trade?.rationale || []).length > 0 && (
                <div className="mt-3 space-y-1">
                  {current.trade.rationale.slice(0, 3).map((r: string, i: number) => (
                    <div key={i} className="text-[11px] text-[var(--color-muted)] leading-snug flex gap-1.5">
                      <span className={clsx("mt-[4px] w-1 h-1 rounded-full shrink-0", i === 0 ? "bg-[var(--color-up)]" : "bg-[var(--color-warn)]")} />
                      {r}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {active && (
              <div className="rounded-xl border border-[#5a3a22]/60 bg-[#1e1e24] p-2.5 flex items-center justify-between">
                <div className="text-[11px] text-[var(--color-muted)]">
                  <b className="text-[var(--color-info)]">OPEN PAPER CALL</b> · {active.trade.strike} {active.trade.option_type} · entry ₹{fmt.num(active.trade.entry, 2)} · SL ₹{fmt.num(active.trade.sl, 2)}
                </div>
                <Chip tone="info">OPEN</Chip>
              </div>
            )}

            {complete && practice?.metrics && (
              <div className="rounded-xl border border-[#245233] bg-[#12251a] p-3">
                <SectionTitle hint="Net result of the replayed sessions. Charges and slippage are included." right={<Chip tone="up">DONE</Chip>}>Replay summary</SectionTitle>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                  <Mini label="Net" value={fmt.inr(practice.metrics.net_pnl)} tone={practice.metrics.net_pnl >= 0 ? "up" : "down"} />
                  <Mini label="Win rate" value={`${practice.metrics.win_rate ?? "—"}%`} />
                  <Mini label="PF" value={String(practice.metrics.profit_factor ?? "—")} />
                  <Mini label="Max DD" value={fmt.inr(practice.metrics.max_drawdown?.amount)} tone="down" />
                </div>
                <div className="mt-2 text-[10.5px] text-[var(--color-dim)] leading-snug">
                  {practice.ai?.requested ? (
                    practice.ai.enabled ? (
                      <span>
                        <b className="text-[var(--color-violet)]">AI audit ON</b> · {practice.ai.provider}/{practice.ai.model} ·
                        {" "}{Object.keys(practice.ai.verdicts || {}).length
                          ? Object.entries(practice.ai.verdicts || {}).map(([k, v]) => `${k}:${v}`).join(" · ")
                          : "0 actionable calls audited"}
                        {" "}· policy {practice.ai.policy || "advisory"} · {practice.constraints?.decision_mode === "hybrid" ? `${practice.constraints?.decision_minutes || 5}m signal + 1m confirmation` : practice.constraints?.decision_mode === "custom" ? `${practice.constraints?.decision_minutes || 5}m custom` : `${practice.constraints?.decision_mode || "5m"} cadence`}
                        {" "}· audits {practice.ai.audits ?? 0}/{practice.ai.max_calls ?? 4}
                        {practice.ai.budget_exhausted ? " (cap reached)" : ""}
                        {practice.ai.errors ? ` · ${practice.ai.errors} error(s)` : ""}
                      </span>
                    ) : (
                      <span className="text-[var(--color-warn)]">
                        AI was requested but unavailable{practice.ai.error ? `: ${practice.ai.error}` : " (no provider/key)"}. Results are deterministic.
                      </span>
                    )
                  ) : (
                    <span>AI audit OFF · deterministic engine only.</span>
                  )}
                </div>
                {previous && (
                  <div className="mt-2 text-[10.5px] text-[var(--color-dim)] flex items-center gap-2 flex-wrap">
                    <span>Previous run: {previous.date || "—"} · {previous.mode === "hybrid" ? "5m+1m" : previous.mode || "5m"} · capital {fmt.inr(previous.capital)} · AI {previous.ai || "off"}{previous.ai === "on" ? ` (${previous.aiPolicy || "advisory"})` : ""} · net {fmt.inr(previous.net)} · {previous.trades} calls</span>
                    <span className={clsx("font-bold", (practice.metrics.net_pnl - previous.net) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                      Δ net {fmt.inr(practice.metrics.net_pnl - previous.net)} · Δ calls {practice.metrics.trades - previous.trades}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="space-y-3">
            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <SectionTitle hint="Calls the paper broker actually filled. Click any row for its full decision trace." right={<span className="text-[10.5px] text-[var(--color-dim)]">{calls.length} calls</span>}>Calls taken</SectionTitle>
              <div className="space-y-1 max-h-[220px] overflow-y-auto">
                {[...calls].reverse().slice(0, 8).map((r) => {
                  const isClosed = closed.includes(r);
                  return (
                    <button
                      key={r.key}
                      onClick={() => setTraceRow(r)}
                      className="w-full flex items-center justify-between rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5 text-[10.5px] hover:border-[#7a3a1f] hover:bg-[#1e1e24]"
                      title="Open the full decision trace"
                    >
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className={clsx("font-bold", r.trade.option_type === "CE" ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{r.trade.option_type === "CE" ? "CALL" : "PUT"}</span>
                        <span className="num text-[var(--color-muted)]">{r.trade.strike}</span>
                        <span className="text-[var(--color-dim)] truncate">{r.trade.date.slice(5)} {r.trade.entry_time}</span>
                      </div>
                      <span className={clsx("num font-bold", !isClosed ? "text-[var(--color-info)]" : Number(r.trade.net_pnl) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                        {isClosed ? fmt.inr(r.trade.net_pnl) : "OPEN"}
                      </span>
                    </button>
                  );
                })}
                {!calls.length && <div className="text-[11px] text-[var(--color-dim)] py-2">No calls taken yet.</div>}
              </div>
              {!!calls.length && <div className="text-[10.5px] text-[var(--color-dim)] mt-1">Click any call to inspect every factor behind it.</div>}
            </div>

            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <SectionTitle hint="Every decision in the replay, including WAIT rows. Click a row to inspect it." right={<span className="text-[10.5px] text-[var(--color-dim)]">last decisions</span>}>Decision tape</SectionTitle>
              <div className="space-y-0.5 max-h-[260px] overflow-y-auto">
                {revealed.slice(-9).reverse().map((r) => {
                  const a = r.decision.action || "NO_TRADE";
                  const isClosed = r.trade && closed.includes(r);
                  return (
                    <button key={r.key} onClick={() => setTraceRow(r)} className={clsx("w-full flex items-center justify-between rounded px-1.5 py-1 text-[10.5px] hover:border hover:border-[#7a3a1f]", r.trade ? "bg-[#1e1e24]" : "bg-[#0b0b0e]")}>
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-[var(--color-dim)] num">{r.decision.time}</span>
                        <span className={clsx("font-bold", a === "BUY_CE" ? "text-[var(--color-up)]" : a === "BUY_PE" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                          {a === "BUY_CE" ? "CALL" : a === "BUY_PE" ? "PUT" : "WAIT"}
                        </span>
                        <span className="text-[var(--color-dim)] truncate">{r.decision.setup || r.decision.skip_reason?.replaceAll("_", " ") || "—"}</span>
                      </div>
                      <span className={clsx("num", r.trade && isClosed ? (Number(r.trade.net_pnl) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]") : "text-[var(--color-dim)]")}>
                        {r.decision.confidence ?? "—"}{r.trade && isClosed ? ` · ${fmt.inr(r.trade.net_pnl)}` : ""}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
              <SectionTitle right={<button className="text-[10.5px] text-[var(--color-info)] hover:underline" onClick={() => setTraceRow(current)}>full trace</button>}>Current analysis</SectionTitle>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px]">
                <Row k="Spot" v={fmt.num(info.spot, 2)} />
                <Row k="VIX" v={fmt.num(info.vix, 2)} />
                <Row k="PCR" v={fmt.num(info.pcr, 2)} />
                <Row k="Max pain" v={fmt.num(info.max_pain, 0)} />
                <Row k="ADX" v={fmt.num(info.adx, 1)} />
                <Row k="RSI" v={fmt.num(info.rsi, 1)} />
                <Row k="Pattern" v={String(info.pattern || "—").slice(0, 22)} />
                <Row k="Sentiment" v={info.sentiment_label || "—"} />
                <Row k="15m trend" v={info.htf_ema || "—"} />
                <Row k="Confluence" v={tier ? `${tier} · ${current.decision.confluence?.passed}/${current.decision.confluence?.total}` : "—"} />
                <Row k="AI (decision)" v={current.decision.ai ? `${current.decision.ai.verdict}${current.decision.ai.confidence_adjustment ? ` (${current.decision.ai.confidence_adjustment > 0 ? "+" : ""}${current.decision.ai.confidence_adjustment})` : ""}` : (practice?.ai?.requested ? "not audited" : "off")} />
                <Row k="1m confirmation" v={current.decision.confirmation ? `${current.decision.confirmation.time} · ${current.decision.confirmation.passed ? "passed" : "failed"}` : "—"} />
              </div>
            </div>
          </div>
        </div>
      )}

      {traceRow && <TraceModal row={traceRow} onClose={() => setTraceRow(null)} />}
    </div>
  );
}

function Field({ label, children, tip }: { label: string; children: React.ReactNode; tip?: string }) {
  return <label className="block"><span className="label flex items-center gap-1">{label}{tip && <Hint text={tip} />}</span>{children}</label>;
}

function Mini({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[13px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
    </div>
  );
}

function Cell({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="rounded-md bg-[#0b0b0e]/80 border border-[var(--color-line)] p-1.5">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[11.5px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex items-center justify-between border-b border-[var(--color-line)]/50 pb-0.5"><span className="text-[var(--color-dim)]">{k}</span><span className="num text-[var(--color-muted)]">{v}</span></div>;
}

function TraceModal({ row, onClose }: { row: Row; onClose: () => void }) {
  const d = row.decision || {};
  const t = row.trade;
  const ctx = d.context || {};
  const info = d.info || {};
  const ai = d.ai;
  const checks = ctx.checks || [];
  const action = d.action || "NO_TRADE";
  const why = (t?.rationale || d.rationale || []) as string[];
  const noTrade = (d.no_trade_reasons || []) as string[];
  return (
    <div className="fixed inset-0 z-[120] flex items-start justify-center bg-black/75 backdrop-blur-sm p-3 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="w-full max-w-[980px] rounded-xl border border-[var(--color-line2)] bg-[#111114] shadow-2xl">
        <div className="flex items-start justify-between gap-3 px-4 py-3 border-b border-[var(--color-line)]">
          <div>
            <div className="text-[10.5px] uppercase tracking-[0.16em] text-[var(--color-dim)]">Decision trace</div>
            <div className="text-[17px] font-black mt-0.5">
              {action === "BUY_CE" ? "BUY CALL" : action === "BUY_PE" ? "BUY PUT" : "WAIT"} · {d.date} {d.time}
            </div>
            <div className="text-[11px] text-[var(--color-muted)] mt-0.5">
              {d.setup || "No qualified setup"}{d.setup_id ? ` · ${d.setup_id}` : ""}
            </div>
          </div>
          <button className="btn btn-ghost !p-1.5" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="p-4 grid grid-cols-1 lg:grid-cols-2 gap-3 max-h-[calc(100vh-180px)] overflow-y-auto">
          <div className="space-y-3">
            <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <SectionTitle right={<Chip tone={d.taken ? "up" : "muted"}>{d.taken ? "TAKEN" : "NOT TAKEN"}</Chip>}>Execution</SectionTitle>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                <TraceRow k="Contract" v={t ? `${t.strike} ${t.option_type}` : d.contract || "—"} />
                <TraceRow k="Confidence" v={`${d.confidence_raw ?? "—"} → ${d.confidence ?? "—"}`} />
                <TraceRow k="Entry" v={t ? `₹${fmt.num(t.entry, 2)}` : d.reference_price ? `₹${fmt.num(d.reference_price, 2)}` : "—"} />
                <TraceRow k="Stop" v={t ? `₹${fmt.num(t.sl, 2)}` : "—"} />
                <TraceRow k="Target" v={t ? `₹${fmt.num(t.tp, 2)}` : "—"} />
                <TraceRow k="Qty / lots" v={t ? `${t.qty} / ${t.lots}` : "—"} />
                <TraceRow k="Exit" v={t ? `${t.exit_time} · ₹${fmt.num(t.exit, 2)}` : "—"} />
                <TraceRow k="Net / R" v={t ? `${fmt.inr(t.net_pnl)} / ${t.r_multiple}R` : "—"} />
                <TraceRow k="MFE / MAE" v={t ? `${t.mfe_pct}% / ${t.mae_pct}%` : "—"} />
                <TraceRow k="Result" v={t ? t.reason : d.skip_reason || "—"} />
              </div>
            </div>

            <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <SectionTitle>Why</SectionTitle>
              {why.length ? why.map((x, i) => (
                <div key={i} className="text-[11px] text-[var(--color-muted)] leading-snug mb-1">· {x}</div>
              )) : <div className="text-[11px] text-[var(--color-dim)]">No bullish/Bearish rationale.</div>}
              {!!noTrade.length && (
                <div className="mt-2 text-[10.5px] text-[var(--color-warn)]">
                  <b>Skip / wait reasons:</b> {noTrade.join(" · ")}
                </div>
              )}
              {d.skip_reason && <div className="mt-2 text-[10.5px] text-[var(--color-warn)]"><b>Skip:</b> {d.skip_reason.replaceAll("_", " ")}</div>}
            </div>

            <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <SectionTitle right={<Chip tone={ctx.tier === "A" ? "up" : ctx.tier === "B" ? "info" : ctx.tier === "C" ? "warn" : "down"}>{ctx.tier || "—"} · {ctx.passed ?? "—"}/{ctx.total ?? "—"}</Chip>}>Confluence checks</SectionTitle>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1">
                {checks.map((c: any, i: number) => (
                  <div key={i} className={clsx("flex items-start gap-1.5 text-[10.5px]", c.ok ? "text-[var(--color-muted)]" : "text-[var(--color-down)]")} title={c.detail}>
                    <span className="mt-0.5">{c.ok ? "✓" : "✕"}</span>
                    <span><b className="capitalize">{String(c.name).replaceAll("_", " ")}</b> · {c.detail}</span>
                  </div>
                ))}
                {!checks.length && <div className="text-[10.5px] text-[var(--color-dim)]">No stored checks for this decision.</div>}
              </div>
            </div>
          </div>

          <div className="space-y-3">
            <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <SectionTitle>Market context at decision</SectionTitle>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                <TraceRow k="Spot" v={fmt.num(info.spot, 2)} />
                <TraceRow k="VIX" v={fmt.num(info.vix, 2)} />
                <TraceRow k="PCR" v={fmt.num(info.pcr, 2)} />
                <TraceRow k="Max pain" v={fmt.num(info.max_pain, 0)} />
                <TraceRow k="ADX" v={fmt.num(info.adx, 1)} />
                <TraceRow k="RSI" v={fmt.num(info.rsi, 1)} />
                <TraceRow k="Pattern" v={info.pattern || "—"} />
                <TraceRow k="Sentiment" v={`${info.sentiment_label || "—"} ${info.sentiment_score != null ? `(${Number(info.sentiment_score).toFixed(2)})` : ""}`} />
                <TraceRow k="15m trend" v={info.htf_ema || "—"} />
                <TraceRow k="Anchor" v={info.anchor ? `₹${fmt.num(info.anchor, 2)}` : "—"} />
                <TraceRow k="Support wall" v={fmt.num(info.support_wall, 0)} />
                <TraceRow k="Resistance wall" v={fmt.num(info.resistance_wall, 0)} />
              </div>
            </div>

            <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <SectionTitle right={ai?.enabled ? <Chip tone="violet">AI</Chip> : undefined}>AI audit</SectionTitle>
              {ai ? (
                <div className="space-y-1 text-[11px] text-[var(--color-muted)]">
                  <TraceRow k="Verdict" v={ai.verdict || "—"} />
                  <TraceRow k="Adjustment" v={String(ai.confidence_adjustment ?? 0)} />
                  <TraceRow k="Grounded" v={ai.grounded ? "yes" : "no"} />
                  <TraceRow k="Nodes" v={`${ai.nodes_ok ?? 0}/${ai.nodes_total ?? 0}`} />
                  {ai.key_risk && <div><b className="text-[var(--color-warn)]">Key risk:</b> {ai.key_risk}</div>}
                  {ai.error && <div className="text-[var(--color-warn)]">{ai.error}</div>}
                  {ai.skipped_budget && <div className="text-[var(--color-warn)]">AI audit cap reached; remaining calls stayed deterministic.</div>}
                </div>
              ) : <div className="text-[10.5px] text-[var(--color-dim)]">AI was off for this run.</div>}
            </div>

            {d.confirmation && (
              <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-3">
                <SectionTitle right={<Chip tone={d.confirmation.passed ? "up" : "down"}>{d.confirmation.passed ? "PASSED" : "FAILED"}</Chip>}>1m confirmation</SectionTitle>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <TraceRow k="Time" v={d.confirmation.time || "—"} />
                  <TraceRow k="Close" v={fmt.num(d.confirmation.close, 2)} />
                  <TraceRow k="Direction" v={d.confirmation.direction_ok ? "ok" : "against"} />
                  <TraceRow k="Location" v={d.confirmation.location_ok ? "ok" : "weak"} />
                  <TraceRow k="Micro" v={d.confirmation.micro || "—"} />
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function TraceRow({ k, v }: { k: string; v: string }) {
  return <div className="flex items-center justify-between border-b border-[var(--color-line)]/50 pb-0.5 gap-2"><span className="text-[var(--color-dim)]">{k}</span><span className="num text-right">{v}</span></div>;
}
