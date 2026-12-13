"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, Pause, Play, RefreshCw, ScrollText } from "lucide-react";
import clsx from "clsx";
import { api, fmt } from "@/lib/api";
import { useStore } from "@/lib/store";
import { Chip, SectionTitle, Spinner, Stat, Tip } from "./ui/Bits";

type Kind = "decisions" | "orders" | "feed" | "events";

const KINDS: { id: Kind; label: string; hint: string }[] = [
  { id: "decisions", label: "Decisions", hint: "Every scan: the action, setup, contract, confluence and reason for a WAIT or skip." },
  { id: "orders", label: "Orders", hint: "Every simulated BUY and SELL with fill price, charges and realized P&L." },
  { id: "feed", label: "Market feed", hint: "The live snapshot used for each decision: spot, VIX, PCR, max pain, session and feed health." },
  { id: "events", label: "Events", hint: "Session lifecycle, mode changes, wallet changes, autonomous entries and errors." },
];

export default function PaperSessionLogs() {
  const { paperSession, paperSessions, fetchPaperSession } = useStore();
  const istToday = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
  const latestDay = paperSession?.date || istToday;
  const [day, setDay] = useState(latestDay);
  const [kind, setKind] = useState<Kind>("decisions");
  const [logs, setLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [live, setLive] = useState(true);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const days = useMemo(() => {
    const set = new Set<string>();
    set.add(istToday);
    set.add(latestDay);
    (paperSessions || []).forEach((s) => set.add(s.date));
    return Array.from(set).sort().reverse();
  }, [paperSessions, istToday, latestDay]);

  useEffect(() => {
    if (!days.includes(day)) setDay(latestDay);
  }, [days, day, latestDay]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.paperSessionLogs(day, kind, 500);
      setLogs(res.logs || []);
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setLoading(false);
    }
  }, [day, kind]);

  useEffect(() => {
    load();
    fetchPaperSession();
  }, [load, fetchPaperSession]);

  useEffect(() => {
    if (!live) return;
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [live, load]);

  const selected = (paperSession?.date === day ? paperSession : null)
    || (paperSessions || []).find((s) => s.date === day)
    || null;
  const currentKind = KINDS.find((k) => k.id === kind)!;

  function download() {
    const blob = new Blob([logs.map((l) => JSON.stringify(l)).join("\n")], { type: "application/x-ndjson" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `sanyam-${day}-${kind}.jsonl`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 space-y-3">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <div className="flex items-center gap-2">
              <ScrollText size={14} className="text-[var(--color-orange)]" />
              <span className="text-[12px] font-semibold tracking-wide">DAY-WISE SESSION LOG</span>
              <Chip tone={selected?.status === "closed" ? "muted" : "up"}>{selected?.status || "no session"}</Chip>
              {live && <Chip tone="info">LIVE</Chip>}
            </div>
            <div className="text-[10.5px] text-[var(--color-dim)] mt-1">
              Every feed snapshot, decision, order and event is appended to <span className="num">data/sessions/{day}/</span>.
            </div>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <select className="select !w-auto !py-1.5 !text-[10.5px]" value={day} onChange={(e) => setDay(e.target.value)} title="Choose a paper session day.">
              {days.map((d) => (
                <option key={d} value={d}>
                  {d}{d === istToday ? " (today)" : d === latestDay ? " (latest)" : ""}
                </option>
              ))}
            </select>
            <Tip text={live ? "Pause auto-refresh." : "Resume auto-refresh every 8 seconds."}>
              <button className="btn btn-ghost !px-2 !py-1.5 !text-[10.5px]" onClick={() => setLive((v) => !v)}>
                {live ? <Pause size={11} /> : <Play size={11} />} {live ? "Pause" : "Live"}
              </button>
            </Tip>
            <Tip text="Reload this day's log now.">
              <button className="btn !px-2 !py-1.5 !text-[10.5px]" onClick={load} disabled={loading}>
                {loading ? <Spinner size={11} /> : <RefreshCw size={11} />} Reload
              </button>
            </Tip>
            <Tip text="Download this log as JSONL for offline review.">
              <button className="btn !px-2 !py-1.5 !text-[10.5px]" onClick={download} disabled={!logs.length}>
                <Download size={11} /> Export
              </button>
            </Tip>
          </div>
        </div>

        {selected && (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
            <Stat label="Wallet" value={fmt.inr(selected.starting_cash)} />
            <Stat label="Equity" value={fmt.inr(selected.current_equity ?? selected.ending_equity ?? selected.starting_cash)} accent="text-[var(--color-up)]" />
            <Stat label="Day P&L" value={fmt.inr(selected.day_pnl ?? selected.current_realized ?? selected.realized_pnl)} accent={Number(selected.day_pnl ?? selected.current_realized ?? selected.realized_pnl ?? 0) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]"} sub={`realized ${fmt.inr(selected.current_realized ?? selected.realized_pnl ?? 0)}`} />
            <Stat label="Trades" value={String(selected.trades ?? 0)} sub={`open ${selected.open_positions ?? 0}`} />
            <Stat label="Mode" value={selected.mode === "autonomous" ? "AUTO" : "MANUAL"} />
            <Stat label="Wallet rule" value={selected.wallet_mode === "continue" ? "CONTINUE" : "NEW FUND"} />
          </div>
        )}

        <div className="flex items-center gap-1 flex-wrap">
          {KINDS.map((k) => (
            <Tip key={k.id} text={k.hint} side="bottom">
              <button
                onClick={() => setKind(k.id)}
                className={clsx(
                  "rounded-md px-3 py-1.5 text-[11px] font-medium border transition-colors",
                  kind === k.id
                    ? "bg-[#ff6b2c] text-[#08080a] border-[#ff6b2c]"
                    : "bg-[#0b0b0e] text-[var(--color-muted)] border-[var(--color-line)] hover:text-[var(--color-fg)]",
                )}
              >
                {k.label}
              </button>
            </Tip>
          ))}
          <span className="ml-1 text-[10px] text-[var(--color-dim)]">{currentKind.hint}</span>
          <div className="flex-1" />
          <span className="text-[10px] text-[var(--color-dim)] num">{logs.length} rows</span>
        </div>
      </div>

      {error && <div className="rounded-lg border border-[#5a2a2e] bg-[#2a1416] px-3 py-2 text-[11px] text-[var(--color-down)]">{error}</div>}

      <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 overflow-x-auto">
        <SectionTitle hint={currentKind.hint} right={<span className="text-[10px] text-[var(--color-dim)] num">{day}</span>}>
          {currentKind.label}
        </SectionTitle>

        {!logs.length && !loading && (
          <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-6 text-center text-[11px] text-[var(--color-dim)]">
            Nothing logged for this day yet. The log fills automatically while the engine scans.
          </div>
        )}

        {kind === "decisions" && !!logs.length && (
          <table className="grid-table">
            <thead><tr><th className="!text-left">Time</th><th className="!text-left">Action</th><th className="!text-left">Setup</th><th className="!text-left">Contract</th><th>Conf</th><th className="!text-left">Confluence</th><th className="!text-left">Why / skip</th></tr></thead>
            <tbody>
              {logs.slice().reverse().map((l, i) => (
                <tr key={i} className="cursor-pointer" onClick={() => setExpanded(expanded === i ? null : i)}>
                  <td className="!text-left num text-[var(--color-muted)]">{String(l.ts || "").slice(11, 19)}</td>
                  <td className="!text-left">
                    <Chip tone={String(l.action || "").startsWith("BUY") ? "up" : String(l.action || "").startsWith("SELL") ? "down" : "muted"}>{l.action || "—"}</Chip>
                    {l.origin === "autonomous" && <span className="ml-1 text-[9px] text-[var(--color-orange)]">AUTO</span>}
                  </td>
                  <td className="!text-left text-[var(--color-muted)]">{l.setup || "—"}</td>
                  <td className="!text-left">{l.contract || "—"}</td>
                  <td className="num">{l.confidence ?? "—"}</td>
                  <td className="!text-left num">{l.confluence?.tier ? `${l.confluence.tier} ${l.confluence.passed}/${l.confluence.total}` : "—"}</td>
                  <td className="!text-left text-[var(--color-dim)] max-w-[300px] truncate">{l.skip_reason || l.no_trade_reasons?.[0] || l.warnings?.[0] || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {kind === "orders" && !!logs.length && (
          <table className="grid-table">
            <thead><tr><th className="!text-left">Time</th><th className="!text-left">Side</th><th className="!text-left">Contract</th><th>Qty</th><th>Price</th><th>Charges</th><th>P&L</th><th className="!text-left">Reason</th></tr></thead>
            <tbody>
              {logs.slice().reverse().map((l, i) => (
                <tr key={i}>
                  <td className="!text-left num text-[var(--color-muted)]">{String(l.ts || "").slice(11, 19)}</td>
                  <td className="!text-left"><Chip tone={l.side === "BUY" ? "up" : "down"}>{l.side}</Chip></td>
                  <td className="!text-left">{l.contract || "—"}</td>
                  <td className="num">{l.qty ?? "—"}</td>
                  <td className="num">{l.price != null ? `₹${fmt.num(l.price, 2)}` : "—"}</td>
                  <td className="num">{l.charges != null ? `₹${fmt.num(l.charges, 2)}` : "—"}</td>
                  <td className={clsx("num", Number(l.pnl || 0) >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{l.pnl != null ? fmt.inr(l.pnl) : "—"}</td>
                  <td className="!text-left text-[var(--color-dim)]">{l.reason || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {kind === "feed" && !!logs.length && (
          <table className="grid-table">
            <thead><tr><th className="!text-left">Time</th><th>Spot</th><th>VIX</th><th>PCR</th><th>Max pain</th><th className="!text-left">Session</th><th className="!text-left">Source</th><th className="!text-left">Action</th></tr></thead>
            <tbody>
              {logs.slice().reverse().map((l, i) => {
                const m = l.market || {};
                return (
                  <tr key={i}>
                    <td className="!text-left num text-[var(--color-muted)]">{String(l.ts || "").slice(11, 19)}</td>
                    <td className="num">{m.spot != null ? fmt.num(m.spot, 2) : "—"}</td>
                    <td className="num">{m.vix != null ? fmt.num(m.vix, 2) : "—"}</td>
                    <td className="num">{m.pcr != null ? fmt.num(m.pcr, 3) : "—"}</td>
                    <td className="num">{m.max_pain != null ? fmt.num(m.max_pain, 0) : "—"}</td>
                    <td className="!text-left text-[var(--color-muted)]">{m.session || "—"}</td>
                    <td className="!text-left">
                      <Chip tone={m.stale ? "down" : m.simulated ? "warn" : "info"}>{m.stale ? "STALE" : m.simulated ? "SIM" : (m.source || "—")}</Chip>
                    </td>
                    <td className="!text-left">{l.action || "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}

        {kind === "events" && !!logs.length && (
          <table className="grid-table">
            <thead><tr><th className="!text-left">Time</th><th className="!text-left">Event</th><th className="!text-left">Detail</th></tr></thead>
            <tbody>
              {logs.slice().reverse().map((l, i) => (
                <tr key={i}>
                  <td className="!text-left num text-[var(--color-muted)]">{String(l.ts || "").slice(11, 19)}</td>
                  <td className="!text-left"><Chip tone={String(l.event || "").includes("error") ? "down" : String(l.event || "").includes("entry") ? "up" : "muted"}>{l.event || "—"}</Chip></td>
                  <td className="!text-left text-[var(--color-dim)]">{l.detail || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {kind === "decisions" && expanded != null && logs.slice().reverse()[expanded] && (
        <div className="rounded-xl border border-[var(--color-line)] bg-[#0b0b0e] p-3">
          <div className="flex items-center justify-between">
            <SectionTitle hint="Full decision record, including the market context that produced it.">Decision detail</SectionTitle>
            <button className="btn btn-ghost !px-2 !py-1 !text-[10px]" onClick={() => setExpanded(null)}>Close</button>
          </div>
          <pre className="text-[10px] leading-relaxed text-[var(--color-muted)] overflow-x-auto whitespace-pre-wrap">
            {JSON.stringify(logs.slice().reverse()[expanded], null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
