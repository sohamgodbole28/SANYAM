"use client";

import clsx from "clsx";
import { Info } from "lucide-react";
import type { ReactNode } from "react";

export type Tone = "up" | "down" | "warn" | "info" | "muted" | "violet" | "sky";

const tones: Record<Tone, string> = {
  up: "text-[var(--color-up)] bg-[#12251a] border-[#245233]",
  down: "text-[var(--color-down)] bg-[#2a1416] border-[#5a2a2e]",
  warn: "text-[var(--color-warn)] bg-[#2a1a10] border-[#4a3418]",
  info: "text-[var(--color-info)] bg-[#1e1e24] border-[#5a3a22]",
  muted: "text-[var(--color-muted)] bg-[#17171b] border-[#3a3a45]",
  violet: "text-[var(--color-violet)] bg-[#2a1a10] border-[#5a3a22]",
  sky: "text-[#7dd3fc] bg-[#0b2238] border-[#1e4e78]",
};

export function Chip({ tone = "muted", children, className, style, title }: { tone?: Tone; children: ReactNode; className?: string; style?: any; title?: string }) {
  return <span className={clsx("chip", tones[tone], className)} style={style} title={title}>{children}</span>;
}

export function Dot({ tone = "muted", pulse = false }: { tone?: Tone; pulse?: boolean }) {
  const colors: Record<Tone, string> = {
    up: "#22c55e", down: "#ef4444", warn: "#ff8a3d", info: "#d4d4d8", muted: "#85858f", violet: "#ff8a3d", sky: "#38bdf8",
  };
  return <span className={clsx("dot", pulse && "live-dot")} style={{ background: colors[tone], boxShadow: `0 0 8px ${colors[tone]}88` }} />;
}

export function Stat({ label, value, sub, accent, mono = true, className }: {
  label: string; value: ReactNode; sub?: ReactNode; accent?: string; mono?: boolean; className?: string;
}) {
  return (
    <div className={clsx("min-w-[74px]", className)}>
      <div className="label">{label}</div>
      <div className={clsx("text-[15px] font-semibold leading-tight mt-0.5", mono && "num", accent)}>{value}</div>
      {sub != null && <div className="text-[11px] text-[var(--color-dim)] mt-0.5 num">{sub}</div>}
    </div>
  );
}

export function Progress({ value, max, tone = "up", height = 6 }: { value: number; max: number; tone?: Tone; height?: number }) {
  const pct = Math.max(0, Math.min(100, max > 0 ? (Math.abs(value) / max) * 100 : 0));
  const colors: Record<Tone, string> = {
    up: "#22c55e", down: "#ef4444", warn: "#ff8a3d", info: "#d4d4d8", muted: "#85858f", violet: "#ff8a3d", sky: "#38bdf8",
  };
  return (
    <div className="w-full rounded-full bg-[#1e1e24] overflow-hidden" style={{ height }}>
      <div className="h-full rounded-full transition-all duration-500" style={{ width: `${pct}%`, background: colors[tone] }} />
    </div>
  );
}

export function Segmented<T extends string>({ options, value, onChange, size = "sm" }: {
  options: { value: T; label: ReactNode; disabled?: boolean }[];
  value: T; onChange: (v: T) => void; size?: "sm" | "xs";
}) {
  return (
    <div className="inline-flex rounded-md border border-[var(--color-line)] bg-[#0b0b0e] p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          disabled={o.disabled}
          onClick={() => onChange(o.value)}
          className={clsx(
            "rounded-[5px] font-semibold transition-colors disabled:opacity-40",
            size === "xs" ? "px-1.5 py-0.5 text-[11px]" : "px-2 py-1 text-[11.5px]",
            value === o.value
              ? "bg-[#2a2a32] text-white shadow-sm"
              : "text-[var(--color-muted)] hover:text-white",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function SectionTitle({ children, right, hint }: { children: ReactNode; right?: ReactNode; hint?: string }) {
  return (
    <div className="flex items-center justify-between gap-2 mb-2">
      <div className="label flex items-center gap-1.5">{children}{hint && <Hint text={hint} />}</div>
      {right}
    </div>
  );
}

export function Spinner({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className="animate-spin">
      <circle cx="12" cy="12" r="9" stroke="#3a3a45" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="#22c55e" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function KV({ k, v, tone }: { k: string; v: ReactNode; tone?: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2 py-[3px]">
      <span className="text-[11.5px] text-[var(--color-dim)]">{k}</span>
      <span className={clsx("text-[12px] num font-medium", tone)}>{v}</span>
    </div>
  );
}

export function Tip({ text, children, side = "top", className }: {
  text: string;
  children: ReactNode;
  side?: "top" | "bottom" | "left" | "right";
  className?: string;
}) {
  const pos =
    side === "bottom" ? "top-full mt-2 left-1/2 -translate-x-1/2"
      : side === "left" ? "right-full mr-2 top-1/2 -translate-y-1/2"
        : side === "right" ? "left-full ml-2 top-1/2 -translate-y-1/2"
          : "bottom-full mb-2 left-1/2 -translate-x-1/2";
  return (
    <span className={clsx("relative inline-flex group/tip", className)}>
      {children}
      <span
        role="tooltip"
        className={clsx(
          "pointer-events-none absolute z-[90] w-max max-w-[250px] rounded-lg border border-[var(--color-line2)] bg-[#1e1e24] px-2.5 py-1.5 text-[11px] font-medium leading-snug normal-case tracking-normal text-[var(--color-fg)] opacity-0 shadow-[0_16px_36px_-18px_#000] transition-opacity duration-150 group-hover/tip:opacity-100",
          pos,
        )}
      >
        {text}
      </span>
    </span>
  );
}

export function Hint({ text, side = "top" }: { text: string; side?: "top" | "bottom" | "left" | "right" }) {
  return (
    <Tip text={text} side={side}>
      <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-[var(--color-line2)] text-[var(--color-dim)] hover:text-[var(--color-gold)]">
        <Info size={9} />
      </span>
    </Tip>
  );
}
