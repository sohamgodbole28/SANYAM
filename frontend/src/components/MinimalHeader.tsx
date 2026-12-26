"use client";

import { useState } from "react";
import { Activity, BookOpen, ChevronDown, History, Lock, RefreshCw, Settings, Sparkles, Target, Wallet } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { activePreset, activeTradePlan, PRESETS, TRADE_PLANS } from "@/lib/presets";
import { Chip, Dot, Tip } from "./ui/Bits";
import PaperModeToggle from "./PaperModeToggle";

export default function MinimalHeader() {
  const {
    snapshot, view, setView, setSettingsOpen, scan, scanning,
    daily, settings, lockDay, resetDaily, setFastScan, applyPreset, applyTradePlan, setSmallTarget,
    engineMode, setEngineMode, engineSwitching, setGuideOpen,
  } = useStore();
  const [presetOpen, setPresetOpen] = useState(false);
  const spot = snapshot?.spot;
  const up = (spot?.change || 0) >= 0;
  const risk = snapshot?.event_risk;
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
  const active = activePreset(settings?.risk);
  const tradePlan = activeTradePlan(settings?.risk);
  const smallTargetOn = !!settings?.risk?.small_target_enabled;
  const savedSmallTargetNet = Number((settings?.risk as any)?.small_target_net_profit ?? 350);
  const savedSmallTargetLoss = Number((settings?.risk as any)?.small_target_max_loss ?? 100);
  const planOptionLabel = (plan: typeof TRADE_PLANS[number]) =>
    plan.mode === "small_target" || plan.id === "small_target"
      ? `Small-target · net +₹${savedSmallTargetNet} / max −₹${savedSmallTargetLoss}`
      : `${plan.name} +${plan.target} / −${plan.stop}`;
  const planShortLabel = tradePlan
    ? (tradePlan.mode === "small_target" ? `net +₹${tradePlan.net_target ?? 350} / max −₹${tradePlan.net_loss ?? 100}` : `+${tradePlan.target} / ${tradePlan.stop}`)
    : null;
  const brokerInfo: any = (settings as any)?.broker || {};
  const tokenExpired = !!brokerInfo.token_expired;
  const tokenRefresh = !!brokerInfo.token_refresh_needed && !!brokerInfo.token_present;
  const stale = !!snapshot?.meta?.stale;
  const delayed = (!feed?.ok && !snapshot?.meta?.simulated) || stale;
  const feedLabel = !marketOpen
    ? (snapshot?.meta?.simulated ? "SIM" : feedV3?.connected ? "FEED V3" : "UPSTOX")
    : stale ? "STALE" : delayed ? "DELAYED" : snapshot?.meta?.simulated ? "SIM" : feedV3?.connected ? "FEED V3" : "UPSTOX";

  const engineAccent = engineMode === "luxalgo" ? "#38bdf8" : "#ff6b2c";
  const tabs = [
    { id: "signals", label: "Signals", icon: <Sparkles size={11} /> },
    { id: "replay", label: "Replay", icon: <History size={11} /> },
    { id: "paper", label: "Paper", icon: <Wallet size={11} /> },
  ] as const;

  return (
    <header className="relative z-50 shrink-0 border-b border-[var(--color-line)] bg-[#08080a]/95 backdrop-blur">
      <div className="flex items-center gap-2 md:gap-3 px-2.5 md:px-3 py-2 md:py-2.5 flex-wrap">
        <div className="flex items-center gap-2 md:gap-3 min-w-0">
          <div className={clsx(
            "w-8 h-8 md:w-9 md:h-9 rounded-lg border flex items-center justify-center shrink-0",
            engineMode === "luxalgo" ? "border-[#1e4e78] bg-[#081a2c]" : "border-[#5a3a22] bg-[#17171b]",
          )}>
            <svg viewBox="0 0 32 32" className="w-5 h-5" aria-hidden>
              <circle cx="16" cy="16" r="10" fill="none" stroke={engineAccent} strokeWidth="1.2" opacity="0.95" />
              <path d="M16 3v26M3 16h26" stroke={engineAccent} strokeWidth="0.7" opacity="0.3" />
              <circle cx="16" cy="16" r="1.7" fill={engineAccent} />
            </svg>
          </div>
          <div className="leading-none">
            <div className="flex items-baseline gap-2">
              <span className="brand-word text-[16px] md:text-[19px] text-[var(--color-fg)]">SANYAM</span>
              <span className={clsx(
                "hidden sm:inline-block text-[9px] font-semibold tracking-[0.14em] px-1.5 py-0.5 rounded border",
                engineMode === "luxalgo"
                  ? "border-[#38bdf8]/50 text-[#7dd3fc] bg-[#38bdf8]/10"
                  : "border-[#ff6b2c]/50 text-[#ff6b2c] bg-[#ff6b2c]/10",
              )}>EXPERIMENTAL</span>
            </div>
            <div className={clsx(
              "hidden sm:block text-[10.5px] tracking-[0.24em] mt-1.5",
              engineMode === "luxalgo" ? "text-[#7dd3fc]/75" : "text-[var(--color-dim)]",
            )}>
              {engineMode === "luxalgo" ? "SMART MONEY CONCEPTS · PAPER ONLY" : "SCALP TERMINAL · PAPER ONLY"}
            </div>
          </div>
        </div>

        <div className="h-8 w-px bg-[var(--color-line)] hidden sm:block" />

        <Tip side="bottom" text="Decision-engine switch. Sanyam and LuxAlgo SMC are independent: switching mode changes which engine creates calls and never edits the other mode's settings, profiles or history.">
          <div className="flex items-center gap-0.5 rounded-lg border border-[var(--color-line)] bg-[#111114] p-0.5" role="group" aria-label="Decision engine">
            <span className="hidden xl:inline px-1.5 text-[9px] tracking-[0.12em] text-[var(--color-dim)]">ENGINE</span>
            <button
              type="button"
              disabled={engineSwitching}
              onClick={() => setEngineMode("sanyam")}
              aria-pressed={engineMode === "sanyam"}
              className={clsx(
                "rounded-md px-2 py-1 text-[10px] md:text-[10.5px] font-semibold transition-colors disabled:opacity-60",
                engineMode === "sanyam"
                  ? "bg-[#2a2a32] text-[var(--color-fg)]"
                  : "text-[#8fa5c0] hover:text-[#e2edf9]",
              )}
            >
              SANYAM
            </button>
            <button
              type="button"
              disabled={engineSwitching}
              onClick={() => setEngineMode("luxalgo")}
              aria-pressed={engineMode === "luxalgo"}
              className={clsx(
                "flex items-center gap-1 rounded-md px-2 py-1 text-[10px] md:text-[10.5px] font-semibold transition-colors disabled:opacity-60",
                engineMode === "luxalgo"
                  ? "bg-[#38bdf8] text-[#04111f] shadow-[0_0_18px_-6px_rgba(56,189,248,0.8)]"
                  : "text-[var(--color-dim)] hover:text-[#7dd3fc]",
              )}
            >
              <Activity size={10} /> LUXALGO SMC
            </button>
          </div>
        </Tip>

        <div className="flex items-baseline gap-1.5 md:gap-2">
          <span className="num text-[18px] md:text-[23px] font-semibold tracking-tight">{fmt.num(spot?.price, 2)}</span>
          <span className={clsx("num text-[10.5px] md:text-[12px] font-medium", up ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
            {up ? "+" : ""}{fmt.num(spot?.change, 2)} <span className="opacity-70">({up ? "+" : ""}{fmt.num(spot?.change_pct, 2)}%)</span>
          </span>
        </div>

        <div className="flex items-center gap-1 md:gap-1.5 flex-wrap">
          <Tip side="bottom" text={marketOpen ? "NSE cash market is open." : preOpen ? "Pre-open (09:00–09:15). Scalp entries start at 09:25." : "Market closed. New live entries are suppressed."}>
            <Chip tone={marketOpen ? "up" : preOpen ? "warn" : "muted"}>
              <Dot tone={marketOpen ? "up" : preOpen ? "warn" : "muted"} pulse={marketOpen} />
              {marketOpen ? "OPEN" : preOpen ? "PRE-OPEN" : "CLOSED"}
            </Chip>
          </Tip>
          <Tip side="bottom" text={!marketOpen ? (tokenRefresh ? "Market closed. The Upstox token expires at 03:30 IST; refresh it in Settings → Data before 09:15." : feedV3?.connected ? "Market closed. Upstox V3 feed is connected." : "Market closed.") : feed?.reason || "Upstox market data."}>
            <Chip tone={(marketOpen && delayed) || tokenExpired ? "down" : (tokenRefresh || snapshot?.meta?.simulated) ? "warn" : "info"}>{feedLabel}</Chip>
          </Tip>
          {tokenRefresh && (
            <Tip side="bottom" text="Upstox access tokens expire daily at 03:30 IST. Open Settings → Data and use Connect / Regenerate token or paste a fresh token before 09:15.">
              <Chip tone={tokenExpired ? "down" : "warn"}>{tokenExpired ? "TOKEN EXPIRED" : "REFRESH TOKEN"}</Chip>
            </Tip>
          )}
          <Tip side="bottom" text={fastScan ? `Fast scan re-checks the live feed every ${scanSeconds}s. Setups still form on completed candles; the hard stop remains active.` : "Candle-close cadence. Click to enable fast scan."}>
            <button type="button" onClick={() => setFastScan(!fastScan)} className="cursor-pointer" aria-label="Toggle fast scan">
              <Chip tone={fastScan ? "warn" : "muted"}>{fastScan ? `${scanSeconds}S SCAN` : "CANDLE CLOSE"}</Chip>
            </button>
          </Tip>
          {snapshot?.session?.is_expiry_day && (
            <Tip side="bottom" text="Weekly expiry day. Contract selection favours ATM/1-strike ITM; after 13:00 it requires 1-strike ITM and theta/gamma protection tightens after 13:30.">
              <Chip tone="warn">EXPIRY</Chip>
            </Tip>
          )}
          {marketOpen && risk && risk.level !== "GREEN" && (
            <Chip tone={risk.level === "RED" ? "down" : "warn"}>EVENT {risk.level}</Chip>
          )}
        </div>

        <div className="flex-1" />

        {engineMode === "luxalgo" && (
          <Tip side="bottom" text="LuxAlgo SMC mode: 5m internal structure + 15m swing structure, BOS/CHoCH, internal & swing order blocks, ATR filter, high/low mitigation, equal highs/lows, auto-threshold FVG, daily/weekly/monthly highs & lows, premium/discount zones and 2R scalp / 3R swing targets.">
            <Chip tone="sky">LUX SMC · 2R/3R</Chip>
          </Tip>
        )}

        {engineMode === "sanyam" && (
          <>
        <div className="relative">
          <button
            type="button"
            className="btn !px-2 !py-1.5 md:!px-2.5 md:!py-2 !text-[10.5px] md:!text-[11px] flex items-center gap-1 md:gap-1.5"
            onClick={() => setPresetOpen((v) => !v)}
            aria-label="Choose profile"
          >
            <span className="hidden md:inline text-[9.5px] tracking-[0.12em] text-[var(--color-dim)]">PROFILE</span>
            <span className="font-semibold text-[var(--color-fg)] max-w-[155px] sm:max-w-none truncate">{active ? active.name : "Custom"}</span>
            <ChevronDown size={11} />
          </button>
          {presetOpen && (
            <>
              <div className="fixed inset-0 z-40" onClick={() => setPresetOpen(false)} />
              <div className="absolute right-0 top-full mt-1 z-50 w-[310px] rounded-lg border border-[var(--color-line2)] bg-[#111114] shadow-2xl p-1.5">
                {PRESETS.map((p) => {
                  const on = active?.id === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => { applyPreset(p); setPresetOpen(false); }}
                      className={clsx(
                        "w-full text-left rounded-md px-2.5 py-2 transition-colors",
                        on ? "bg-[#1a1712] border border-[#5a3a22]" : "hover:bg-[#17171b] border border-transparent",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11.5px] font-semibold">{p.name}</span>
                        <span className={clsx("num text-[11px] font-semibold", p.evidence.net >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                          {p.evidence.net >= 0 ? "+" : "−"}₹{Math.abs(p.evidence.net).toLocaleString("en-IN")}
                        </span>
                      </div>
                      <div className="text-[10px] text-[var(--color-muted)] mt-0.5">{p.tagline}</div>
                      <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5 num">
                        {p.evidence.trades} trades · {p.evidence.win}% win · PF {p.evidence.pf ?? "—"} · DD ₹{p.evidence.dd.toLocaleString("en-IN")}
                      </div>
                    </button>
                  );
                })}
                {tradePlan && (
                  <div className="mx-1.5 mt-1 rounded-md border border-[#3a2a20] bg-[#14110e] px-2 py-1.5 text-[9.5px] leading-snug text-[var(--color-warn)]">
                    {tradePlan.mode === "small_target" ? (
                      <>Small-target mode <b>net +₹{tradePlan.net_target ?? 350} / max −₹{tradePlan.net_loss ?? 100}</b> after charges and two-tick slippage. Tight spread gate and faster paper exits; existing positions keep original exits.</>
                    ) : (
                      <>Active TARGET plan <b>{tradePlan.name} +{tradePlan.target} / −{tradePlan.stop}</b> overrides the profile's default target/stop on every new call. Existing positions keep their original exits.</>
                    )}
                  </div>
                )}
                <div className="border-t border-[var(--color-line)] mt-1 pt-1 px-2.5 pb-1 text-[9.5px] text-[var(--color-dim)] leading-snug">
                  78-session walk-forward, 1 position, full charges, reconstructed options. Evidence is a screen, never a guarantee.
                </div>
                <button
                  type="button"
                  className="w-full text-left rounded-md px-2.5 py-1.5 text-[10.5px] text-[var(--color-muted)] hover:bg-[#17171b]"
                  onClick={() => { setPresetOpen(false); setSettingsOpen(true); }}
                >
                  Edit settings…
                </button>
              </div>
            </>
          )}
        </div>

        <Tip side="bottom" text={smallTargetOn
          ? `Small-target mode is ON: net target ₹${tradePlan?.net_target ?? savedSmallTargetNet} and max net loss ₹${tradePlan?.net_loss ?? savedSmallTargetLoss} after charges + two-tick slippage. Click to switch it off and return to the points plan.`
          : `Enable Small-target mode using saved values: net ₹${savedSmallTargetNet} target / max ₹${savedSmallTargetLoss} loss, tight spread gate and faster paper exit monitoring.`}>
          <button
            type="button"
            onClick={() => setSmallTarget(!smallTargetOn)}
            aria-pressed={smallTargetOn}
            className={clsx(
              "btn !px-2 !py-1.5 md:!px-2.5 md:!py-2 !text-[10.5px] md:!text-[11px] gap-1",
              smallTargetOn && "border-[#ff6b2c]/70 bg-[#1a1712] text-[#ff8a3d]",
            )}
          >
            <Target size={12} />
            <span className="font-semibold">{smallTargetOn ? "SMALL-TARGET ON" : "SMALL-TARGET"}</span>
          </button>
        </Tip>

        <div className="flex items-center gap-1 md:gap-1.5 rounded-lg border border-[var(--color-line)] bg-[#111114] px-1.5 md:px-2 py-1">
          <span className="hidden sm:inline text-[9px] tracking-[0.12em] text-[var(--color-dim)]">TARGET</span>
          <select
            className="select !w-auto !border-0 !bg-transparent !p-0 !text-[10.5px] md:!text-[11px] !font-semibold !text-[var(--color-fg)] focus:!shadow-none"
            value={tradePlan?.id || ""}
            onChange={(e) => {
              const plan = TRADE_PLANS.find((p) => p.id === e.target.value);
              if (plan) applyTradePlan(plan);
            }}
            aria-label="Choose target and stop plan"
            title="Target / stop points plan applied to all strategies. Existing open positions keep their original exits."
          >
            {!tradePlan && <option value="" className="bg-[#111114] text-[var(--color-muted)]">Custom</option>}
            {TRADE_PLANS.map((plan) => (
              <option key={plan.id} value={plan.id} className="bg-[#111114] text-[var(--color-fg)]">
                {planOptionLabel(plan)}
              </option>
            ))}
          </select>
          <Tip side="bottom" text={tradePlan ? (tradePlan.mode === "small_target" ? `Small-target: net target +₹${tradePlan.net_target ?? 350}, max net loss −₹${tradePlan.net_loss ?? 100} after charges. ${tradePlan.tagline}` : `${tradePlan.name}: target +₹${tradePlan.target}, stop −₹${tradePlan.stop}. ${tradePlan.tagline}`) : "Choose a tested target/stop plan. Existing positions are not modified."}>
            <span className="hidden lg:inline num text-[10px] text-[var(--color-muted)]">{planShortLabel ?? `+${(settings?.risk as any)?.scalp_target_points ?? "—"} / −${(settings?.risk as any)?.scalp_sl_points ?? "—"}`}</span>
          </Tip>
        </div>
          </>
        )}

        <nav className="flex items-center gap-0.5">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setView(t.id)}
              className={clsx(
                "flex items-center gap-1 md:gap-1.5 rounded-md px-2 py-1.5 md:px-3 md:py-2 text-[11px] md:text-[12px] font-medium border-b-2 transition-colors",
                view === t.id
                  ? "text-[var(--color-fg)] border-[var(--color-gold)]"
                  : "text-[var(--color-muted)] border-transparent hover:text-[var(--color-fg)] hover:bg-[#17171b]",
              )}
            >
              {t.icon}{t.label}
            </button>
          ))}
        </nav>

        <div className="h-8 w-px bg-[var(--color-line)] hidden sm:block" />

        {view !== "paper" && <PaperModeToggle compact />}

        {daily?.locked ? (
          <button className="btn !px-2 !py-1.5 md:!px-3 md:!py-2 !text-[10.5px] md:!text-[11px] !text-[var(--color-up)]" onClick={resetDaily} title={daily.reason_label || "Trading is locked for today."}>
            <RefreshCw size={11} /> Resume<span className="hidden sm:inline"> day</span>
          </button>
        ) : (
          <button className="btn !px-2 !py-1.5 md:!px-3 md:!py-2 !text-[10.5px] md:!text-[11px]" onClick={lockDay} title="Block new entries for the rest of today. Open positions keep their stop and target.">
            <Lock size={11} /> Stop<span className="hidden sm:inline"> for today</span>
          </button>
        )}
        <button className="btn !px-2 !py-1.5 md:!px-3 md:!py-2 !text-[10.5px] md:!text-[11px]" onClick={() => scan(true)} disabled={scanning} title="Run a fresh scan with the active profile.">
          <RefreshCw size={11} className={scanning ? "animate-spin" : ""} /> <span className="hidden sm:inline">{scanning ? "Reading" : "Refresh"}</span>
        </button>
        {engineMode === "luxalgo" && (
          <Tip side="bottom" text="Open the LuxAlgo SMC user guide: all metrics, confluence checks, call eligibility and auto-trade conditions.">
            <button
              type="button"
              onClick={() => setGuideOpen(true)}
              className="btn !px-2 !py-1.5 md:!px-2.5 md:!py-2 !text-[10.5px] md:!text-[11px] !border-[#1e4e78] !bg-[#0b2238] !text-[#7dd3fc] hover:!border-[#38bdf8] hover:!text-white"
              aria-label="Open LuxAlgo SMC guide"
            >
              <BookOpen size={12} /> <span className="hidden sm:inline">Guide</span>
            </button>
          </Tip>
        )}
        <button className="btn !px-2 !py-1.5 md:!px-2.5 md:!py-2" onClick={() => setSettingsOpen(true)} aria-label="Settings">
          <Settings size={14} />
        </button>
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
