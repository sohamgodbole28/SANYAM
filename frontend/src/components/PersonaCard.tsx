"use client";

import { RefreshCw, Settings2, ShieldCheck, Sparkles, UserRound } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Tip } from "./ui/Bits";

function AaravAvatar({ tone = "warn" }: { tone?: "up" | "down" | "warn" | "muted" }) {
  const ring = tone === "up" ? "#22c55e" : tone === "down" ? "#ef4444" : tone === "muted" ? "#5a5a66" : "#ff8a3d";
  return (
    <div className="relative w-[70px] h-[70px] shrink-0 rounded-2xl border border-[#3a2a20] bg-gradient-to-br from-[#1d1712] via-[#111114] to-[#0b0b0e] overflow-hidden shadow-[inset_0_1px_0_#ffffff0a]">
      <svg viewBox="0 0 72 72" className="w-full h-full" aria-label="Aarav persona character">
        <defs>
          <linearGradient id="av-bg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#2a1c12" />
            <stop offset="1" stopColor="#0e0e12" />
          </linearGradient>
          <linearGradient id="av-suit" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#2b2b35" />
            <stop offset="1" stopColor="#14141a" />
          </linearGradient>
          <linearGradient id="av-skin" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#d9a27a" />
            <stop offset="1" stopColor="#a86f4b" />
          </linearGradient>
        </defs>
        <rect width="72" height="72" fill="url(#av-bg)" />
        {/* decorative chart line behind character */}
        <path d="M4 55 L16 47 L24 51 L34 38 L44 42 L56 26 L68 30" fill="none" stroke={ring} strokeWidth="1.1" opacity="0.28" />
        {/* shoulders / suit */}
        <path d="M8 72 C10 56 21 49 36 49 C51 49 62 56 64 72 Z" fill="url(#av-suit)" />
        <path d="M30 50 L36 62 L42 50 L38 49 L34 49 Z" fill="#e7e7ee" />
        <path d="M34.2 55 L36 62 L37.8 55 L36 53.2 Z" fill={ring} />
        {/* neck + head */}
        <rect x="31" y="41" width="10" height="10" rx="4" fill="#a86f4b" />
        <ellipse cx="36" cy="30" rx="14" ry="16" fill="url(#av-skin)" />
        {/* hair */}
        <path d="M22 26 C21 14 30 9 38 10 C48 10 53 17 50 27 C48 20 43 17 36 17 C29 17 25 20 22 26 Z" fill="#17161a" />
        {/* ears */}
        <ellipse cx="22" cy="31" rx="2.4" ry="4" fill="#a86f4b" />
        <ellipse cx="50" cy="31" rx="2.4" ry="4" fill="#a86f4b" />
        {/* glasses */}
        <rect x="25.5" y="26.5" width="9" height="6.5" rx="2" fill="none" stroke="#101014" strokeWidth="1.7" />
        <rect x="37.5" y="26.5" width="9" height="6.5" rx="2" fill="none" stroke="#101014" strokeWidth="1.7" />
        <path d="M34.5 29 H37.5" stroke="#101014" strokeWidth="1.5" />
        <circle cx="30" cy="29.7" r="1" fill="#101014" />
        <circle cx="42" cy="29.7" r="1" fill="#101014" />
        {/* headset */}
        <path d="M20 28 C20 12 52 12 52 28" fill="none" stroke={ring} strokeWidth="2" opacity="0.95" />
        <rect x="17.5" y="26" width="5.5" height="10" rx="2.4" fill={ring} />
        <rect x="49" y="26" width="5.5" height="10" rx="2.4" fill={ring} />
        <path d="M52 35 C52 41 47 44 42 44" fill="none" stroke={ring} strokeWidth="1.5" opacity="0.8" />
        <circle cx="41" cy="44" r="2.4" fill={ring} />
        {/* mouth */}
        <path d="M32.5 37 C35 38.5 37.5 38.5 40 37" fill="none" stroke="#6e3d2a" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      <span className="absolute right-1.5 top-1.5 w-2 h-2 rounded-full" style={{ background: ring, boxShadow: `0 0 8px ${ring}` }} />
    </div>
  );
}

const STATE_TONE: Record<string, any> = {
  live: "up", watching: "warn", waiting: "info", market_closed: "muted",
  disabled: "muted", not_configured: "muted", cached: "muted", error: "down", budget_paused: "warn",
};

