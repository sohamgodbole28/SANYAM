"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowDownRight, ArrowUpRight, Loader2, ShoppingCart, ShieldAlert } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, SectionTitle, Tip } from "./ui/Bits";

export default function ManualPaperTicket({ onDone, compact = false }: { onDone?: () => void; compact?: boolean }) {
  const { snapshot, settings, daily, paperAccount, placePaperOrder } = useStore();
  const chain: any = snapshot?.option_chain;
  const rows = useMemo(() => {
    const raw = Array.isArray(chain?.strikes) ? [...chain.strikes] : [];
    return raw.filter((r: any) => Number(r?.strike) > 0).sort((a: any, b: any) => Number(a.strike) - Number(b.strike));
  }, [chain?.strikes]);
  const atm = Number(chain?.atm || Math.round(Number(snapshot?.spot?.price || 0) / 50) * 50 || 0);
  const [optionType, setOptionType] = useState<"CE" | "PE">("CE");
  const [strike, setStrike] = useState<number | "">("");
  const [lots, setLots] = useState(1);
  const [slPts, setSlPts] = useState(15);
  const [tpPts, setTpPts] = useState(20);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!rows.length) return;
    if (strike === "" || !rows.some((r: any) => Number(r.strike) === Number(strike))) {
      const nearest = rows.reduce((best: any, r: any) => Math.abs(Number(r.strike) - atm) < Math.abs(Number(best.strike) - atm) ? r : best, rows[0]);
      setStrike(Number(nearest.strike));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows.length, atm]);

  const row: any = rows.find((r: any) => Number(r.strike) === Number(strike));
  const leg: any = row ? row[optionType === "CE" ? "ce" : "pe"] : null;
  const ask = Number(leg?.ask || 0);
  const bid = Number(leg?.bid || 0);
  const ltp = Number(leg?.ltp || ask || 0);
  const premium = ask || ltp;
  const lotSize = 65;
  const qty = lotSize * Math.max(1, Number(lots) || 1);
  const maxOpen = Math.max(1, Number((settings?.risk as any)?.max_open_positions || 1));
  const openCount = paperAccount?.open_positions ?? 0;
  const feedOk = !!snapshot?.meta?.feed_health?.ok && !snapshot?.meta?.stale;
  const marketOpen = !!snapshot?.session?.market_open;
  const quoteOk = !!(row && leg && ask > 0 && bid > 0);
  const blockReason =
    !marketOpen ? "Market is closed — manual paper orders require an open session." :
    !chain?.available || !rows.length ? "Option chain is unavailable — refresh data / Upstox token first." :
    !feedOk ? "Live feed is stale/unavailable — refresh the Upstox token in Settings → Data." :
    !!daily?.locked ? (daily?.reason_label || "Daily paper entries are locked.") :
    openCount >= maxOpen ? `Maximum open paper positions reached (${maxOpen}). Close a position or raise the limit in Settings.` :
    !quoteOk ? "No executable two-sided bid/ask for this strike/type." : "";
  const canSubmit = !blockReason && !busy;

  async function submit() {
    if (!canSubmit || !row) return;
    setBusy(true);
    const entry = ask || ltp;
    const sl = slPts > 0 ? Math.max(0.05, Math.round((entry - slPts) * 20) / 20) : undefined;
    const tp = tpPts > 0 ? Math.round((entry + tpPts) * 20) / 20 : undefined;
    const res = await placePaperOrder({
      side: "BUY", qty, strike: Number(strike), option_type: optionType,
      order_type: "MARKET", sl, tp,
    });
    setBusy(false);
    if (res) onDone?.();
  }

  const estCost = premium * qty;

  return (
    <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <SectionTitle hint="Buy any CE/PE strike manually in the paper book. Fill is simulated at ask + one tick slippage; no real order is sent.">
          Manual paper order
        </SectionTitle>
        <div className="flex items-center gap-1.5">
          <Chip tone="info">PAPER ONLY</Chip>
          {chain?.expiry && <Chip tone="muted">EXP {chain.expiry}</Chip>}
        </div>
      </div>

      <div className={clsx("grid gap-3", compact ? "grid-cols-1" : "grid-cols-1 lg:grid-cols-[1.4fr_1fr]")}>
        <div className="space-y-2">
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setOptionType("CE")}
              className={clsx(
                "rounded-lg border px-3 py-2.5 flex items-center justify-center gap-2 text-[12px] font-bold transition-colors",
                optionType === "CE" ? "border-[#245233] bg-[#12251a] text-[var(--color-up)]" : "border-[var(--color-line)] bg-[#0b0b0e] text-[var(--color-muted)] hover:border-[#245233]",
              )}
            >
              <ArrowUpRight size={15} /> BUY CALL (CE)
            </button>
            <button
              type="button"
              onClick={() => setOptionType("PE")}
              className={clsx(
                "rounded-lg border px-3 py-2.5 flex items-center justify-center gap-2 text-[12px] font-bold transition-colors",
                optionType === "PE" ? "border-[#5a2a2e] bg-[#2a1416] text-[var(--color-down)]" : "border-[var(--color-line)] bg-[#0b0b0e] text-[var(--color-muted)] hover:border-[#5a2a2e]",
              )}
            >
              <ArrowDownRight size={15} /> BUY PUT (PE)
            </button>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            <label className="block md:col-span-2">
              <span className="label">Strike</span>
              <select
                className="select mt-1 !py-1.5 !text-[11.5px]"
                value={strike === "" ? "" : String(strike)}
                onChange={(e) => setStrike(Number(e.target.value))}
                disabled={!rows.length}
              >
                {!rows.length && <option value="">No strikes available</option>}
                {rows.map((r: any) => {
                  const k = Number(r.strike);
                  return <option key={k} value={k}>{k}{k === atm ? " · ATM" : ""}</option>;
                })}
              </select>
            </label>
            <label className="block">
              <span className="label">Lots</span>
              <input
                type="number" min={1} max={10} className="input num mt-1 !py-1.5 !text-[11.5px]"
                value={lots}
                onChange={(e) => setLots(Math.max(1, Math.min(10, Math.floor(Number(e.target.value) || 1))))}
              />
            </label>
            <label className="block">
              <span className="label">Qty</span>
              <div className="input num mt-1 !py-1.5 !text-[11.5px] text-[var(--color-muted)]">{qty}</div>
            </label>
            <label className="block">
              <span className="label">Stop loss</span>
              <input type="number" min={0} step={1} className="input num mt-1 !py-1.5 !text-[11.5px]" value={slPts} onChange={(e) => setSlPts(Math.max(0, Number(e.target.value) || 0))} />
            </label>
            <label className="block">
              <span className="label">Target</span>
              <input type="number" min={0} step={1} className="input num mt-1 !py-1.5 !text-[11.5px]" value={tpPts} onChange={(e) => setTpPts(Math.max(0, Number(e.target.value) || 0))} />
            </label>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5 flex flex-col justify-between gap-2">
          <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px] num">
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">Ask</span><span className="font-semibold">₹{premium ? fmt.num(premium, 2) : "—"}</span></div>
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">Bid</span><span>₹{bid ? fmt.num(bid, 2) : "—"}</span></div>
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">Spread</span><span>{leg?.spread_pct != null ? `${fmt.num(leg.spread_pct, 2)}%` : "—"}</span></div>
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">Delta</span><span>{leg?.delta != null ? fmt.num(leg.delta, 2) : "—"}</span></div>
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">SL / TP</span><span>{premium ? `₹${fmt.num(Math.max(0.05, premium - slPts), 2)} / ₹${fmt.num(premium + tpPts, 2)}` : "—"}</span></div>
            <div className="flex justify-between"><span className="text-[var(--color-dim)]">Est. cost</span><span>{premium ? fmt.inr(estCost) : "—"}</span></div>
          </div>
          {blockReason ? (
            <div className="flex items-start gap-1.5 rounded-md border border-[#5a3a22] bg-[#1a1712] px-2 py-1.5 text-[10px] leading-snug text-[var(--color-warn)]">
              <ShieldAlert size={11} className="mt-0.5 shrink-0" /> {blockReason}
            </div>
          ) : (
            <div className="text-[9.5px] leading-snug text-[var(--color-dim)]">
              Market order fills at ask + one tick. SL/TP levels are editable. Open {openCount}/{maxOpen}.
            </div>
          )}
          <Tip text={blockReason || `Simulate BUY ${qty} qty of NIFTY ${strike || ""} ${optionType} at market. This affects only the paper book.`} side="top">
            <button className="btn btn-primary w-full !text-[12px]" onClick={submit} disabled={!canSubmit}>
              {busy ? <Loader2 size={12} className="animate-spin" /> : <ShoppingCart size={12} />}
              Buy {optionType} · {strike || "—"} · Paper
            </button>
          </Tip>
        </div>
      </div>
    </div>
  );
}
