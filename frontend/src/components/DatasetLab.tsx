"use client";

import { useEffect, useRef, useState } from "react";
import { Database, FileJson, FlaskConical, Link2, Play, RefreshCw, Trash2, Upload, WifiOff } from "lucide-react";
import clsx from "clsx";
import { toast } from "sonner";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, SectionTitle, Spinner } from "./ui/Bits";

function toBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

export default function DatasetLab() {
  const {
    snapshot, datasets, loadingDatasets, importingDataset, fetchDatasets,
    importDataset, importDatasetUrl, fetchYahooDataset, deleteDataset,
    runDatasetPractice, loadDatasetChart, loadingPractice,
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
  const [profile, setProfile] = useState("baseline");
  const input = useRef<HTMLInputElement>(null);
  const optionInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!datasets.length) fetchDatasets();
  }, [datasets.length, fetchDatasets]);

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

  const PROFILES: Record<string, any> = {
    baseline: { context_mode: false, min_confluence: 6 },
    balanced: { context_mode: true, min_confluence: 8 },
    loss_control: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 22 },
    max_profit: { context_mode: true, min_confluence: 8, sl_pct: 10, target_pct: 25 },
  };

  function runSelected(ids: string[]) {
    runDatasetPractice(ids, PROFILES[profile]);
  }

  async function fetchYahoo() {
    try {
      await fetchYahooDataset({ date, name: name || undefined });
    } catch {}
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Database size={12} className="text-[var(--color-up)]" />
          <span className="text-[11px] font-bold tracking-wide">DATA LAB · IMPORT A PAST SESSION</span>
        </div>
        <div className="text-[10.5px] text-[var(--color-dim)]">
          CSV / JSON / ZIP / downloadable URL · 1-minute Nifty OHLCV · chart screenshots are not parsed
        </div>
      </div>

      <div className="grid grid-cols-[1.25fr_1fr] gap-2">
        <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2">
          <SectionTitle right={<Chip tone="info">SPOT CHART</Chip>}>Import candles</SectionTitle>
          <div className="grid grid-cols-2 gap-1.5">
            <div><label className="label">Date</label><input type="date" className="input num mt-0.5 !py-1 !text-[11px]" value={date} onChange={(e) => setDate(e.target.value)} /></div>
            <div><label className="label">Name (optional)</label><input className="input mt-0.5 !py-1 !text-[11px]" value={name} onChange={(e) => setName(e.target.value)} placeholder="Nifty 11 Dec" /></div>
            <div><label className="label">Prior high</label><input className="input num mt-0.5 !py-1 !text-[11px]" value={priorHigh} onChange={(e) => setPriorHigh(e.target.value)} placeholder="optional" /></div>
            <div><label className="label">Prior low</label><input className="input num mt-0.5 !py-1 !text-[11px]" value={priorLow} onChange={(e) => setPriorLow(e.target.value)} placeholder="optional" /></div>
            <div><label className="label">Prior close</label><input className="input num mt-0.5 !py-1 !text-[11px]" value={priorClose} onChange={(e) => setPriorClose(e.target.value)} placeholder="optional" /></div>
            <div><label className="label">India VIX</label><input className="input num mt-0.5 !py-1 !text-[11px]" value={vix} onChange={(e) => setVix(e.target.value)} placeholder="optional" /></div>
          </div>
          <div className="flex items-center gap-1.5 mt-2">
            <input ref={input} type="file" accept=".csv,.json,.txt,.zip" onChange={(e) => setFile(e.target.files?.[0] || null)} className="block w-full text-[10.5px] text-[var(--color-muted)] file:mr-2 file:rounded file:border-0 file:bg-[#2a2a32] file:px-2 file:py-1 file:text-[10.5px] file:text-white" />
            <button className="btn btn-primary !py-1 !text-[11px]" disabled={importingDataset || !file} onClick={importFile}>
              {importingDataset ? <Spinner size={10} /> : <Upload size={10} />} Import
            </button>
          </div>
          <div className="flex items-center gap-1.5 mt-1">
            <input ref={optionInput} type="file" accept=".csv,.json,.txt" onChange={(e) => setOptionFile(e.target.files?.[0] || null)} className="block w-full text-[10.5px] text-[var(--color-muted)] file:mr-2 file:rounded file:border-0 file:bg-[#1e1e24] file:px-2 file:py-1 file:text-[10.5px] file:text-white" />
            <span className="text-[10.5px] text-[var(--color-dim)] whitespace-nowrap">option chain (optional)</span>
          </div>
          <div className="text-[10.5px] text-[var(--color-dim)] mt-1">
            Option CSV long format: ts, strike, option_type (CE/PE), ltp, oi, chg_oi, iv, bid, ask, volume. JSON may contain both <span className="num">candles</span> and <span className="num">option_chain</span>.
          </div>
          <div className="flex items-center gap-1.5 mt-1.5">
            <Link2 size={10} className="text-[var(--color-dim)]" />
            <input className="input !py-1 !text-[11px]" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://.../nifty.csv or .json" />
            <button className="btn !py-1 !text-[11px]" disabled={importingDataset} onClick={importUrl}>URL</button>
          </div>
          <div className="flex items-center justify-between mt-1.5">
            <span className="text-[10.5px] text-[var(--color-dim)]">Prior H/L/C: optional if Yahoo daily data is reachable.</span>
            <button className="btn !py-1 !text-[10.5px]" disabled={importingDataset} onClick={fetchYahoo}>
              {importingDataset ? <Spinner size={9} /> : <WifiOff size={9} />} Fetch Yahoo 1m
            </button>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--color-line)] bg-[#111114] p-2 overflow-y-auto max-h-[200px]">
          <div className="flex items-center justify-between">
            <SectionTitle>Imported sessions</SectionTitle>
            <div className="flex items-center gap-1">
              <select value={profile} onChange={(e) => setProfile(e.target.value)} className="select !w-auto !py-0.5 !text-[10.5px]" title="Research profile">
                <option value="baseline">Baseline</option>
                <option value="balanced">Balanced (MTF confluence ≥8/12)</option>
                <option value="loss_control">Loss-control (confluence + 10% SL)</option>
                <option value="max_profit">Max-profit (confluence + 25% target)</option>
              </select>
              <button className="btn btn-ghost !py-0.5 !text-[10.5px]" onClick={() => fetchDatasets()} disabled={loadingDatasets}>
              {loadingDatasets ? <Spinner size={9} /> : <RefreshCw size={9} />} refresh
              </button>
            </div>
          </div>
          {!datasets.length && (
            <div className="text-[10.5px] text-[var(--color-dim)] leading-relaxed p-2 border border-dashed border-[var(--color-line)] rounded-md">
              Import a 1-minute OHLCV export from a charting site, broker, or Yahoo fetch. The replay uses only rows at or before each decision minute. Without option-chain rows, option premiums/OI are reconstructed.
            </div>
          )}
          <div className="space-y-1">
            {datasets.map((d) => (
              <div key={d.id} className="rounded border border-[var(--color-line)] bg-[#111114] p-1.5">
                <div className="flex items-start justify-between gap-1">
                  <div>
                    <div className="text-[11px] font-semibold">{d.name}</div>
                    <div className="text-[10.5px] text-[var(--color-dim)] num">{d.date} · {d.source} · {d.candles_count ?? d.quality?.candles ?? 0} bars · {d.quality?.score ?? "—"}/100</div>
                  </div>
                  <div className="flex gap-1 shrink-0">
                    <Chip tone={d.option_intraday ? "up" : "warn"}>{d.option_intraday ? "CHAIN" : "RECON"}</Chip>
                  </div>
                </div>
                <div className="flex items-center gap-1 mt-1">
                  <button className="btn !py-0.5 !px-1.5 !text-[10.5px]" onClick={() => loadDatasetChart(d.id, "5m")}><Play size={8} /> chart</button>
                  <button className="btn btn-primary !py-0.5 !px-1.5 !text-[10.5px]" disabled={loadingPractice} onClick={() => runSelected([d.id])}><FlaskConical size={8} /> practice</button>
                  <button className="btn btn-ghost !py-0.5 !px-1.5 !text-[10.5px] text-[var(--color-down)]" onClick={() => deleteDataset(d.id)}><Trash2 size={8} /></button>
                </div>
              </div>
            ))}
          </div>
          {datasets.length > 0 && (
            <button className="btn w-full mt-1 !py-1 !text-[10.5px]" disabled={loadingPractice} onClick={() => runSelected(datasets.map((d) => d.id))}>
              {loadingPractice ? <Spinner size={9} /> : <FlaskConical size={9} />} Practice all {datasets.length} sessions
            </button>
          )}
          {datasets.length > 0 && (
            <div className="text-[10.5px] text-[var(--color-dim)] mt-1 leading-snug">
              Profiles are research variants on the imported days. Balanced is the defensible default; Max-profit is in-sample tuned and should be re-tested out-of-sample before trusting it.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
