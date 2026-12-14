"use client";

import { ArrowUpRight, Ban, CheckCircle2, Crosshair, ShieldAlert } from "lucide-react";
import clsx from "clsx";
import { fmt } from "@/lib/api";
import { Chip, SectionTitle } from "./ui/Bits";

const STATE: Record<string, { label: string; tone: any; icon: any }> = {
  actionable: { label: "ACTIONABLE", tone: "up", icon: <CheckCircle2 size={10} /> },
  waiting: { label: "WAITING FOR TRIGGER", tone: "info", icon: <Crosshair size={10} /> },
  blocked: { label: "BLOCKED", tone: "warn", icon: <Ban size={10} /> },
  preopen: { label: "PRE-OPEN", tone: "muted", icon: <Ban size={10} /> },
};

export default function HypothesisCard({ h }: { h: any }) {
  if (!h) return null;
  const state = STATE[h.state] || STATE.waiting;
  return (
    <div className="rounded-lg border border-[#5a3a22] bg-[#1a1712] p-2.5 space-y-2">
      <div className="flex items-center gap-2 flex-wrap">
        <SectionTitle>Trade hypothesis</SectionTitle>
        <Chip tone={state.tone}>{state.icon} {state.label}</Chip>
        {h.direction && <Chip tone={h.direction === "bullish" ? "up" : "down"}>{String(h.direction).toUpperCase()}</Chip>}
      </div>
      <div className="text-[11px] leading-snug text-[var(--color-muted)]">{h.headline}</div>

      {h.trigger && (
        <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px]">
          <div className="flex justify-between"><span className="text-[var(--color-dim)]">Trigger</span><span className="num text-right">{h.trigger.name} {fmt.num(h.trigger.price, 2)}</span></div>
          <div className="flex justify-between"><span className="text-[var(--color-dim)]">Distance</span><span className="num text-right">{fmt.num(h.trigger.distance_points, 0)} pts · {fmt.num(h.trigger.distance_pct, 2)}%</span></div>
          {h.target && <div className="flex justify-between"><span className="text-[var(--color-dim)]">First target</span><span className="num text-right">{h.target.name} {fmt.num(h.target.price, 2)}</span></div>}
          <div className="flex justify-between"><span className="text-[var(--color-dim)]">Spot</span><span className="num text-right">{fmt.num(h.spot, 2)}</span></div>
        </div>
      )}

      {h.alternate?.trigger && (
        <div className="rounded border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5 text-[9.5px] text-[var(--color-muted)]">
          <b className={h.alternate.direction === "bullish" ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>
            Alternate {h.alternate.direction}:
          </b>{" "}
          {h.alternate.trigger.condition} {fmt.num(h.alternate.trigger.price, 2)}
          {h.alternate.target ? ` · first target ${h.alternate.target.name} ${fmt.num(h.alternate.target.price, 2)}` : ""}
        </div>
      )}

      {!!(h.needs || []).length && (
        <div>
          <div className="label flex items-center gap-1"><ArrowUpRight size={9} /> What must happen to trigger</div>
          <div className="space-y-1 mt-1">
            {h.needs.map((x: string, i: number) => (
              <div key={i} className="flex gap-1.5 text-[10px] leading-snug text-[var(--color-muted)]">
                <span className="mt-[5px] w-1 h-1 rounded-full bg-[var(--color-orange)] shrink-0" />
                <span>{x}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {!!(h.success_path || []).length && (
        <div>
          <div className="label flex items-center gap-1"><Crosshair size={9} /> If it triggers</div>
          <div className="space-y-1 mt-1">
            {h.success_path.map((x: string, i: number) => (
              <div key={i} className="flex gap-1.5 text-[10px] leading-snug text-[var(--color-muted)]">
                <span className="num text-[var(--color-dim)]">{i + 1}.</span>
                <span>{x}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {h.invalidation && (
        <div className="rounded border border-[#5a2a2e] bg-[#2a1416] px-2 py-1.5 text-[9.5px] leading-snug text-[#f87171]">
          <b className="inline-flex items-center gap-1"><ShieldAlert size={9} /> Invalidation:</b> {h.invalidation}
        </div>
      )}
    </div>
  );
}
