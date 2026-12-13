"use client";

import { Bot, Hand } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { Tip } from "./ui/Bits";

export default function PaperModeToggle({ compact = false }: { compact?: boolean }) {
  const { settings, setPaperMode, daily } = useStore();
  const mode = settings?.paper?.mode || "manual";
  const auto = mode === "autonomous";

  return (
    <Tip
      side="bottom"
      text={auto
        ? "Autonomous paper mode: the backend scans on the saved strategy and places paper orders automatically while the market is open. Switch to Manual to place them yourself."
        : "Manual paper mode: the engine suggests calls, but you decide when to place a paper order."}
    >
      <div className={clsx("inline-flex items-center rounded-lg border border-[var(--color-line)] bg-[#111114] p-0.5", compact ? "text-[10px]" : "text-[11px]")}>
        <button
          onClick={() => setPaperMode("manual")}
          className={clsx("flex items-center gap-1 rounded-md px-2 py-1 font-medium", !auto ? "bg-[#2a2a32] text-[var(--color-fg)]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]")}
        >
          <Hand size={10} /> Manual
        </button>
        <button
          onClick={() => setPaperMode("autonomous")}
          className={clsx("flex items-center gap-1 rounded-md px-2 py-1 font-medium", auto ? "bg-[#ff6b2c] text-[#08080a]" : "text-[var(--color-dim)] hover:text-[var(--color-fg)]")}
        >
          <Bot size={10} /> Auto
        </button>
        {!compact && (
          <span className={clsx("px-1.5 text-[9px] font-semibold uppercase tracking-wider", auto ? "text-[var(--color-up)]" : "text-[var(--color-dim)]")}>
            {daily?.locked ? "LOCKED" : auto ? "PAPER" : ""}
          </span>
        )}
      </div>
    </Tip>
  );
}
