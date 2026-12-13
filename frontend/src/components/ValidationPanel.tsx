"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, FlaskConical, Lock, Play, RefreshCw, ShieldAlert, XCircle } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Hint, SectionTitle, Spinner, Tip } from "./ui/Bits";

export default function ValidationPanel() {
  const {
    validationLock, validation, loadingValidation, fetchValidationLock, runWalkforward,
    datasets, settings, paperAccount,
  } = useStore();
  const [profile, setProfile] = useState("max_profit");
  const [trainSessions, setTrainSessions] = useState(3);
  const [capital, setCapital] = useState(100000);
  const [maxLoss, setMaxLoss] = useState(3000);
  const [dailyLoss, setDailyLoss] = useState(8000);

  useEffect(() => {
    if (!validationLock) fetchValidationLock();
    if (settings?.risk) {
      setCapital(Number(settings.risk.capital || 100000));
      setMaxLoss(Number(settings.risk.max_loss_per_trade || 3000));
      setDailyLoss(Number(settings.risk.daily_max_loss || 8000));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const preferred = [...datasets]
    .filter((d) => d.source === "upstox_1m")
    .sort((a, b) => a.date.localeCompare(b.date));
  const use = preferred.length ? preferred : [...datasets].sort((a, b) => a.date.localeCompare(b.date));
  const mode = (settings?.risk as any)?.decision_mode || "5m";

  async function run() {
    await runWalkforward({
      dataset_ids: use.map((d) => d.id),
      profile,
      train_sessions: trainSessions,
      capital,
      max_loss_per_trade: maxLoss,
      daily_max_loss: dailyLoss,
      decision_mode: mode,
    });
  }

  const v = validation;
  const test = v?.test?.metrics;
  const train = v?.train?.metrics;

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <h2 className="display text-[26px] leading-none flex items-center gap-2">
              <Lock size={16} className="text-[var(--color-gold)]" /> Locked walk-forward
            </h2>
            <p className="text-[11px] text-[var(--color-dim)] mt-0.5 max-w-[680px]">
              Same locked profile on train and test. The test window is never used to choose or tune parameters. This is the out-of-sample check.
            </p>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <Chip tone="violet">LOCK {validationLock?.version || "—"}</Chip>
            <Chip tone="info">{mode === "hybrid" ? "5m+1m" : mode}</Chip>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2 mt-3">
          <Field label="Locked profile" tip="A pre-registered profile. The test window is never used to tune it.">
            <select className="select mt-1 !py-1.5 !text-[11px]" title="Choose a locked profile." value={profile} onChange={(e) => setProfile(e.target.value)}>
              {Object.entries(validationLock?.profiles || {}).map(([k, p]: any) => (
                <option key={k} value={k}>{p.label || k}</option>
              ))}
            </select>
          </Field>
          <Field label="Train sessions" tip="How many sessions are used for in-sample fitting. The remaining sessions are the out-of-sample test.">
            <input type="number" min={1} max={Math.max(1, use.length - 1)} className="input num mt-1 !py-1.5 !text-[11px]" value={trainSessions} onChange={(e) => setTrainSessions(Number(e.target.value))} />
          </Field>
          <Field label="Capital" tip="Starting paper capital for both train and test.">
            <input type="number" step={5000} className="input num mt-1 !py-1.5 !text-[11px]" value={capital} onChange={(e) => setCapital(Number(e.target.value))} />
          </Field>
          <Field label="Max loss / trade" tip="Net rupee risk allowed on one trade.">
            <input type="number" step={500} className="input num mt-1 !py-1.5 !text-[11px]" value={maxLoss} onChange={(e) => setMaxLoss(Number(e.target.value))} />
          </Field>
          <Field label="Daily loss" tip="Daily loss circuit breaker used in both windows.">
            <input type="number" step={500} className="input num mt-1 !py-1.5 !text-[11px]" value={dailyLoss} onChange={(e) => setDailyLoss(Number(e.target.value))} />
          </Field>
          <div className="flex items-end">
            <button className="btn btn-primary w-full !py-1.5 !text-[11px]" title="Run the locked profile on train and test. This is the out-of-sample check." onClick={run} disabled={loadingValidation || use.length < 4}>
              {loadingValidation ? <Spinner size={11} /> : <Play size={11} />} Run walk-forward
            </button>
          </div>
        </div>
        <div className="mt-2 text-[10.5px] text-[var(--color-dim)]">
          {use.length} sessions available · train {Math.min(trainSessions, Math.max(use.length - 1, 0))} · test {Math.max(use.length - trainSessions, 0)}
          {v?.parameter_hash && ` · parameter hash ${v.parameter_hash}`}
        </div>
        {use.length < 4 && <div className="mt-2 text-[10.5px] text-[var(--color-warn)]">Need at least 4 imported sessions.</div>}
      </div>

      {!v && !loadingValidation && (
        <div className="rounded-xl border border-dashed border-[var(--color-line2)] p-8 text-center">
          <FlaskConical size={22} className="mx-auto text-[var(--color-dim)]" />
          <div className="text-[13px] font-semibold mt-2">No walk-forward run yet</div>
          <p className="text-[11px] text-[var(--color-dim)] mt-1">Run the locked profile. The last sessions are the out-of-sample test.</p>
        </div>
      )}

      {v && (
        <>
          <div className={clsx("rounded-xl border p-3", v.status === "validated" ? "border-[#245233] bg-[#12251a]" : v.status === "not-validated" ? "border-[#5a2a2e] bg-[#2a1416]" : "border-[#4a3418] bg-[#1a1712]")}>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[13px] font-bold">
                {v.status === "validated" ? <CheckCircle2 size={14} className="text-[var(--color-up)]" /> : v.status === "not-validated" ? <XCircle size={14} className="text-[var(--color-down)]" /> : <ShieldAlert size={14} className="text-[var(--color-warn)]" />}
                {v.status.toUpperCase()}
              </div>
              <Chip tone="violet">{v.profile_label} · {v.decision_mode}</Chip>
            </div>
            <div className="text-[11px] text-[var(--color-muted)] mt-1">{v.verdict}</div>
            <div className="text-[10.5px] text-[var(--color-dim)] mt-1">
              Train {v.train.dates.join(", ")} → Test {v.test.dates.join(", ")} · parameters locked for this run
            </div>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
            <MetricCard title="In-sample (train)" m={train} />
            <MetricCard title="Out-of-sample (test)" m={test} accent />
          </div>

          <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3">
            <SectionTitle hint="Daily P&L on the held-out test window only." right={<span className="text-[10.5px] text-[var(--color-dim)]">test only</span>}>Test daily results</SectionTitle>
            <div className="space-y-1">
              {(v.test.daily || []).map((d: any) => (
                <div key={d.date} className="flex items-center justify-between rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] px-2 py-1.5 text-[10.5px]">
                  <span className="num text-[var(--color-muted)]">{d.date}</span>
                  <span className="text-[var(--color-dim)]">{d.trades} trades · {d.signals} signals</span>
                  <span className={clsx("num font-bold", d.net_pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(d.net_pnl)}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-[var(--color-line)] bg-[#111114] p-3 overflow-x-auto">
            <SectionTitle hint="Trades produced by the locked profile on sessions it never saw." right={<span className="text-[10.5px] text-[var(--color-dim)]">locked, causal</span>}>Out-of-sample trades</SectionTitle>
            <table className="grid-table">
              <thead><tr><th className="!text-left">Date</th><th className="!text-left">Setup</th><th>Conf</th><th>Entry</th><th>Exit</th><th>Net</th><th>R</th><th>Result</th></tr></thead>
              <tbody>
                {(v.test.trades || []).map((t: any) => (
                  <tr key={t.id}>
                    <td className="!text-left num">{t.date.slice(5)} {t.entry_time}</td>
                    <td className="!text-left text-[var(--color-muted)]">{t.setup_name}</td>
                    <td className="num">{t.confidence}</td>
                    <td className="num">₹{fmt.num(t.entry, 2)}</td>
                    <td className="num">₹{fmt.num(t.exit, 2)}</td>
                    <td className={clsx("num", t.net_pnl >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>{fmt.inr(t.net_pnl)}</td>
                    <td className="num">{t.r_multiple}</td>
                    <td className="text-[10.5px] text-[var(--color-dim)]">{t.reason}</td>
                  </tr>
                ))}
                {!(v.test.trades || []).length && <tr><td colSpan={8} className="!text-center py-4 text-[var(--color-dim)]">No test trades.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function Field({ label, children, tip }: { label: string; children: React.ReactNode; tip?: string }) {
  return <label className="block"><span className="label flex items-center gap-1">{label}{tip && <Hint text={tip} />}</span>{children}</label>;
}

function MetricCard({ title, m, accent }: { title: string; m: any; accent?: boolean }) {
  if (!m) return null;
  return (
    <div className={clsx("rounded-xl border p-3", accent ? "border-[#5a3a22] bg-[#1e1e24]" : "border-[var(--color-line)] bg-[#111114]")}>
      <SectionTitle right={accent ? <Chip tone="info">OOS</Chip> : undefined}>{title}</SectionTitle>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <Mini label="Trades" value={String(m.trades)} />
        <Mini label="Win rate" value={`${m.win_rate ?? "—"}%`} />
        <Mini label="Net" value={fmt.inr(m.net_pnl)} tone={(m.net_pnl || 0) >= 0 ? "up" : "down"} />
        <Mini label="PF" value={String(m.profit_factor ?? "—")} />
        <Mini label="Max DD" value={`${m.max_drawdown?.pct ?? "—"}%`} tone="down" />
        <Mini label="Avg R" value={String(m.avg_r ?? "—")} />
        <Mini label="Charges" value={fmt.inr(m.charges_paid)} />
        <Mini label="Flat days" value={String(m.no_trade_sessions ?? 0)} />
      </div>
    </div>
  );
}

function Mini({ label, value, tone }: { label: string; value: string; tone?: "up" | "down" }) {
  return (
    <div className="rounded-lg border border-[var(--color-line)] bg-[#0b0b0e] p-2">
      <div className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</div>
      <div className={clsx("text-[13px] font-bold num mt-0.5", tone === "up" && "text-[var(--color-up)]", tone === "down" && "text-[var(--color-down)]")}>{value}</div>
    </div>
  );
}
