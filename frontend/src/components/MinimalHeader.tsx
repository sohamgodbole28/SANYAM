"use client";

import { History, Lock, RefreshCw, Settings, Sparkles, Wallet } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Dot, Tip } from "./ui/Bits";
import PaperModeToggle from "./PaperModeToggle";

export default function MinimalHeader() {
  const {
    snapshot, view, setView, setSettingsOpen, scan, scanning,
    daily, settings, lockDay, resetDaily, setFastScan,
  } = useStore();
  const spot = snapshot?.spot;
  const up = (spot?.change || 0) >= 0;
  const risk = snapshot?.event_risk;
  const deep: any = settings?.ai?.deep;
  const aiOn = !!settings?.ai?.enabled && (
    deep?.provider === "mock" || deep?.provider === "ollama" ||
    !!(deep?.has_key || (deep?.api_key && deep.api_key !== ""))
  );
  const marketOpen = !!snapshot?.session?.market_open;
  const sessionPhase = String(snapshot?.session?.phase || "");
  const preOpen = !marketOpen && (
    sessionPhase.startsWith("pre_open")
    || /pre[- ]?open/i.test(String(snapshot?.session?.label || ""))
  );
  const feed = snapshot?.meta?.feed_health;
  const feedV3: any = (snapshot?.meta as any)?.feed_v3;
  const fastScan = settings?.risk?.decision_trigger === "instant";
  const scanSeconds = Number(settings?.risk?.decision_scan_seconds || 5);

  const tabs = [
    { id: "signals", label: "Signals", icon: <Sparkles size={11} />, tip: "Today's call and the Nifty chart." },
    { id: "replay", label: "Replay", icon: <History size={11} />, tip: "Replay a past session decision by decision." },
    { id: "paper", label: "Paper", icon: <Wallet size={11} />, tip: "Paper account, backtests, validation and data." },
  ] as const;

  return (
    <header className="relative z-50 shrink-0 border-b border-[var(--color-line)] bg-[#08080a]/95 backdrop-blur">
      <div className="flex items-center gap-3 px-3 py-2.5 flex-wrap">
        <Tip text="Sanyam (संयम) means restraint. A Nifty options terminal built around discipline, clear calls and paper-first execution." side="bottom">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-lg border border-[#5a3a22] bg-[#17171b] flex items-center justify-center shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
              <svg viewBox="0 0 32 32" className="w-5 h-5" aria-hidden>
                <circle cx="16" cy="16" r="10" fill="none" stroke="#ff6b2c" strokeWidth="1.2" opacity="0.95" />
                <path d="M16 3v26M3 16h26" stroke="#ff6b2c" strokeWidth="0.7" opacity="0.3" />
                <circle cx="16" cy="16" r="1.7" fill="#ff6b2c" />
              </svg>
            </div>
            <div className="leading-none">
              <div className="flex items-baseline gap-2">
                <span className="brand-word text-[19px] text-[var(--color-fg)]">SANYAM</span>
                <span className="text-[9px] font-semibold tracking-[0.14em] px-1.5 py-0.5 rounded border border-[#ff6b2c]/50 text-[#ff6b2c] bg-[#ff6b2c]/10">EXPERIMENTAL</span>
                <span className="hidden sm:inline text-[11px] text-[var(--color-gold)]/80">संयम</span>
              </div>
              <div className="hidden sm:block text-[10.5px] text-[var(--color-dim)] tracking-[0.24em] mt-1.5">NIFTY OPTIONS TERMINAL · LAB</div>
            </div>
          </div>
        </Tip>

        <div className="h-8 w-px bg-[var(--color-line)] hidden sm:block" />

        <div className="flex items-baseline gap-2">
          <span className="num text-[23px] font-semibold tracking-tight">{fmt.num(spot?.price, 2)}</span>
          <span className={clsx("num text-[12px] font-medium", up ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
            {up ? "+" : ""}{fmt.num(spot?.change, 2)} <span className="opacity-70">({up ? "+" : ""}{fmt.num(spot?.change_pct, 2)}%)</span>
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <Tip
            side="bottom"
            text={
              marketOpen
                ? "The NSE cash market is open."
                : preOpen
                  ? "The NSE pre-open window is active (09:00–09:15). Regular entries and the first 5-minute candle start at 09:15."
                  : "The market is closed. Signals remain visible, but new live entries are suppressed."
            }
          >
            <Chip tone={marketOpen ? "up" : preOpen ? "warn" : "muted"}>
              <Dot tone={marketOpen ? "up" : preOpen ? "warn" : "muted"} pulse={marketOpen} />
              {marketOpen ? "OPEN" : preOpen ? "PRE-OPEN" : "CLOSED"}
            </Chip>
          </Tip>
          <div className="hidden md:flex items-center gap-1.5">
            <Tip side="bottom" text={feed?.reason || (snapshot?.meta?.source === "upstox" ? "Primary feed: Upstox." : "Feed source shown on the chart.")}>
              <Chip tone={(!feed?.ok && !snapshot?.meta?.simulated) || snapshot?.meta?.stale ? "down" : snapshot?.meta?.simulated ? "warn" : "info"}>
                {snapshot?.meta?.stale ? "STALE" : !feed?.ok && !snapshot?.meta?.simulated ? "DELAYED" : snapshot?.meta?.simulated ? "SIM" : "UPSTOX"}
              </Chip>
            </Tip>
            <Tip
              side="bottom"
              text={fastScan
                ? `Fast scan is ON: the backend re-checks the feed every ${scanSeconds}s. It is not an intrabar engine; setups still form on completed candles. Click to switch to candle close.`
                : "Fast scan is OFF: decisions use the candle-close cadence. Click to enable the fast feed check."}
            >
              <button type="button" onClick={() => setFastScan(!fastScan)} className="cursor-pointer" aria-label="Toggle fast scan">
                <Chip tone={fastScan ? "warn" : "muted"}>{fastScan ? `${scanSeconds}S SCAN` : "CANDLE CLOSE"}</Chip>
              </button>
            </Tip>
            {feedV3 && (
              <Tip
                side="bottom"
                text={feedV3.connected
                  ? `Upstox Market Data Feed V3 connected · ${feedV3.subscribed || 0} instruments · ${feedV3.options || 0} options · last tick ${feedV3.last_tick_age_s ?? "—"}s ago`
                  : `Feed V3 is not connected${feedV3.last_error ? `: ${feedV3.last_error}` : ""}. REST snapshots are still in use.`}
              >
                <Chip tone={feedV3.connected ? "up" : "warn"}>
                  <Dot tone={feedV3.connected ? "up" : "warn"} pulse={!!feedV3.connected} />
                  {feedV3.connected ? "FEED V3" : "REST"}
                </Chip>
              </Tip>
            )}
            {risk && (
              <Tip side="bottom" text={`Event risk is ${risk.level}. RED blocks new entries; AMBER asks for extra care.`}>
                <Chip tone={risk.level === "RED" ? "down" : risk.level === "AMBER" ? "warn" : "up"}>EVENT {risk.level}</Chip>
              </Tip>
            )}
            <Tip side="bottom" text={aiOn ? `AI audit is available (${deep?.model || "configured model"}). It can confirm, downgrade or veto — never invent prices.` : "AI audit is off. The deterministic engine remains fully authoritative."}>
              <Chip tone={aiOn ? "violet" : "muted"}><Sparkles size={8} /> {aiOn ? "AI" : "NO AI"}</Chip>
            </Tip>
          </div>
        </div>

        <div className="flex-1" />

        <nav className="flex items-center gap-0.5">
          {tabs.map((t) => (
            <Tip key={t.id} text={t.tip} side="bottom">
              <button
                onClick={() => setView(t.id)}
                className={clsx(
                  "flex items-center gap-1.5 rounded-md px-3 py-2 text-[12px] font-medium border-b-2 transition-colors",
                  view === t.id
                    ? "text-[var(--color-fg)] border-[var(--color-gold)]"
                    : "text-[var(--color-muted)] border-transparent hover:text-[var(--color-fg)] hover:bg-[#17171b]",
                )}
              >
                {t.icon}{t.label}
              </button>
            </Tip>
          ))}
        </nav>

        <div className="h-8 w-px bg-[var(--color-line)] hidden sm:block" />

        {view !== "paper" && <PaperModeToggle compact />}

        {daily?.locked ? (
          <Tip text={daily.reason_label || "Trading is locked for today."} side="bottom">
            <button className="btn !px-3 !py-2 !text-[11px] !text-[var(--color-up)]" onClick={resetDaily}>
              <RefreshCw size={11} /> Resume day
            </button>
          </Tip>
        ) : (
          <Tip text="Manual kill switch: block new entries for the rest of today. Existing positions keep their stop and target." side="bottom">
            <button className="btn !px-3 !py-2 !text-[11px]" onClick={lockDay}>
              <Lock size={11} /> Stop for today
            </button>
          </Tip>
        )}
        <Tip text="Run a fresh scan with the current settings. AI is used only when enabled." side="bottom">
          <button className="btn !px-3 !py-2 !text-[11px]" onClick={() => scan(true)} disabled={scanning}>
            <RefreshCw size={11} className={scanning ? "animate-spin" : ""} /> {scanning ? "Reading" : "Refresh"}
          </button>
        </Tip>
        <Tip text="Strategy, risk, AI, data feed, simulator and alerts." side="bottom">
          <button className="btn !px-2.5 !py-2" onClick={() => setSettingsOpen(true)} aria-label="Settings">
            <Settings size={14} />
          </button>
        </Tip>
      </div>

      {daily?.locked && (
        <div className="px-4 py-2 text-[11px] text-[var(--color-down)] bg-[#2a1416] border-t border-[#5a2a2e] flex flex-wrap items-center gap-x-3 gap-y-0.5">
          <span>{daily.reason_label || "Trading is locked for today."} New paper calls are blocked.</span>
          <span className="text-[var(--color-dim)] num">
            {daily.trades_today ?? 0}/{daily.max_trades_per_day || "—"} trades · {daily.consecutive_losses ?? 0}/{daily.max_consecutive_losses || "—"} loss streak
          </span>
        </div>
      )}
    </header>
  );
}
