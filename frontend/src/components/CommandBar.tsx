"use client";

import { useEffect, useState } from "react";
import {
  Activity, BellRing, ChevronDown, Clock3, Radio, ScanLine, Settings2, ShieldCheck, Wifi, WifiOff, Zap,
} from "lucide-react";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Dot, Segmented, Spinner, Stat } from "./ui/Bits";
import clsx from "clsx";

function SessionClock() {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    setNow(new Date());
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  if (!now) return <span className="num text-[13px] text-[var(--color-muted)]">--:--:--</span>;
  return (
    <span className="num text-[13px] text-[var(--color-fg)]">
      {now.toLocaleTimeString("en-IN", { hour12: false, timeZone: "Asia/Kolkata" })}
      <span className="text-[10.5px] text-[var(--color-dim)] ml-1">IST</span>
    </span>
  );
}

export default function CommandBar() {
  const { snapshot, daily, scanning, scan, autoScan, setAutoScan, setSettingsOpen, settings,
    scenario, setScenario, latestSignal, setMode, setRiskOpen } = useStore();
  const [modeOpen, setModeOpen] = useState(false);
  const spot = snapshot?.spot;
  const vix = snapshot?.vix;
  const chain = snapshot?.option_chain;
  const feed = snapshot?.meta.feed_health;
  const risk = snapshot?.event_risk;
  const session = snapshot?.session;
  const sim = snapshot?.meta.simulated;
  const up = (spot?.change ?? 0) >= 0;

  const riskTone = risk?.level === "RED" ? "down" : risk?.level === "AMBER" ? "warn" : "up";
  const feedTone = feed?.ok ? (sim ? "warn" : "up") : "down";
  const sessionTone = session?.phase === "opening_range" ? "warn" : session?.market_open ? "up" : "muted";

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--color-line)] bg-[#08080a]/95 backdrop-blur">
      <div className="flex items-center gap-3 px-3 py-2 min-h-[58px] flex-wrap xl:flex-nowrap">
        <div className="flex items-center gap-2 pr-3 border-r border-[var(--color-line)]">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#22c55e] to-[#166534] flex items-center justify-center shadow-[0_0_24px_-6px_#22c55e99]">
            <Activity size={18} className="text-[#0a0a0a]" strokeWidth={2.6} />
          </div>
          <div className="leading-none">
            <div className="text-[14px] font-bold tracking-[0.12em]">NIFTY<span className="text-[var(--color-up)]">SIGNAL</span></div>
            <div className="text-[10.5px] text-[var(--color-dim)] tracking-[0.14em] mt-1">OPTIONS CO-PILOT · NO AUTO-EXECUTION</div>
          </div>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <Stat label="NIFTY 50" value={fmt.num(spot?.price, 2)} accent={up ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}
            sub={<span className={up ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>{fmt.pct(spot?.change_pct)} · {fmt.num(spot?.change, 0)}</span>} />
          <Stat label="FUTURES" value={fmt.num(snapshot?.futures.price, 2)} sub={`Basis ${fmt.num(snapshot?.futures.basis, 1)}`} />
          <Stat label="INDIA VIX" value={fmt.num(vix?.level, 2)} accent={(vix?.change_pct ?? 0) > 0 ? "text-[var(--color-warn)]" : "text-[var(--color-up)]"}
            sub={<span className={(vix?.change_pct ?? 0) > 0 ? "text-[var(--color-warn)]" : "text-[var(--color-up)]"}>{fmt.pct(vix?.change_pct)} · {vix?.regime?.regime?.replaceAll("_", " ")}</span>} />
          <Stat label="PCR" value={fmt.num(chain?.pcr, 3)} sub={`Δ ${chain?.pcr_change != null ? fmt.num(chain.pcr_change, 3) : "—"}`} accent={(chain?.pcr ?? 1) >= 1.1 ? "text-[var(--color-up)]" : (chain?.pcr ?? 1) <= 0.9 ? "text-[var(--color-down)]" : undefined} />
          <Stat label="MAX PAIN" value={fmt.num(chain?.max_pain, 0)} sub={chain?.expiry ? `Exp ${String(chain.expiry).slice(5)}` : "—"} />
        </div>

        <div className="flex-1" />

        <div className="flex items-center gap-2 flex-wrap">
          {sim && (
            <div className="flex items-center gap-1">
              <Chip tone="warn" className="gap-1"><Radio size={10} /> SIM</Chip>
              <select
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
                className="select !w-auto !py-1 !text-[11px] !px-1.5"
                title="Deterministic demo scenario"
              >
                <option value="auto">Auto</option>
                <option value="trend">Trend day</option>
                <option value="range">Range chop</option>
                <option value="rejection">R2 rejection</option>
              </select>
            </div>
          )}
          <Chip tone={feedTone} title={feed?.reason}>
            {feed?.ok ? <Wifi size={10} /> : <WifiOff size={10} />} {feed?.feed_label || "FEED"}
          </Chip>
          <Chip tone={riskTone} title={(risk?.reasons || []).join(" · ")}><ShieldCheck size={10} /> {risk?.level || "—"} EVENT</Chip>
          <div className="flex items-center gap-1.5 rounded-md border border-[var(--color-line)] bg-[#17171b] px-2 py-1">
            <Dot tone={sessionTone as any} pulse={!!session?.market_open} />
            <span className="text-[11px] font-semibold text-[var(--color-muted)]">{session?.label || "—"}</span>
            <span className="text-[10.5px] text-[var(--color-dim)] num">{session?.ist_time?.slice(0, 5)}</span>
          </div>
          <SessionClock />
        </div>

        <div className="h-7 w-px bg-[var(--color-line)] hidden xl:block" />

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => scan(true)}
            disabled={scanning}
            className={clsx("btn btn-primary relative overflow-hidden min-w-[92px]", scanning && "scan-running")}
            title="Run snapshot → quant state machine → OI → AI audit"
          >
            {scanning ? <><Spinner size={13} /> SCANNING</> : <><ScanLine size={14} /> SCAN NOW</>}
          </button>

          <div className="flex items-center gap-1 rounded-md border border-[var(--color-line)] bg-[#17171b] px-1.5 py-1" title="Auto-scan cadence">
            <Zap size={11} className={autoScan === "off" ? "text-[var(--color-dim)]" : "text-[var(--color-warn)]"} />
            <Segmented
              size="xs"
              value={autoScan}
              onChange={(v) => setAutoScan(v as any)}
              options={[
                { value: "off", label: "OFF" }, { value: "1m", label: "1m" },
                { value: "3m", label: "3m" }, { value: "5m", label: "5m" },
              ]}
            />
          </div>

          <button
            className="btn !px-2"
            onClick={() => setModeOpen((v) => !v)}
            title="Paper mode never places live orders. Live Signal mode only changes labeling."
          >
            <BellRing size={13} className={(settings?.risk?.mode || "paper") === "paper" ? "text-[var(--color-info)]" : "text-[var(--color-warn)]"} />
            <span className="text-[11px]">{(settings?.risk?.mode || "paper") === "paper" ? "PAPER MODE" : "SIGNAL ONLY"}</span>
            <ChevronDown size={12} className="text-[var(--color-dim)]" />
          </button>
          <button className="btn !px-2 min-[1280px]:hidden" onClick={() => setRiskOpen(true)} title="Risk guard & position sizing">
            <ShieldCheck size={14} />
            <span className="text-[11px]">RISK</span>
          </button>
          <button className="btn !px-2" onClick={() => setSettingsOpen(true)} title="AI & broker settings">
            <Settings2 size={14} />
            <span className="text-[11px] hidden lg:inline">SETTINGS</span>
          </button>
        </div>
      </div>

      {modeOpen && (
        <div className="absolute right-4 top-[56px] z-50 w-[290px] panel p-3 text-[12px] animate-in">
          <div className="font-semibold mb-1">Execution is always manual</div>
          <p className="text-[var(--color-muted)] leading-relaxed">
            Sanyam has no order-placement endpoint. <b>Paper mode</b> logs simulated entries and MTM.
            <b> Signal-only</b> hides paper shortcuts and is for pure decision support. Both never touch your broker.
          </p>
          <div className="grid grid-cols-2 gap-2 mt-2">
            <button
              className={clsx("btn !text-[11px]", (settings?.risk?.mode || "paper") === "paper" && "btn-primary")}
              onClick={() => { setMode("paper"); setModeOpen(false); }}
            >PAPER MODE</button>
            <button
              className={clsx("btn !text-[11px]", settings?.risk?.mode === "signal" && "btn-primary")}
              onClick={() => { setMode("signal"); setModeOpen(false); }}
            >SIGNAL ONLY</button>
          </div>
        </div>
      )}

      <div className="flex items-center gap-2 px-3 pb-1.5 text-[11px] text-[var(--color-dim)] overflow-x-auto whitespace-nowrap">
        <span className="flex items-center gap-1"><Clock3 size={10} /> Trading date {snapshot?.meta.trading_date || "—"} · {snapshot?.meta.source_label || "connecting"}</span>
        {latestSignal?.ai?.enabled && (
          <span className="flex items-center gap-1 text-[var(--color-info)]">
            · AI {latestSignal.ai.verdict || "CONFIRM"} · {latestSignal.ai.provider_deep}/{latestSignal.ai.model_deep}
            {latestSignal.ai.grounded === false ? " · UNGROUNDED OUTPUT DISCARDED" : ""}
          </span>
        )}
        {daily && (
          <span className={clsx("flex items-center gap-1", daily.locked ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
            · Daily P&L <b className="num">{fmt.inr(daily.pnl_today)}</b> / loss cap {fmt.inr(daily.daily_max_loss)}
            {daily.locked && " · LOCKED"}
          </span>
        )}
        {snapshot?.meta.live_error && <span className="text-[var(--color-dim)] truncate max-w-[600px]"> · {snapshot.meta.live_error}</span>}
      </div>
    </header>
  );
}
