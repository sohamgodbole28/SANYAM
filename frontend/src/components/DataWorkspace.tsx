"use client";

import { useEffect, useRef, useState } from "react";
import {
  CalendarDays, Database, FileJson, FlaskConical, Link2, Play, RefreshCw, Trash2, Upload, WifiOff,
} from "lucide-react";
import { toast } from "sonner";
import { useStore } from "@/lib/store";
import { Chip, Hint, SectionTitle, Spinner } from "./ui/Bits";

function toBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

const PROFILES: Record<string, { label: string; patch: any }> = {
  baseline: { label: "Baseline", patch: { context_mode: false, min_confluence: 6 } },
  balanced: { label: "Balanced", patch: { context_mode: true, min_confluence: 8 } },
  loss_control: { label: "Loss-control", patch: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 22 } },
  max_profit: { label: "Max-profit", patch: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 25 } },
};

export default function DataWorkspace({ onPractice }: { onPractice?: () => void }) {
  const {
    snapshot, datasets, loadingDatasets, importingDataset, fetchDatasets,
    importDataset, importDatasetUrl, fetchYahooDataset, fetchUpstoxDataset, deleteDataset,
    runDatasetPractice, loadDatasetChart, loadingPractice, setView, settings,
  } = useStore();
  const today = snapshot?.meta.trading_date || new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [optionFile, setOptionFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [priorHigh, setPriorHigh] = useState("");
  const [priorLow, setPriorLow] = useState("");
  const [priorClose, setPriorClose] = useState("");
  const [vix, setVix] = useState("");
  const [profile, setProfile] = useState("max_profit");
  const input = useRef<HTMLInputElement>(null);
  const optionInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!datasets.length) fetchDatasets();
  }, [datasets.length, fetchDatasets]);

  const sorted = [...datasets].sort((a, b) => b.date.localeCompare(a.date));
  const real = datasets.filter((d) => String(d.source).includes("yahoo") || d.source === "yfinance").length;
  const chains = datasets.filter((d) => d.option_intraday).length;
  const avgQuality = datasets.length
    ? Math.round(datasets.reduce((n, d) => n + Number(d.quality?.score || 0), 0) / datasets.length)
    : 0;

  async function importFile() {
    if (!file) {
      toast.error("Choose a CSV/JSON/ZIP file first");
      return;
    }
    if (file.size > 15 * 1024 * 1024) {
      toast.error("File is larger than 15 MB");
      return;
    }
    try {
      const buf = await file.arrayBuffer();
      const optBuf = optionFile ? await optionFile.arrayBuffer() : null;
      await importDataset({
        name: name || file.name,
        date,
        filename: file.name,
        content_base64: toBase64(buf),
        options_base64: optBuf ? toBase64(optBuf) : undefined,
        options_filename: optionFile?.name,
        prior_high: priorHigh ? Number(priorHigh) : undefined,
        prior_low: priorLow ? Number(priorLow) : undefined,
        prior_close: priorClose ? Number(priorClose) : undefined,
        vix: vix ? Number(vix) : undefined,
      });
      setFile(null);
      setOptionFile(null);
      if (input.current) input.current.value = "";
      if (optionInput.current) optionInput.current.value = "";
    } catch {}
  }

  async function importUrl() {
    if (!url.trim()) {
      toast.error("Paste a CSV/JSON download URL");
      return;
    }
    try {
      await importDatasetUrl({
        url: url.trim(), name: name || undefined, date,
        prior_high: priorHigh ? Number(priorHigh) : undefined,
        prior_low: priorLow ? Number(priorLow) : undefined,
        prior_close: priorClose ? Number(priorClose) : undefined,
        vix: vix ? Number(vix) : undefined,
      });
    } catch {}
  }

  async function fetchYahoo() {
    try {
      await fetchYahooDataset({ date, name: name || undefined });
    } catch {}
  }

  async function fetchUpstox() {
    try {
      await fetchUpstoxDataset({ date, name: name || undefined });
    } catch {}
  }

  async function chart(id: string) {
    await loadDatasetChart(id, "5m");
    setView("signals");
  }

  async function practice(ids: string[]) {
    await runDatasetPractice(ids, PROFILES[profile].patch);
    onPractice?.();
  }

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <h2 className="text-[16px] font-black tracking-wide flex items-center gap-1.5">
            <Database size={16} className="text-[var(--color-up)]" /> DATA LAB
          </h2>
          <p className="text-[11px] text-[var(--color-dim)] mt-0.5 max-w-[620px]">
            Import a past Nifty session, inspect its quality, and replay it through the same paper broker. The replay only sees rows at or before each decision minute.
          </p>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap">
          <select className="select !w-auto !py-1.5 !text-[11px]" title="Strategy profile for a full-dataset backtest." value={profile} onChange={(e) => setProfile(e.target.value)}>
            {Object.entries(PROFILES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
          <button className="btn btn-primary !py-1.5 !text-[11px]" title="Run the production engine over every imported session." disabled={!datasets.length || loadingPractice} onClick={() => practice(datasets.map((d) => d.id))}>
            {loadingPractice ? <Spinner size={11} /> : <FlaskConical size={11} />} Practice all
          </button>
          <button className="btn !py-1.5 !text-[11px]" title="Refresh the imported dataset list." onClick={() => fetchDatasets()} disabled={loadingDatasets}>
            {loadingDatasets ? <Spinner size={11} /> : <RefreshCw size={11} />} Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
        <Mini label="Sessions" value={String(datasets.length)} />
        <Mini label="Real spot" value={String(real)} tone="up" />
        <Mini label="Option chains" value={String(chains)} tone={chains ? "up" : "warn"} />
        <Mini label="Avg quality" value={datasets.length ? `${avgQuality}/100` : "—"} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.7fr_1fr] gap-3">
        <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
          <div className="flex items-center justify-between">
            <SectionTitle hint="Import a 1-minute Nifty spot session. Option-chain data is optional but improves realism." right={<Chip tone="info">1-minute OHLCV</Chip>}>Import a session</SectionTitle>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
            <Field label="Date" tip="Trading date of the CSV/JSON session."><input type="date" className="input num mt-1 !py-1.5 !text-[11px]" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Field label="Name (optional)" tip="A friendly label for this dataset."><input className="input mt-1 !py-1.5 !text-[11px]" value={name} onChange={(e) => setName(e.target.value)} placeholder="Nifty 11 Dec" /></Field>
            <Field label="India VIX (optional)" tip="India VIX for the session. Used in volatility regime and sizing."><input className="input num mt-1 !py-1.5 !text-[11px]" value={vix} onChange={(e) => setVix(e.target.value)} placeholder="14.0" /></Field>
            <Field label="Prior high" tip="Previous session high for pivot levels."><input className="input num mt-1 !py-1.5 !text-[11px]" value={priorHigh} onChange={(e) => setPriorHigh(e.target.value)} placeholder="optional" /></Field>
            <Field label="Prior low" tip="Previous session low for pivot levels."><input className="input num mt-1 !py-1.5 !text-[11px]" value={priorLow} onChange={(e) => setPriorLow(e.target.value)} placeholder="optional" /></Field>
            <Field label="Prior close" tip="Previous session close for pivots and gap context."><input className="input num mt-1 !py-1.5 !text-[11px]" value={priorClose} onChange={(e) => setPriorClose(e.target.value)} placeholder="optional" /></Field>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-[1.4fr_1fr] gap-2 mt-3">
            <label className="rounded-lg border border-dashed border-[var(--color-line2)] bg-[#0b0b0e] p-2 flex items-center gap-2 cursor-pointer hover:border-[#7a3a1f]">
              <FileJson size={14} className="text-[var(--color-info)] shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="text-[11px] font-semibold truncate">{file ? file.name : "Candles CSV / JSON / ZIP"}</div>
                <div className="text-[10.5px] text-[var(--color-dim)]">time, open, high, low, close, volume</div>
              </div>
              <input ref={input} type="file" accept=".csv,.json,.txt,.zip" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              <span className="btn !py-1 !text-[10.5px]">Choose</span>
            </label>
            <button className="btn btn-primary md:self-end !py-2 !text-[11px]" title="Import the selected 1m spot file and optional option-chain file." disabled={importingDataset || !file} onClick={importFile}>
              {importingDataset ? <Spinner size={11} /> : <Upload size={11} />} Import candles
            </button>
          </div>

          <label className="mt-2 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2 flex items-center gap-2 cursor-pointer">
            <Database size={12} className="text-[var(--color-warn)] shrink-0" />
            <div className="min-w-0 flex-1">
              <div className="text-[11px] font-semibold truncate">{optionFile ? optionFile.name : "Option chain (optional)"}</div>
              <div className="text-[10.5px] text-[var(--color-dim)]">long format: ts, strike, option_type, ltp, oi, chg_oi, iv, bid, ask</div>
            </div>
            <input ref={optionInput} type="file" accept=".csv,.json,.txt" className="hidden" onChange={(e) => setOptionFile(e.target.files?.[0] || null)} />
            <span className="btn !py-1 !text-[10.5px]">Choose</span>
          </label>

          <div className="flex items-center gap-2 mt-2">
            <Link2 size={12} className="text-[var(--color-dim)] shrink-0" />
            <input className="input !py-1.5 !text-[11px]" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://.../nifty.csv or .json" />
            <button className="btn !py-1.5 !text-[11px]" title="Download a CSV/JSON session from a URL and import it." disabled={importingDataset} onClick={importUrl}>Import URL</button>
          </div>
          <div className="text-[10.5px] text-[var(--color-dim)] mt-2">
            Prior high/low/close are optional when Yahoo daily data is reachable. Without option-chain rows, premiums and OI are causally reconstructed.
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 flex flex-col">
          <SectionTitle hint="Fallback only. Upstox is the primary source; Yahoo covers roughly the last seven sessions." right={<Chip tone="warn">LAST ~7 SESSIONS</Chip>}>Quick import from Yahoo</SectionTitle>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Date"><input type="date" className="input num mt-1 !py-1.5 !text-[11px]" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Field label="Name (optional)"><input className="input mt-1 !py-1.5 !text-[11px]" value={name} onChange={(e) => setName(e.target.value)} placeholder="Nifty session" /></Field>
          </div>
          <button className="btn w-full mt-3 !py-2 !text-[11px]" title="Fetch the real 1m session from Upstox if the token allows it." disabled={importingDataset} onClick={fetchUpstox}>
            {importingDataset ? <Spinner size={11} /> : <Database size={11} />} Fetch Upstox 1-minute
          </button>
          <button className="btn w-full mt-1.5 !py-2 !text-[11px]" title="Fallback: fetch 1m spot from Yahoo Finance." disabled={importingDataset} onClick={fetchYahoo}>
            {importingDataset ? <Spinner size={11} /> : <WifiOff size={11} />} Fetch Yahoo 1-minute
          </button>
          <div className="mt-3 rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2 text-[10.5px] text-[var(--color-dim)] leading-relaxed">
            Upstox gives real Nifty/India VIX 1-minute candles and can go back to 2022. Yahoo is a fallback for roughly the last seven sessions. Options are reconstructed unless an option-chain file is imported.
          </div>
          <div className="mt-2 text-[10.5px] text-[var(--color-dim)]">
            Upstox provider: <b className={settings?.broker?.provider === "upstox" && settings?.broker?.access_token ? "text-[var(--color-up)]" : "text-[var(--color-warn)]"}>
              {settings?.broker?.provider === "upstox" && settings?.broker?.access_token ? "configured" : "not configured / token missing"}
            </b>
          </div>
          <div className="mt-auto pt-3 text-[10.5px] text-[var(--color-dim)] flex items-center gap-1">
            <CalendarDays size={10} /> Data stays local in the app's dataset store.
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <SectionTitle hint="Every session available for charts, backtests and walk-forward validation." right={<span className="text-[10.5px] text-[var(--color-dim)]">profile: {PROFILES[profile].label}</span>}>Imported sessions</SectionTitle>
          <span className="text-[10.5px] text-[var(--color-dim)]">{sorted.length} sessions · newest first</span>
        </div>

        {sorted.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[var(--color-line2)] p-8 text-center">
            <Database size={22} className="mx-auto text-[var(--color-dim)]" />
            <div className="text-[13px] font-semibold mt-2">No sessions imported</div>
            <p className="text-[11px] text-[var(--color-dim)] mt-1">Use the import card above or fetch the last available Yahoo session.</p>
          </div>
        ) : (
          <>
          <div className="lg:hidden space-y-2">
            {sorted.map((d) => (
              <div key={d.id} className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[11.5px] font-semibold truncate" title={d.name}>{d.name.replace(/^Nifty real Yahoo\s*/, "Nifty ").replace(/\s+/g, " ").trim()}</div>
                    <div className="text-[10.5px] text-[var(--color-dim)] num mt-0.5">{d.date} · {d.candles_count ?? d.quality?.candles ?? 0} bars</div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <Chip tone={Number(d.quality?.score || 0) >= 80 ? "up" : "warn"}>{d.quality?.score ?? "—"}/100</Chip>
                    <Chip tone={d.option_intraday ? "up" : "warn"}>{d.option_intraday ? "CHAIN" : "RECON"}</Chip>
                  </div>
                </div>
                <div className="flex items-center gap-1 mt-2">
                  <button className="btn !py-1 !px-2 !text-[10.5px] flex-1" onClick={() => chart(d.id)}><Play size={9} /> Chart</button>
                  <button className="btn btn-primary !py-1 !px-2 !text-[10.5px] flex-1" disabled={loadingPractice} onClick={() => practice([d.id])}><FlaskConical size={9} /> Practice</button>
                  <button className="btn btn-ghost !py-1 !px-1.5 text-[var(--color-down)]" onClick={() => deleteDataset(d.id)}><Trash2 size={10} /></button>
                </div>
              </div>
            ))}
          </div>
          <div className="hidden lg:block overflow-x-auto">
            <table className="grid-table">
              <thead>
                <tr>
                  <th className="!text-left">Session</th>
                  <th className="!text-left">Date</th>
                  <th>Source</th>
                  <th>Bars</th>
                  <th>Quality</th>
                  <th>Options</th>
                  <th className="!text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((d) => (
                  <tr key={d.id}>
                    <td className="!text-left">
                      <div className="text-[11px] font-semibold whitespace-nowrap" title={d.name}>
                        {d.name.replace(/^Nifty real Yahoo\s*/, "Nifty ").replace(/\s+/g, " ").trim()}
                      </div>
                      <div className="text-[10.5px] text-[var(--color-dim)] truncate max-w-[190px]">{d.filename || "imported"}</div>
                    </td>
                    <td className="!text-left num text-[11px] whitespace-nowrap">{d.date}</td>
                    <td><Chip tone={String(d.source).includes("yahoo") ? "info" : "muted"}>{d.source}</Chip></td>
                    <td className="num text-[11px]">{d.candles_count ?? d.quality?.candles ?? 0}</td>
                    <td><Chip tone={Number(d.quality?.score || 0) >= 80 ? "up" : "warn"}>{d.quality?.score ?? "—"}/100</Chip></td>
                    <td><Chip tone={d.option_intraday ? "up" : "warn"}>{d.option_intraday ? "CHAIN" : "RECON"}</Chip></td>
                    <td>
                      <div className="flex items-center justify-end gap-1">
                        <button className="btn !py-1 !px-2 !text-[10.5px]" onClick={() => chart(d.id)}><Play size={9} /> Chart</button>
                        <button className="btn btn-primary !py-1 !px-2 !text-[10.5px]" disabled={loadingPractice} onClick={() => practice([d.id])}>
                          <FlaskConical size={9} /> Practice
                        </button>
                        <button className="btn btn-ghost !py-1 !px-1.5 text-[var(--color-down)]" title="Delete session" onClick={() => deleteDataset(d.id)}>
                          <Trash2 size={10} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
        <div className="mt-2 text-[10.5px] text-[var(--color-dim)]">
          Balanced is the defensible default. Max-profit is research-tuned on a small sample; re-test it out of sample before trusting it.
        </div>
      </div>
    </div>
  );
}

function Field({ label, children, tip }: { label: string; children: React.ReactNode; tip?: string }) {
  return <label className="block"><span className="label flex items-center gap-1">{label}{tip && <Hint text={tip} />}</span>{children}</label>;
}

function Mini({ label, value, tone }: { label: string; value: string; tone?: "up" | "warn" }) {
  return (
    <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-2.5">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={`text-[16px] font-bold num mt-0.5 ${tone === "up" ? "text-[var(--color-up)]" : tone === "warn" ? "text-[var(--color-warn)]" : ""}`}>{value}</div>
    </div>
  );
}
