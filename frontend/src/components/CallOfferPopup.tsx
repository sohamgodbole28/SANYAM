"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowDownRight, ArrowUpRight, Loader2, ShoppingCart, X } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { playCallSound } from "@/lib/audio";
import { Chip } from "./ui/Bits";

const LAST_SOUND_KEY = "sanyam.callOffer.lastSound";

export default function CallOfferPopup() {
  const offers = useStore((s) => s.callOffers);
  const dismiss = useStore((s) => s.dismissCallOffer);
  const execute = useStore((s) => s.executeCallOffer);
  const sound = useStore((s) => s.settings?.ui?.sound_alerts);
  const [busyId, setBusyId] = useState<string | null>(null);
  const lastSoundRef = useRef("");

  const offer = offers.length ? offers[offers.length - 1] : null;

  useEffect(() => {
    if (!offer) return;
    if (sound && !offer.auto_managed && lastSoundRef.current !== offer.id) {
      lastSoundRef.current = offer.id;
      try {
        if (window.sessionStorage.getItem(LAST_SOUND_KEY) !== offer.id) {
          window.sessionStorage.setItem(LAST_SOUND_KEY, offer.id);
          playCallSound("BUY");
        }
      } catch {
        playCallSound("BUY");
      }
    }
  }, [offer?.id, sound]);

  if (!offer) return null;

  const isCall = offer.action === "BUY_CE";
  const isPersona = offer.source === "persona";
  const tone = isCall ? "up" : "down";
  const v = offer.validity || {};
  const validityTone = v.tone === "up" ? "up" : v.tone === "down" ? "down" : v.tone === "warn" ? "warn" : "muted";
  const busy = busyId === offer.id;
  const Icon = isCall ? ArrowUpRight : ArrowDownRight;

  async function buy() {
    if (!offer || busy || !offer.can_trade) return;
    setBusyId(offer.id);
    try {
      await execute(offer);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div
      className="fixed bottom-3 right-3 z-[110] w-[360px] max-w-[calc(100vw-24px)] animate-in"
      role="alert"
      aria-live="polite"
      aria-label={`${isPersona ? offer.note?.split("·")[0]?.trim() || "Aarav" : "Engine"} ${offer.title} ${offer.contract}`}
    >
      <div className={clsx(
        "overflow-hidden rounded-xl border bg-[#0e0e12]/97 shadow-[0_24px_70px_-24px_#000] backdrop-blur",
        tone === "up" ? "border-[#245233]" : "border-[#5a2a2e]",
      )}>
        <div className="flex items-start gap-2.5 p-3">
          <div className={clsx(
            "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border",
            tone === "up" ? "border-[#245233] bg-[#12251a] text-[var(--color-up)]" : "border-[#5a2a2e] bg-[#2a1416] text-[var(--color-down)]",
          )}>
            <Icon size={18} />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <Chip tone={isPersona ? "warn" : "info"}>{isPersona ? "AARAV" : "ENGINE"}</Chip>
              <span className={clsx("text-[13px] font-black", tone === "up" ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
                {offer.title}
              </span>
              {offer.moneyness && (
                <Chip tone={offer.moneyness === "ITM" ? "up" : offer.moneyness === "ATM" ? "info" : "muted"}>{offer.moneyness}</Chip>
              )}
              {!isPersona && offer.high_quality_advisory && <Chip tone="warn">HQ ADVISORY</Chip>}
              {!isPersona && offer.advisory_auto_eligible && !offer.auto_managed && <Chip tone="warn">AUTO-ELIGIBLE</Chip>}
              {!isPersona && offer.quality_score != null && (
                <span className={clsx("text-[9px] font-semibold uppercase tracking-wider", offer.high_quality_advisory ? "text-[var(--color-gold)]" : "text-[var(--color-dim)]")}>
                  Q{offer.quality_score}{offer.quality_tier ? ` · ${offer.quality_tier}` : ""}{offer.quality_passed != null && offer.quality_total ? ` · ${offer.quality_passed}/${offer.quality_total}` : ""}
                </span>
              )}
              {offer.tier && <span className="text-[9px] uppercase tracking-wider text-[var(--color-dim)]">{offer.tier}</span>}
              {offers.length > 1 && (
                <span className="text-[9px] text-[var(--color-dim)]">+{offers.length - 1} more</span>
              )}
            </div>
            <div className="mt-0.5 truncate text-[11.5px] font-semibold text-[var(--color-fg)]">
              {offer.contract}{offer.moneyness ? ` · ${offer.moneyness}` : ""}
            </div>
            <div className="mt-0.5 text-[10px] text-[var(--color-dim)] truncate">
              {offer.setup || (isPersona ? "Aarav discretionary call" : "Rule-based engine call")}
            </div>
          </div>
          <button
            type="button"
            className="rounded-md p-1 text-[var(--color-dim)] hover:bg-[#1e1e24] hover:text-[var(--color-fg)]"
            onClick={() => dismiss(offer.id)}
            aria-label="Dismiss call offer"
          >
            <X size={13} />
          </button>
        </div>

        <div className="grid grid-cols-3 gap-1.5 px-3 text-[10px] num">
          <div className="rounded-md border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5">
            <div className="text-[9px] text-[var(--color-dim)]">ENTRY</div>
            <div className="font-semibold text-[var(--color-fg)]">{offer.entry != null ? `₹${fmt.num(offer.entry, 2)}` : "—"}</div>
          </div>
          <div className="rounded-md border border-[#5a2a2e] bg-[#160d0f] px-2 py-1.5">
            <div className="text-[9px] text-[var(--color-down)]">STOP</div>
            <div className="font-semibold text-[var(--color-down)]">{offer.sl != null ? `₹${fmt.num(offer.sl, 2)}` : "—"}</div>
          </div>
          <div className="rounded-md border border-[#245233] bg-[#0d1711] px-2 py-1.5">
            <div className="text-[9px] text-[var(--color-up)]">TARGET</div>
            <div className="font-semibold text-[var(--color-up)]">{offer.tp != null ? `₹${fmt.num(offer.tp, 2)}` : "—"}</div>
          </div>
        </div>

        {(isPersona ? offer.advice : offer.note) && (
          <div className="px-3 pt-1.5 text-[10px] leading-snug text-[var(--color-muted)] line-clamp-2">
            {isPersona ? offer.advice : offer.note}
          </div>
        )}

        <div className="mt-2 flex items-center justify-between gap-2 px-3 pb-3">
          <div className="min-w-0 text-[9.5px] leading-snug text-[var(--color-dim)]">
            <div className="flex items-center gap-1.5 flex-wrap">
              {v.label && <Chip tone={validityTone}>{v.label}</Chip>}
              {v.ltp != null && (
                <span className={clsx("num font-semibold", validityTone === "up" ? "text-[var(--color-up)]" : validityTone === "down" ? "text-[var(--color-down)]" : "text-[var(--color-muted)]")}>
                  ₹{fmt.num(v.ltp, 2)}
                </span>
              )}
              {offer.confidence != null && <span className="num">conf {offer.confidence}</span>}
              {offer.conviction != null && <span className="num">conv {offer.conviction}</span>}
            </div>
            {!isPersona && v.reason && <div className="mt-0.5 line-clamp-1">{v.reason}</div>}
            {offer.auto_managed && <div className="mt-0.5 text-[var(--color-warn)]">Auto paper is ON — this {offer.tier === "confirmed" ? "confirmed call" : "auto-eligible advisory"} is managed automatically.</div>}
          </div>
          {offer.auto_managed ? (
            <span className="btn btn-ghost !px-2.5 !py-1.5 !text-[10.5px] shrink-0 cursor-default">Auto-managed</span>
          ) : (
            <button
              type="button"
              className={clsx(
                "btn !px-3 !py-1.5 !text-[11px] gap-1.5 shrink-0",
                offer.can_trade ? "btn-primary" : "btn-ghost opacity-50",
              )}
              disabled={!offer.can_trade || busy}
              title={offer.can_trade ? "Open 1 lot (65 qty) in the paper book at live ask. Auto-monitored for SL/TP/reversal." : v.reason || "Call is no longer valid for a fresh entry."}
              onClick={buy}
            >
              {busy ? <Loader2 size={12} className="animate-spin" /> : <ShoppingCart size={12} />}
              {busy ? "Buying…" : "Paper Buy"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
