"use client";

import { useState } from "react";
import { ArrowDownRight, ArrowUpRight, Loader2, RefreshCw, Settings2, ShieldCheck, ShoppingCart, X } from "lucide-react";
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
  const { persona, personaLoading, runPersona, openSettingsTab, placePaperOrder } = useStore();
  const [pane, setPane] = useState<"latest" | "history">("latest");
  const [selected, setSelected] = useState<any | null>(null);
  const [tradingId, setTradingId] = useState<string | null>(null);
  const p: any = persona;
  const call: any = p?.call;
  const history: any[] = Array.isArray(p?.history)
    ? [...p.history].reverse()
    : [];
  const status = String(p?.state || (p?.enabled ? "waiting" : "disabled"));
  const statusLabel: Record<string, string> = {
    live: "LIVE", watching: "WATCHING", waiting: "STANDBY", market_closed: "MARKET CLOSED",
    disabled: "OFFLINE", not_configured: "SETUP NEEDED", cached: "CACHED", error: "ERROR", budget_paused: "BUDGET PAUSED",
  };
  const toneOf = (c: any): "up" | "down" | "warn" | "muted" =>
    c?.call === "BUY_CE" ? "up" : c?.call === "BUY_PE" ? "down" : c?.call === "WAIT" ? "warn" : "muted";
  const textOf = (c: any) => c?.call === "BUY_CE" ? "BUY CALL" : c?.call === "BUY_PE" ? "BUY PUT" : c?.call === "WAIT" ? "WAIT" : "NO READ";
  const tone = toneOf(call);
  const callText = textOf(call);
  const usage = p?.usage || {};
  const mnyOf = (cc: any) => cc?.moneyness || cc?.validity?.moneyness || "";
  const stamp = (iso?: string) => iso ? String(iso).replace("T", " ").slice(5, 19) : "—";
  const latestEntry: any = history[0] || (call ? { id: `p-latest-${String(p?.last_updated || "").slice(-6)}`, ts: p?.last_updated, call } : null);
  const validity: any = call?.validity || p?.call_validity || latestEntry?.validity || null;
  const validityTone = (v: any): "up" | "down" | "warn" | "muted" =>
    v?.status === "tradeable" ? "up"
      : ["ran_away", "stale"].includes(v?.status) ? "warn"
      : ["invalid", "target_hit", "expired"].includes(v?.status) ? "down" : "muted";
  const canTradeCall = (c: any, v: any) =>
    !!(c?.strike && c?.option_type && c?.call !== "WAIT" && (v ? v.allow_trade : true));
  const tradeLabel = (v: any, busy: boolean) =>
    busy ? "Buying…" : (v?.status === "ran_away" || v?.status === "stale") ? "Trade anyway" : "Paper Trade";
  const tradePersonaCall = async (entry: any, c: any, v: any) => {
    const useV = v || c?.validity || entry?.validity;
    if (!c?.strike || !c?.option_type || c?.call === "WAIT") return;
    const id = String(entry?.id || p?.last_updated || "latest");
    setTradingId(id);
    const sl = Number(useV?.suggested_sl ?? c.stop);
    const tp = Number(useV?.suggested_tp ?? c.target);
    try {
      const res = await placePaperOrder({
        side: "BUY", qty: 65, strike: Number(c.strike), option_type: c.option_type,
        order_type: "MARKET",
        sl: Number.isFinite(sl) && sl > 0 ? sl : undefined,
        tp: Number.isFinite(tp) && tp > 0 ? tp : undefined,
        source: "persona",
        persona_call_id: id,
        persona_ts: entry?.ts || p?.last_updated || "",
        persona_setup: c.setup || "",
      });
      if (res) setSelected(null);
    } finally {
      setTradingId(null);
    }
  };
  const vTone = validityTone(validity);

  return (
    <>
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
            <div className="flex items-center justify-between gap-2 mt-0.5 flex-wrap">
              <div className="text-[10.5px] text-[var(--color-muted)]">{p?.role || "Head Scalper · 18Y Nifty Options Desk"}</div>
              <div className="flex items-center gap-0.5 rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-0.5">
                <button
                  type="button"
                  onClick={() => setPane("latest")}
                  className={clsx("rounded px-1.5 py-0.5 text-[9.5px] font-semibold", pane === "latest" ? "bg-[#2a2a32] text-[var(--color-fg)]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]")}
                >Latest</button>
                <button
                  type="button"
                  onClick={() => setPane("history")}
                  className={clsx("rounded px-1.5 py-0.5 text-[9.5px] font-semibold", pane === "history" ? "bg-[#2a2a32] text-[var(--color-fg)]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]")}
                >History ({history.length})</button>
              </div>
            </div>

            {pane === "latest" && (
              <>
                <div className="mt-2 flex items-start gap-2">
                  <div className={clsx("rounded-md border px-2 py-1 shrink-0", tone === "up" ? "border-[#245233] bg-[#12251a]" : tone === "down" ? "border-[#5a2a2e] bg-[#2a1416]" : tone === "warn" ? "border-[#5a3a22] bg-[#1a1712]" : "border-[var(--color-line)] bg-[#111114]")}>
                    <div className={clsx("text-[15px] font-bold leading-none", tone === "up" ? "text-[var(--color-up)]" : tone === "down" ? "text-[var(--color-down)]" : tone === "warn" ? "text-[var(--color-warn)]" : "text-[var(--color-muted)]")}>{callText}</div>
                    {mnyOf(call) && <div className="text-[9px] font-bold tracking-wider text-[var(--color-muted)] mt-1">{mnyOf(call)}</div>}
                    {call?.conviction != null && <div className="text-[9.5px] text-[var(--color-dim)] mt-1 num">conviction {call.conviction}/100 · {call.conviction >= 60 ? "ITM policy" : "ATM/ITM"}</div>}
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
                    <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">STRIKE </span>{call.strike ? `${mnyOf(call) ? `${mnyOf(call)} · ` : ""}${call.strike} ${call.option_type || ""}` : "—"}</div>
                    <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">ENTRY/STOP </span>{call.entry ? `₹${fmt.num(call.entry, 2)} / ₹${fmt.num(call.stop, 2)}` : "—"}</div>
                    <div className="rounded bg-[#0b0b0e] border border-[var(--color-line)] px-1.5 py-1"><span className="text-[var(--color-dim)]">TARGET </span>{call.target ? `₹${fmt.num(call.target, 2)}` : "—"}</div>
                  </div>
                )}
                {call && validity && (
                  <div className={clsx(
                    "mt-2 rounded-md border px-2 py-1.5 flex items-center justify-between gap-2 flex-wrap",
                    vTone === "up" ? "border-[#245233] bg-[#0e1a12]"
                      : vTone === "warn" ? "border-[#5a3a22] bg-[#1a1712]"
                      : vTone === "down" ? "border-[#5a2a2e] bg-[#2a1416]"
                      : "border-[var(--color-line)] bg-[#0b0b0e]",
                  )}>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <Chip tone={vTone}>{validity.label}</Chip>
                        {validity.ltp != null && (
                          <span className={clsx("text-[11px] font-bold num", vTone === "up" ? "text-[var(--color-up)]" : vTone === "down" ? "text-[var(--color-down)]" : "text-[var(--color-fg)]")}>
                            Live ₹{fmt.num(validity.ltp, 2)}
                          </span>
                        )}
                        {validity.change_pct != null && (
                          <span className={clsx("text-[9.5px] num", Number(validity.change_pct) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            {Number(validity.change_pct) >= 0 ? "+" : ""}{fmt.num(validity.change_pct, 1)}% vs entry
                          </span>
                        )}
                      </div>
                      <div className="text-[9.5px] text-[var(--color-dim)] mt-0.5 leading-snug">{validity.reason}</div>
                    </div>
                    {(call.call === "BUY_CE" || call.call === "BUY_PE") && call.strike && (
                      <Tip text={validity.allow_trade
                        ? `Buy 1 lot (65 qty) of ${call.strike} ${call.option_type} in the paper book at live ask. Suggested SL ₹${validity.suggested_sl ?? call.stop ?? "—"} / TP ₹${validity.suggested_tp ?? call.target ?? "—"}. Auto-monitored for SL/TP/reversal.`
                        : `Direct paper trade disabled: ${validity.reason}`} side="left">
                        <button
                          type="button"
                          className={clsx(
                            "btn !px-2 !py-1 !text-[10.5px] gap-1 shrink-0",
                            !canTradeCall(call, validity) ? "btn-ghost opacity-50"
                              : vTone === "up" ? "btn-primary" : "btn-ghost border-[#5a3a22] !text-[var(--color-warn)]",
                          )}
                          disabled={!canTradeCall(call, validity) || tradingId === String(latestEntry?.id)}
                          onClick={(e) => { e.stopPropagation(); tradePersonaCall(latestEntry, call, validity); }}
                        >
                          {tradingId === String(latestEntry?.id)
                            ? <Loader2 size={11} className="animate-spin" />
                            : <ShoppingCart size={11} />}
                          {tradeLabel(validity, tradingId === String(latestEntry?.id))}
                        </button>
                      </Tip>
                    )}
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
              </>
            )}

            {pane === "history" && (
              <div className="mt-2 space-y-1 max-h-[190px] overflow-y-auto overscroll-contain pr-1">
                {history.length === 0 && (
                  <div className="rounded-md border border-dashed border-[var(--color-line2)] px-2 py-3 text-[10.5px] text-[var(--color-dim)]">
                    No persona history yet — each read is saved here and remains clickable for its full trace.
                  </div>
                )}
                {history.slice(0, 30).map((h: any, idx: number) => {
                  const c = h.call || {};
                  const t = toneOf(c);
                  const v = c.validity || h.validity;
                  const vt = validityTone(v);
                  const busy = tradingId === String(h.id);
                  return (
                    <div
                      key={h.id || idx}
                      className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] hover:border-[#5a3a22]"
                    >
                      <div className="flex items-start gap-2 px-2 py-1.5">
                        <button
                          type="button"
                          onClick={() => setSelected(h)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className={clsx("text-[10.5px] font-bold", t === "up" ? "text-[var(--color-up)]" : t === "down" ? "text-[var(--color-down)]" : "text-[var(--color-warn)]")}>{textOf(c)}</span>
                            {c.strike ? <span className="num text-[9.5px] text-[var(--color-muted)]">{c.strike} {c.option_type}{mnyOf(c) ? ` ${mnyOf(c)}` : ""}</span> : null}
                            {c.conviction != null && <span className="num text-[9.5px] text-[var(--color-dim)]">{c.conviction}/100</span>}
                            <span className="num text-[9px] text-[var(--color-dim)]">{stamp(h.ts)}</span>
                          </div>
                          <div className="text-[10px] text-[var(--color-muted)] truncate mt-0.5">{c.setup || "—"} · {c.advice || "No advice text"}</div>
                          <div className="text-[9px] text-[var(--color-dim)] mt-0.5 flex items-center gap-1.5 flex-wrap">
                            <span>{h.model || p?.model || "—"} · {h.tokens ? `${h.tokens} tok` : "—"}</span>
                            <span className="text-[var(--color-gold)]">Trace →</span>
                          </div>
                        </button>
                        <div className="flex flex-col items-end gap-1 shrink-0">
                          {v && <Chip tone={vt}>{v.label}</Chip>}
                          {v?.ltp != null && (
                            <span className={clsx("text-[9.5px] font-semibold num", vt === "up" ? "text-[var(--color-up)]" : vt === "down" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                              ₹{fmt.num(v.ltp, 2)}{v.change_pct != null ? ` (${Number(v.change_pct) >= 0 ? "+" : ""}${fmt.num(v.change_pct, 1)}%)` : ""}
                            </span>
                          )}
                          {(c.call === "BUY_CE" || c.call === "BUY_PE") && c.strike && (
                            <button
                              type="button"
                              className={clsx(
                                "btn !px-1.5 !py-0.5 !text-[9.5px] gap-1",
                                !canTradeCall(c, v) ? "btn-ghost opacity-50"
                                  : vt === "up" ? "btn-primary" : "btn-ghost border-[#5a3a22] !text-[var(--color-warn)]",
                              )}
                              disabled={!canTradeCall(c, v) || busy}
                              title={v ? `${v.reason} Suggested SL ₹${v.suggested_sl ?? c.stop ?? "—"} / TP ₹${v.suggested_tp ?? c.target ?? "—"}` : "Trade this call in paper"}
                              onClick={(e) => { e.stopPropagation(); tradePersonaCall(h, c, v); }}
                            >
                              {busy ? <Loader2 size={9} className="animate-spin" /> : <ShoppingCart size={9} />}
                              {tradeLabel(v, busy)}
                            </button>
                          )}
                        </div>
                      </div>
                      {v?.reason && (
                        <div className="px-2 pb-1.5 text-[9px] leading-snug text-[var(--color-dim)]">
                          {v.reason} {v.suggested_sl != null && v.suggested_tp != null ? `· Plan SL ₹${fmt.num(v.suggested_sl, 2)} / TP ₹${fmt.num(v.suggested_tp, 2)}` : ""}
                        </div>
                      )}
                    </div>
                  );
                })}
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

      {selected && (() => {
        const c = selected.call || {};
        const t = toneOf(c);
        const v = c.validity || selected.validity;
        const vt = validityTone(v);
        const busy = tradingId === String(selected.id);
        return (
          <div className="fixed inset-0 z-[150] flex items-start justify-center bg-black/80 backdrop-blur-sm p-3 md:p-8 overflow-y-auto" onMouseDown={(e) => { if (e.target === e.currentTarget) setSelected(null); }}>
            <div className="w-full max-w-[640px] rounded-xl border border-[var(--color-line2)] bg-[#111114] shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
              <div className="flex items-start justify-between gap-3 px-4 py-3 border-b border-[var(--color-line)]">
                <div>
                  <div className="text-[10px] uppercase tracking-[0.18em] text-[var(--color-dim)]">Persona call trace</div>
                  <div className="flex items-center gap-2 mt-1 flex-wrap">
                    <span className="text-[18px] font-black">{p?.name || "Aarav"}</span>
                    <Chip tone={t === "up" ? "up" : t === "down" ? "down" : "warn"}>{textOf(c)}</Chip>
                    {c.conviction != null && <span className="num text-[12px] text-[var(--color-gold)]">conviction {c.conviction}/100</span>}
                  </div>
                  <div className="text-[10px] text-[var(--color-dim)] mt-1 num">
                    {selected.id || "—"} · {stamp(selected.ts)} · {selected.provider || p?.provider}/{selected.model || p?.model} · {selected.tokens ? `${selected.tokens} tok` : "—"}{selected.latency_ms != null ? ` · ${selected.latency_ms} ms` : ""}
                  </div>
                </div>
                <button className="btn btn-ghost !p-1.5" onClick={() => setSelected(null)} aria-label="Close persona trace"><X size={16} /></button>
              </div>
              <div className="p-4 space-y-3 text-[11px]">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2 num">
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2"><div className="text-[9px] uppercase text-[var(--color-dim)]">Setup</div><div className="mt-0.5 text-[var(--color-muted)]">{c.setup || "—"}</div></div>
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2"><div className="text-[9px] uppercase text-[var(--color-dim)]">Strike</div><div className="mt-0.5 text-[var(--color-muted)]">{c.strike ? `${mnyOf(c) ? `${mnyOf(c)} · ` : ""}${c.strike} ${c.option_type || ""}` : "—"}</div></div>
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2"><div className="text-[9px] uppercase text-[var(--color-dim)]">Entry / Stop</div><div className="mt-0.5 text-[var(--color-muted)]">{c.entry ? `₹${fmt.num(c.entry, 2)} / ₹${fmt.num(c.stop, 2)}` : "—"}</div></div>
                  <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2"><div className="text-[9px] uppercase text-[var(--color-dim)]">Target</div><div className="mt-0.5 text-[var(--color-muted)]">{c.target ? `₹${fmt.num(c.target, 2)}` : "—"}</div></div>
                </div>
                {v && (
                  <div className={clsx(
                    "rounded-md border p-2.5 flex items-center justify-between gap-3 flex-wrap",
                    vt === "up" ? "border-[#245233] bg-[#0e1a12]"
                      : vt === "warn" ? "border-[#5a3a22] bg-[#1a1712]"
                      : vt === "down" ? "border-[#5a2a2e] bg-[#2a1416]"
                      : "border-[var(--color-line)] bg-[#0b0b0e]",
                  )}>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <Chip tone={vt}>{v.label}</Chip>
                        {v.ltp != null && <span className="num text-[12px] font-bold">Live ₹{fmt.num(v.ltp, 2)}</span>}
                        {v.change_pct != null && (
                          <span className={clsx("num text-[10px]", Number(v.change_pct) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                            {Number(v.change_pct) >= 0 ? "+" : ""}{fmt.num(v.change_pct, 1)}% vs call entry
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-[var(--color-dim)] mt-1 leading-snug">{v.reason}</div>
                      {v.suggested_sl != null && v.suggested_tp != null && (
                        <div className="text-[9.5px] text-[var(--color-muted)] mt-1 num">Suggested paper SL ₹{fmt.num(v.suggested_sl, 2)} / TP ₹{fmt.num(v.suggested_tp, 2)} · 1 lot (65 qty) at live ask</div>
                      )}
                    </div>
                    {(c.call === "BUY_CE" || c.call === "BUY_PE") && c.strike && (
                      <button
                        type="button"
                        className={clsx(
                          "btn !px-3 !py-1.5 !text-[11px] gap-1.5 shrink-0",
                          !canTradeCall(c, v) ? "btn-ghost opacity-50"
                            : vt === "up" ? "btn-primary" : "btn-ghost border-[#5a3a22] !text-[var(--color-warn)]",
                        )}
                        disabled={!canTradeCall(c, v) || busy}
                        onClick={() => tradePersonaCall(selected, c, v)}
                      >
                        {busy ? <Loader2 size={12} className="animate-spin" /> : <ShoppingCart size={12} />}
                        {tradeLabel(v, busy)}
                      </button>
                    )}
                  </div>
                )}
                {c.advice && <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-2.5 leading-relaxed text-[var(--color-muted)]"><b>Advice:</b> {c.advice}</div>}
                {!!(c.risks || []).length && <div className="rounded-md border border-[#5a3a22] bg-[#1a1712] p-2 text-[var(--color-warn)]"><b>Risks:</b> {(c.risks || []).join(" · ")}</div>}
                {c.invalidation && <div className="rounded-md border border-[#5a2a2e] bg-[#2a1416] p-2 text-[#f87171]"><b>Invalidation:</b> {c.invalidation}</div>}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2 num text-[10px] text-[var(--color-muted)]">
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Bias <span className="text-[var(--color-fg)]">{c.bias || "—"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">S/R <span className="text-[var(--color-fg)]">{c.watch_levels?.support ?? "—"} / {c.watch_levels?.resistance ?? "—"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Spot at read <span className="text-[var(--color-fg)]">{selected.market?.spot ?? c.spot_at_read ?? "—"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">VIX <span className="text-[var(--color-fg)]">{selected.market?.vix ?? "—"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Origin <span className="text-[var(--color-fg)]">{selected.origin || "—"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Engine <span className="text-[var(--color-fg)]">{selected.market?.engine_action || "—"} {selected.market?.engine_confidence != null ? `${selected.market.engine_confidence}/100` : ""}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Feed <span className="text-[var(--color-fg)]">{selected.market?.feed_ok === false ? "STALE" : "OK"}</span></div>
                  <div className="rounded border border-[var(--color-line)] px-2 py-1.5">Session <span className="text-[var(--color-fg)]">{selected.market?.session || "—"}</span></div>
                </div>
                <div className="text-[9.5px] text-[var(--color-dim)]">Advisory persona trace only — the persona itself never places orders. A direct Paper Trade is manual, logged as origin=persona, and only fills in the paper book when the live validity check allows it.</div>
              </div>
            </div>
          </div>
        );
      })() }
    </>
  );
}
