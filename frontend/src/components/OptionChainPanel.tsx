"use client";

import { useMemo, useState } from "react";
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Layers, Target } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Segmented, SectionTitle } from "./ui/Bits";

export default function OptionChainPanel() {
  const { snapshot, setDrawer } = useStore();
  const chain = snapshot?.option_chain;
  const [mode, setMode] = useState<"oi" | "delta">("oi");
  const [radius, setRadius] = useState(5);

  const rows = useMemo(() => {
    if (!chain?.strikes?.length) return [];
    const atm = Number(chain.atm || 0);
    return chain.strikes.filter((s) => Math.abs(s.strike - atm) <= radius * 50);
  }, [chain, radius]);

  const max = useMemo(() => {
    let m = 1;
    rows.forEach((r) => {
      m = Math.max(m, mode === "oi" ? r.ce.oi : Math.abs(r.ce.chg_oi), mode === "oi" ? r.pe.oi : Math.abs(r.pe.chg_oi));
    });
    return m;
  }, [rows, mode]);

  const totals = chain?.totals || {};
  const pcr = chain?.pcr;
  const pcrTone = (pcr ?? 1) >= 1.15 ? "up" : (pcr ?? 1) <= 0.85 ? "down" : "muted";

  return (
    <section className="panel flex flex-col shrink-0 min-h-[210px] max-h-[32vh] overflow-hidden">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-[var(--color-line)] flex-wrap">
        <div className="flex items-center gap-1.5">
          <Layers size={13} className="text-[var(--color-info)]" />
          <span className="text-[12px] font-bold tracking-wide">OPTION CHAIN · OI WALLS</span>
        </div>
        <span className="text-[11px] text-[var(--color-dim)]">Exp {chain?.expiry || "—"} · ATM {fmt.num(chain?.atm, 0)}</span>
        <div className="flex-1" />
        <Chip tone={pcrTone as any}>PCR {fmt.num(pcr, 3)} {chain?.pcr_change != null && `(${chain.pcr_change > 0 ? "+" : ""}${fmt.num(chain.pcr_change, 3)})`}</Chip>
        <Chip tone="violet">MAX PAIN {fmt.num(chain?.max_pain, 0)}</Chip>
        <Chip tone="muted">{chain?.quadrants?.dominant?.replaceAll("_", " ") || "—"}</Chip>
        <Segmented size="xs" value={mode} onChange={(v) => setMode(v as any)} options={[{ value: "oi", label: "TOTAL OI" }, { value: "delta", label: "Δ OI" }]} />
        <Segmented size="xs" value={String(radius)} onChange={(v) => setRadius(Number(v))} options={[{ value: "5", label: "±5" }, { value: "8", label: "±8" }, { value: "10", label: "±10" }]} />
      </div>

      <div className="grid grid-cols-[1fr_78px_1fr] px-3 py-1 text-[10.5px] uppercase tracking-wider text-[var(--color-dim)] border-b border-[var(--color-line)]">
        <div className="flex justify-between"><span>CALL OI</span><span className="text-[var(--color-dim)]">ΔOI</span></div>
        <div className="text-center">STRIKE</div>
        <div className="flex justify-between"><span className="text-[var(--color-dim)]">ΔOI</span><span>PUT OI</span></div>
      </div>

      <div className="overflow-y-auto flex-1">
        {rows.map((r) => {
          const isAtm = r.strike === chain?.atm;
          const ceVal = mode === "oi" ? r.ce.oi : Math.abs(r.ce.chg_oi);
          const peVal = mode === "oi" ? r.pe.oi : Math.abs(r.pe.chg_oi);
          const ceWall = r.strike === chain?.walls?.resistance_strike;
          const peWall = r.strike === chain?.walls?.support_strike;
          return (
            <div
              key={r.strike}
              className={clsx(
                "grid grid-cols-[1fr_78px_1fr] items-center px-3 py-[2.5px] border-b border-[#1e1e24]/70 text-[11px] num hover:bg-[#1e1e24]/80",
                isAtm && "bg-[#1e1e24]",
              )}
            >
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="w-[46px] text-right text-[var(--color-muted)]">{fmt.compact(r.ce.oi)}</span>
                <div className="flex-1 h-[9px] bg-[#111114] rounded-sm overflow-hidden flex justify-end">
                  <div className="h-full rounded-sm bg-gradient-to-l from-[#ef4444] to-[#7f1d1d]" style={{ width: `${Math.max(2, (ceVal / max) * 100)}%` }} />
                </div>
                <span className={clsx("w-[46px] text-right text-[11px]", r.ce.chg_oi >= 0 ? "text-[#f87171]" : "text-[var(--color-up)]")}>
                  {r.ce.chg_oi > 0 ? "+" : ""}{fmt.compact(r.ce.chg_oi)}
                </span>
              </div>
              <div className={clsx("text-center font-semibold flex items-center justify-center gap-0.5", isAtm ? "text-[var(--color-warn)]" : "text-[var(--color-fg)]")}>
                {isAtm && <Target size={8} />}{r.strike}
                {ceWall && <span className="w-1 h-1 rounded-full bg-[#ef4444]" />}
                {peWall && <span className="w-1 h-1 rounded-full bg-[#22c55e]" />}
              </div>
              <div className="flex items-center gap-1.5 min-w-0">
                <span className={clsx("w-[46px] text-left text-[11px]", r.pe.chg_oi >= 0 ? "text-[#86efac]" : "text-[#f87171]")}>
                  {r.pe.chg_oi > 0 ? "+" : ""}{fmt.compact(r.pe.chg_oi)}
                </span>
                <div className="flex-1 h-[9px] bg-[#111114] rounded-sm overflow-hidden">
                  <div className="h-full rounded-sm bg-gradient-to-r from-[#22c55e] to-[#166534]" style={{ width: `${Math.max(2, (peVal / max) * 100)}%` }} />
                </div>
                <span className="w-[46px] text-left text-[var(--color-muted)]">{fmt.compact(r.pe.oi)}</span>
              </div>
            </div>
          );
        })}
        {!rows.length && <div className="p-4 text-center text-[11.5px] text-[var(--color-dim)]">Option chain unavailable.</div>}
      </div>

      <div className="flex items-center gap-2 px-3 py-1.5 border-t border-[var(--color-line)] text-[11px] flex-wrap">
        <Chip tone="down"><ArrowUpRight size={9} /> CE WALL {fmt.num(chain?.walls?.resistance_strike, 0)} · {fmt.compact(chain?.walls?.resistance_oi)}</Chip>
        <Chip tone="up"><ArrowDownRight size={9} /> PE WALL {fmt.num(chain?.walls?.support_strike, 0)} · {fmt.compact(chain?.walls?.support_oi)}</Chip>
        <span className="text-[var(--color-dim)]">CE OI {fmt.compact(totals.ce_oi)} · PE OI {fmt.compact(totals.pe_oi)} · ΔCE {fmt.compact(totals.ce_chg_oi)} · ΔPE {fmt.compact(totals.pe_chg_oi)}</span>
        <div className="flex-1" />
        <button className="text-[11px] text-[var(--color-info)] hover:underline" onClick={() => setDrawer(true, "lab")}>Explain attribution →</button>
      </div>
    </section>
  );
}
