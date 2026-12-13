"use client";

import { useEffect, useState } from "react";
import { Bot, CalendarDays, Wallet } from "lucide-react";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Stat, Tip } from "./ui/Bits";

export default function PaperSessionCard() {
  const {
    paperSession, paperSessions, settings, daily, snapshot,
    startPaperSession, configurePaperSession, fetchPaperSession,
  } = useStore();
  const [walletMode, setWalletMode] = useState<"continue" | "new">("continue");
  const [startingCash, setStartingCash] = useState(100000);
  const [scanSeconds, setScanSeconds] = useState(60);
  const [feedSeconds, setFeedSeconds] = useState(300);
  const [autoAi, setAutoAi] = useState(false);

  // The 6-second /api/state poll returns a fresh settings object every time.
  // Depend on the saved primitive values, not the object identity, or the form
  // would reset the amount being typed back to the saved wallet.
  const savedWalletMode = settings?.paper?.wallet_mode;
  const savedCash = Number(settings?.paper?.starting_cash || 100000);
  const savedScanSeconds = Number(settings?.paper?.autonomous_scan_seconds || 60);
  const savedFeedSeconds = Number(settings?.paper?.feed_log_seconds || 300);
  const savedAutoAi = !!settings?.paper?.autonomous_use_ai;

  useEffect(() => {
    setWalletMode(savedWalletMode === "new" ? "new" : "continue");
    setStartingCash(savedCash);
    setScanSeconds(savedScanSeconds);
    setFeedSeconds(savedFeedSeconds);
    setAutoAi(savedAutoAi);
  }, [savedWalletMode, savedCash, savedScanSeconds, savedFeedSeconds, savedAutoAi]);

  useEffect(() => { fetchPaperSession(); }, [fetchPaperSession]);

  const s: any = paperSession;
  const auto = (settings?.paper?.mode || "manual") === "autonomous";
  const marketOpen = !!snapshot?.session?.market_open;
  const tradingDay = snapshot?.session?.is_trading_day !== false;
  const istDate = snapshot?.session?.ist_date as string | undefined;
  const isTodaySession = !!s && !!istDate && s.date === istDate;
  const todayTrades = Number(s?.today_trades ?? s?.trades ?? 0);
  const started = isTodaySession && (todayTrades > 0 || Number(s?.open_positions || 0) > 0);
  const dayPnl = isTodaySession ? Number(s?.day_pnl ?? s?.current_realized ?? s?.realized_pnl ?? 0) : 0;
  const realized = isTodaySession ? Number(s?.current_realized ?? s?.realized_pnl ?? 0) : 0;
  const displayTrades = isTodaySession ? todayTrades : 0;
  const displayOpen = isTodaySession ? Number(s?.open_positions ?? 0) : 0;

  async function applyWallet() {
    if (started) {
      await configurePaperSession({ wallet_mode: walletMode, starting_cash: startingCash });
    } else {
      await startPaperSession(walletMode, startingCash);
    }
  }

  async function saveAutoControls() {
    await configurePaperSession({
      autonomous_scan_seconds: Math.max(15, Math.min(300, Number(scanSeconds) || 60)),
      autonomous_use_ai: autoAi,
      feed_log_seconds: Math.max(60, Math.min(1800, Number(feedSeconds) || 300)),
    });
  }

  return (
    <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 space-y-3">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-2">
            <CalendarDays size={14} className="text-[var(--color-orange)]" />
            <span className="text-[12px] font-semibold tracking-wide">PAPER SESSION</span>
            <Chip tone={s?.status === "open" ? "up" : "muted"}>{s?.status || "not started"}</Chip>
            {s && !isTodaySession && <Chip tone="muted">LAST SESSION</Chip>}
            {!marketOpen && (
              <Chip tone="warn">
                {String(snapshot?.session?.label || (auto ? "waiting for open" : "pre-market")).toUpperCase()}
              </Chip>
            )}
            {daily?.locked && <Chip tone="down">DAY LOCKED</Chip>}
          </div>
          <div className="text-[10.5px] text-[var(--color-dim)] mt-1">
            {s?.date || "No session yet"} · {auto ? "Autonomous paper" : "Manual paper"}
            {s?.logs_dir ? <span className="num"> · logs: {s.logs_dir}</span> : null}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <Stat label="Starting wallet" value={fmt.inr(s?.starting_cash)} />
        <Stat label="Current equity" value={fmt.inr(s?.current_equity ?? s?.ending_equity)} accent="text-[var(--color-up)]" />
        <Stat label="Day P&L" value={fmt.inr(dayPnl)} accent={dayPnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]"} sub={`realized ${fmt.inr(realized)}`} />
        <Stat label="Trades today" value={String(displayTrades)} sub={`open ${displayOpen}`} />
      </div>

      <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5 space-y-2">
        <div className="flex items-center gap-2 text-[10.5px] text-[var(--color-muted)]">
          <Wallet size={12} className="text-[var(--color-gold)]" />
          <span className="font-semibold">Wallet</span>
          <span className="text-[var(--color-dim)]">{started ? "Today is already trading — this applies to the next session." : "Set this before the first trade of the day."}</span>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <select className="select !w-auto !py-1.5 !text-[10.5px]" value={walletMode} onChange={(e) => setWalletMode(e.target.value as any)}>
            <option value="continue">Continue previous wallet</option>
            <option value="new">Start with new fund</option>
          </select>
          <input
            className="input num !w-[130px] !py-1.5 !text-[10.5px]"
            type="number"
            min={1000}
            step={1000}
            disabled={walletMode === "continue"}
            value={startingCash}
            onChange={(e) => setStartingCash(Number(e.target.value))}
            title="New paper wallet amount."
          />
          {walletMode === "new" && (
            <div className="flex items-center gap-1">
              {[20000, 50000, 100000, 200000].map((v) => (
                <button key={v} className="btn btn-ghost !px-1.5 !py-1 !text-[9.5px]" onClick={() => setStartingCash(v)}>
                  {v >= 100000 ? `₹${v / 100000}L` : `₹${v / 1000}k`}
                </button>
              ))}
            </div>
          )}
          <button className="btn btn-primary !py-1.5 !text-[10.5px]" onClick={applyWallet}>
            {started ? "Save for next session" : tradingDay ? "Apply today's wallet" : "Save for next trading session"}
          </button>
          <Tip text="Reload the session and wallet from the broker."><button className="btn btn-ghost !py-1.5 !text-[10.5px]" onClick={fetchPaperSession}>Refresh</button></Tip>
        </div>
        <div className="text-[9.5px] text-[var(--color-dim)]">
          Continue uses the previous session’s ending equity. New fund resets the wallet without deleting trade history.
        </div>
      </div>

      {auto && (
        <div className="rounded-lg border border-[#5a3a22] bg-[#1a1712] p-2.5 space-y-2">
          <div className="flex items-center gap-2 text-[10.5px] text-[var(--color-muted)]">
            <Bot size={12} className="text-[var(--color-orange)]" />
            <span className="font-semibold">Autonomous controls</span>
            <span className="text-[var(--color-dim)]">Paper orders only. Stops and targets are managed by the monitor.</span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <label className="flex items-center gap-1.5 text-[10px] text-[var(--color-muted)]">
              Scan every
              <input className="input num !w-[62px] !py-1 !text-[10px]" type="number" min={15} max={300} step={5} value={scanSeconds} onChange={(e) => setScanSeconds(Number(e.target.value))} />
              sec
            </label>
            <label className="flex items-center gap-1.5 text-[10px] text-[var(--color-muted)]">
              Feed snapshot every
              <input className="input num !w-[62px] !py-1 !text-[10px]" type="number" min={1} max={30} step={1} value={Math.round(feedSeconds / 60)} onChange={(e) => setFeedSeconds(Math.max(1, Math.min(30, Number(e.target.value) || 5)) * 60)} />
              min
            </label>
            <label className="flex items-center gap-1.5 text-[10px] text-[var(--color-muted)]">
              <input type="checkbox" checked={autoAi} onChange={(e) => setAutoAi(e.target.checked)} className="accent-[#ff6b2c]" />
              AI audit in auto
            </label>
            <button className="btn !py-1 !text-[9.5px]" onClick={saveAutoControls}>Save auto controls</button>
          </div>
        </div>
      )}

      {!!paperSessions?.length && (
        <div>
          <div className="label mb-1">Session history</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-1">
            {paperSessions.slice(0, 6).map((x: any) => {
              const live = !!istDate && x.date === istDate;
              const eq = live ? (s?.current_equity ?? x.ending_equity ?? x.starting_cash) : (x.ending_equity ?? x.starting_cash);
              const tr = live ? (s?.today_trades ?? x.trades ?? 0) : (x.trades ?? 0);
              return (
                <div key={x.date} className="flex items-center justify-between rounded-md border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5 text-[9.5px]">
                  <span className="num text-[var(--color-muted)]">{x.date}{live ? " •" : ""}</span>
                  <span className="text-[var(--color-dim)]">{live ? "TODAY" : x.mode === "autonomous" ? "AUTO" : "MANUAL"}</span>
                  <span className="num">{fmt.inr(eq)}</span>
                  <span className="num text-[var(--color-dim)]">{tr} trades</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