export default function PersonaCard() {
  const { persona, personaLoading, runPersona, openSettingsTab } = useStore();
  const p: any = persona;
  const call: any = p?.call;
  const status = String(p?.state || (p?.enabled ? "waiting" : "disabled"));
  const statusLabel: Record<string, string> = {
    live: "LIVE", watching: "WATCHING", waiting: "STANDBY", market_closed: "MARKET CLOSED",
    disabled: "OFFLINE", not_configured: "SETUP NEEDED", cached: "CACHED", error: "ERROR", budget_paused: "BUDGET PAUSED",
  };
  const tone: "up" | "down" | "warn" | "muted" =
    call?.call === "BUY_CE" ? "up" : call?.call === "BUY_PE" ? "down" : status === "live" || status === "watching" ? "warn" : "muted";
  const callText = call?.call === "BUY_CE" ? "BUY CALL" : call?.call === "BUY_PE" ? "BUY PUT" : call?.call === "WAIT" ? "WAIT" : "NO READ";
  const usage = p?.usage || {};

  return (
    <div className="shrink-0 rounded-xl border border-[var(--color-line2)] bg-gradient-to-br from-[#15120f] via-[#101013] to-[#0b0b0e] p-3 shadow-[0_10px_28px_-20px_#000]">
      <div className="flex items-start gap-3">
        <AaravAvatar tone={tone === "warn" ? "warn" : tone === "up" ? "up" : tone === "down" ? "down" : "muted"} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="brand-word text-[18px] leading-none">{p?.name || "Aarav"}</span>
            <span className="text-[9px] uppercase tracking-[0.16em] text-[var(--color-dim)]">AI Persona · Advisory only</span>
            <Chip tone={STATE_TONE[status] || "muted"}>{statusLabel[status] || String(status).toUpperCase()}</Chip>
            {p?.model && <span className="text-[9.5px] text-[var(--color-dim)] num">{p.provider}/{p.model}</span>}
          </div>
          <div className="text-[10.5px] text-[var(--color-muted)] mt-0.5">{p?.role || "Head Scalper · 18Y Nifty Options Desk"}</div>
          <div className="mt-2 flex items-start gap-2">
            <div className={clsx("rounded-md border px-2 py-1 shrink-0", tone === "up" ? "border-[#245233] bg-[#12251a]" : tone === "down" ? "border-[#5a2a2e] bg-[#2a1416]" : tone === "warn" ? "border-[#5a3a22] bg-[#1a1712]" : "border-[var(--color-line)] bg-[#111114]")}>
              <div className={clsx("text-[15px] font-bold leading-none", tone === "up" ? "text-[var(--color-up)]" : tone === "down" ? "text-[var(--color-down)]" : tone === "warn" ? "text-[var(--color-warn)]" : "text-[var(--color-muted)]")}>{callText}</div>
              {call?.conviction != null && <div className="text-[9.5px] text-[var(--color-dim)] mt-1 num">conviction {call.conviction}/100</div>}
            </div>
            <div className="min-w-0 text-[11px] leading-snug text-[var(--color-muted)]">
              {call?.advice ? <span>{call.advice}</span> : (
                <span className="text-[var(--color-dim)]">
                  {p?.enabled === false ? "Persona is off. Open Settings → Persona to connect a model." :
                    p?.configured === false ? "Add an API key and model in Settings → Persona." :
                    status === "market_closed" ? "Market closed — persona hibernates to save tokens." :
                    "Waiting for the next market-status read (every 1–2 minutes while open)."}
                </span>
              )}
            </div>
          </div>
          {call && (
            <div className="mt-2 grid grid-cols-2 md:grid-cols-4 gap-1.5 text-[10px] num text-[var(--color-muted)]">
              <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">SETUP </span>{call.setup || "—"}</div>
              <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">STRIKE </span>{call.strike ? `${call.strike} ${call.option_type || ""}` : "—"}</div>
              <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">ENTRY/STOP </span>{call.entry ? `₹${fmt.num(call.entry, 2)} / ₹${fmt.num(call.stop, 2)}` : "—"}</div>
              <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">TARGET </span>{call.target ? `₹${fmt.num(call.target, 2)}` : "—"}</div>
            </div>
          )}
          {call && (call.invalidation || (call.risks || []).length > 0 || call.watch_levels) && (
            <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-[var(--color-dim)]">
              {call.watch_levels && (call.watch_levels.support || call.watch_levels.resistance) && (
                <span className="num">S/R {call.watch_levels.support ?? "—"} / {call.watch_levels.resistance ?? "—"}</span>
              )}
              {call.invalidation && <span>Invalidation: {call.invalidation}</span>}
              {!!(call.risks || []).length && <span className="text-[var(--color-warn)]">Risk: {call.risks[0]}</span>}
            </div>
          )}
          {p?.last_error && <div className="mt-1 text-[10px] text-[var(--color-down)] truncate">{p.last_error}</div>}
        </div>
        <div className="flex flex-col items-end gap-1.5 shrink-0">
          <Tip text="Ask the persona for a fresh read now (1 manual API call). Background updates run every 1–2 minutes only while the market is open." side="left">
            <button className="btn btn-ghost !px-2 !py-1.5 !text-[10.5px]" onClick={runPersona} disabled={personaLoading || !p?.configured} aria-label="Refresh persona">
              <RefreshCw size={11} className={personaLoading ? "animate-spin" : ""} /> Refresh
            </button>
          </Tip>
          <button className="btn btn-ghost !px-2 !py-1.5 !text-[10.5px]" onClick={() => openSettingsTab("persona")}>
            <Settings2 size={11} /> Setup
          </button>
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 border-t border-[var(--color-line)] pt-2 text-[9.5px] text-[var(--color-dim)]">
        <span className="inline-flex items-center gap-1"><ShieldCheck size={9} /> Independent persona — never affects alerts, confidence or autonomous paper trades.</span>
        <span className="num shrink-0">
          {p?.last_updated ? `read ${fmt.time(p.last_updated)}` : "no read yet"} · calls {usage.calls_today ?? 0}/{p?.calls_cap ?? 120} · tokens {usage.tokens_today ?? 0}
        </span>
      </div>
    </div>
  );
}
