"use client";

import { useEffect, useRef } from "react";
import { ArrowDownRight, ArrowUpRight, LogOut, X } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { playCallSound } from "@/lib/audio";

let lastSoundId = "";

export default function CallAlert() {
  const alert = useStore((s) => s.callAlert);
  const clear = useStore((s) => s.clearCallAlert);
  const sound = useStore((s) => s.settings?.ui?.sound_alerts);
  const played = useRef("");

  useEffect(() => {
    if (!alert) return;
    if (sound && played.current !== alert.id && lastSoundId !== alert.id) {
      played.current = alert.id;
      lastSoundId = alert.id;
      playCallSound(alert.kind);
    }
    const t = setTimeout(clear, 5000);
    return () => clearTimeout(t);
  }, [alert?.id, sound, clear]);

  if (!alert) return null;

  const isBuy = alert.kind === "BUY";
  const isCall = alert.side === "CALL";
  const isPut = alert.side === "PUT";
  const tone = isBuy ? (isCall ? "up" : "down") : alert.pnl != null && alert.pnl >= 0 ? "up" : "warn";
  const Icon = isBuy ? (isCall ? ArrowUpRight : ArrowDownRight) : LogOut;

  return (
    <div
      key={alert.id}
      className="fixed inset-0 z-[120] flex items-center justify-center bg-[#08080a]/92 backdrop-blur-sm animate-[fade-in_.14s_ease-out]"
      onClick={clear}
      role="alertdialog"
      aria-live="assertive"
      aria-label={alert.title}
    >
      <div
        className={clsx(
          "relative w-[min(680px,92vw)] overflow-hidden rounded-2xl border shadow-[0_40px_90px_-40px_#000]",
          tone === "up" ? "border-[#22c55e]/70 bg-gradient-to-br from-[#12251a] via-[#0b0b0e] to-[#08080a]"
            : tone === "down" ? "border-[#ef4444]/70 bg-gradient-to-br from-[#2a1416] via-[#111114] to-[#08080a]"
              : "border-[#ff8a3d]/70 bg-gradient-to-br from-[#2a1a10] via-[#111114] to-[#08080a]",
        )}
        onClick={(e) => e.stopPropagation()}
      >
        <button
          className="absolute right-4 top-4 rounded-full border border-[var(--color-line2)] bg-[#17171b] p-2 text-[var(--color-muted)] hover:text-[var(--color-fg)]"
          onClick={clear}
          aria-label="Dismiss alert"
        >
          <X size={16} />
        </button>

        <div className="px-8 pt-8 pb-6">
          <div className="flex items-center gap-4">
            <div
              className={clsx(
                "flex h-20 w-20 shrink-0 items-center justify-center rounded-2xl",
                tone === "up" ? "bg-[#14331f] text-[#22c55e]" : tone === "down" ? "bg-[#2a1518] text-[#ef4444]" : "bg-[#2a1a10] text-[#ff8a3d]",
              )}
            >
              <Icon size={44} strokeWidth={2.4} />
            </div>
            <div className="min-w-0">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.24em] text-[var(--color-dim)]">
                {isBuy ? "NEW ENTRY CALL" : "SELL / EXIT CALL"}
              </div>
              <div
                className={clsx(
                  "mt-1 display text-[54px] leading-none tracking-tight md:text-[66px]",
                  tone === "up" ? "text-[#22c55e]" : tone === "down" ? "text-[#ef4444]" : "text-[#ff8a3d]",
                )}
              >
                {alert.title}
              </div>
              <div className="mt-2 truncate text-[15px] font-medium text-[var(--color-fg)]/85">
                {alert.contract || "NIFTY option"}{alert.moneyness ? ` · ${alert.moneyness}` : ""}
              </div>
            </div>
          </div>

          <div className="mt-7 grid grid-cols-3 gap-3">
            <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">{isBuy ? "Entry" : "Entry"}</div>
              <div className="num mt-1 text-[23px] font-semibold num text-[var(--color-fg)]">
                {alert.entry != null ? `₹${Number(alert.entry).toFixed(2)}` : "—"}
              </div>
            </div>
            <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">{isBuy ? "Stop" : "Exit"}</div>
              <div className={clsx("num mt-1 text-[24px] font-bold", isBuy ? "text-[#f87171]" : "text-white/90")}>
                {isBuy
                  ? alert.sl != null ? `₹${Number(alert.sl).toFixed(2)}` : "—"
                  : alert.ltp != null ? `₹${Number(alert.ltp).toFixed(2)}` : "—"}
              </div>
            </div>
            <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-3">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[var(--color-dim)]">{isBuy ? "Target" : "Net P&L"}</div>
              <div
                className={clsx(
                  "num mt-1 text-[24px] font-bold",
                  isBuy ? "text-[#86efac]" : alert.pnl != null && alert.pnl >= 0 ? "text-[#22c55e]" : "text-[#ef4444]",
                )}
              >
                {isBuy
                  ? alert.tp != null ? `₹${Number(alert.tp).toFixed(2)}` : "—"
                  : alert.pnl != null ? `${alert.pnl >= 0 ? "+" : ""}₹${Number(alert.pnl).toFixed(2)}` : "—"}
              </div>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--color-muted)]">
            <span className="truncate">{alert.note || (isBuy ? "Paper execution only. No real order is sent." : alert.reason || "")}</span>
            <span className="font-bold uppercase tracking-wider">{alert.reason || (isBuy ? "PAPER" : "")}</span>
          </div>
        </div>

        <div className="h-1.5 w-full bg-white/5">
          <div
            className={clsx("h-full", tone === "up" ? "bg-[#22c55e]" : tone === "down" ? "bg-[#ef4444]" : "bg-[#ff8a3d]")}
            style={{ animation: "callAlertBar 5s linear forwards" }}
          />
        </div>
      </div>
    </div>
  );
}
