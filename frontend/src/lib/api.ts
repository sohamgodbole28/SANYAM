export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || (typeof window !== "undefined" ? `http://${window.location.hostname}:8011` : "http://127.0.0.1:8011");

export const WS_BASE = API_BASE.replace(/^http/, "ws");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  state: (scenario?: string, simTime?: string) =>
    request<any>(`/api/state${query({ scenario, sim_time: simTime })}`),
  health: () => request<any>("/api/health"),
  scan: (body: any, scanId?: string) =>
    request<any>(`/api/signals/scan${query({ scan_id: scanId })}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  signals: (limit = 20, actionable = false) =>
    request<any>(`/api/signals${query({ limit, actionable_only: actionable })}`),
  signal: (id: number) => request<any>(`/api/signals/${id}`),
  takePaper: (id: number) => request<any>(`/api/signals/${id}/paper`, { method: "POST" }),
  dismiss: (id: number) => request<any>(`/api/signals/${id}/dismiss`, { method: "POST" }),
  paperTrades: () => request<any>("/api/paper/trades"),
  paperAccount: () => request<any>("/api/paper/account"),
  paperPositions: () => request<any>("/api/paper/positions"),
  paperOrders: () => request<any>("/api/paper/orders"),
  paperOrder: (body: any) => request<any>("/api/paper/orders", { method: "POST", body: JSON.stringify(body) }),
  paperSession: () => request<any>("/api/paper/session"),
  configurePaperSession: (body: any) =>
    request<any>("/api/paper/session/config", { method: "POST", body: JSON.stringify(body) }),
  startPaperSession: (body: any) =>
    request<any>("/api/paper/session/start", { method: "POST", body: JSON.stringify(body) }),
  paperSessions: (limit = 30) => request<any>(`/api/paper/sessions?limit=${limit}`),
  paperSessionLogs: (date: string, kind = "decisions", tail = 200) =>
    request<any>(`/api/paper/sessions/${date}/logs?kind=${kind}&tail=${tail}`),
  closeTrade: (id: number, body: any = {}) =>
    request<any>(`/api/paper/positions/${id}/close`, { method: "POST", body: JSON.stringify(body) }),
  resetPaper: (startingCash = 100000) =>
    request<any>("/api/paper/reset", { method: "POST", body: JSON.stringify({ starting_cash: startingCash }) }),
  practiceLatest: () => request<any>("/api/practice/latest"),
  runPractice: (body: any) => request<any>("/api/practice/run", { method: "POST", body: JSON.stringify(body) }),
  monitor: () => request<any>("/api/paper/monitor", { method: "POST" }),
  analytics: (refresh = false) => request<any>(`/api/analytics${query({ refresh })}`),
  backtestRefresh: (days = 20) => request<any>(`/api/backtest/refresh${query({ days })}`, { method: "POST" }),
  replay: (date: string, tf = "5m", datasetId?: string) =>
    request<any>(`/api/replay${query({ date: datasetId ? undefined : date, tf, dataset_id: datasetId })}`),
  datasets: () => request<any>("/api/datasets"),
  importDataset: (body: any) => request<any>("/api/datasets/import", { method: "POST", body: JSON.stringify(body) }),
  importDatasetUrl: (body: any) => request<any>("/api/datasets/import-url", { method: "POST", body: JSON.stringify(body) }),
  fetchYahooDataset: (body: any) => request<any>("/api/datasets/fetch-yahoo", { method: "POST", body: JSON.stringify(body) }),
  deleteDataset: (id: string) => request<any>(`/api/datasets/${id}`, { method: "DELETE" }),
  news: (force = false) => request<any>(`/api/news${query({ force })}`),
  settings: () => request<any>("/api/settings"),
  saveSettings: (patch: any) => request<any>("/api/settings", { method: "PUT", body: JSON.stringify(patch) }),
  setEngineMode: (mode: "sanyam" | "luxalgo") =>
    request<any>("/api/engine/mode", { method: "POST", body: JSON.stringify({ mode }) }),
  providers: () => request<any>("/api/providers"),
  testAI: (body: any) =>
    request<any>("/api/settings/test-ai", { method: "POST", body: JSON.stringify(body) }),
  listModels: (body: any) =>
    request<any>("/api/settings/list-models", { method: "POST", body: JSON.stringify(body) }),
  persona: () => request<any>("/api/persona"),
  personaHistory: (limit = 40) => request<any>(`/api/persona/history?limit=${limit}`),
  personaRun: () => request<any>("/api/persona/run", { method: "POST" }),
  personaTest: (body: any = {}) =>
    request<any>("/api/persona/test", { method: "POST", body: JSON.stringify(body) }),
  resetDaily: () => request<any>("/api/daily/reset", { method: "POST" }),
  lockDaily: () => request<any>("/api/daily/lock", { method: "POST" }),
  brokerStatus: () => request<any>("/api/broker/status"),
  upstoxLoginUrl: () => request<any>("/api/broker/upstox/login-url"),
  testUpstox: () => request<any>("/api/broker/test-upstox", { method: "POST" }),
  chainArchiveStatus: () => request<any>("/api/market/chain-archive"),
  validationLock: () => request<any>("/api/validation/lock"),
  walkforward: (body: any) =>
    request<any>("/api/validation/walkforward", { method: "POST", body: JSON.stringify(body) }),
  captureChain: () => request<any>("/api/market/capture-chain", { method: "POST" }),
  fetchUpstoxDataset: (body: any) =>
    request<any>("/api/datasets/fetch-upstox", { method: "POST", body: JSON.stringify(body) }),
  shadow: () => request<any>("/api/shadow-trades"),
  updateStatus: (fetch = false) =>
    request<any>(`/api/system/update/status${query({ fetch: fetch ? "true" : undefined })}`),
  startUpdate: () =>
    request<any>("/api/system/update", {
      method: "POST",
      headers: { "X-Sanyam-Update": "1" },
      body: JSON.stringify({ confirm: true }),
    }),
};

export function query(params: Record<string, any>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  if (!entries.length) return "";
  return "?" + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&");
}

export const fmt = {
  inr: (v: any, decimals = 0) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return "—";
    return `₹${n.toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
  },
  num: (v: any, d = 2) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return "—";
    return n.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  },
  int: (v: any) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return "—";
    return Math.round(n).toLocaleString("en-IN");
  },
  pct: (v: any, d = 2, sign = true) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return "—";
    return `${sign && n > 0 ? "+" : ""}${n.toFixed(d)}%`;
  },
  compact: (v: any) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return "—";
    const abs = Math.abs(n);
    if (abs >= 1e7) return `${(n / 1e7).toFixed(2)}Cr`;
    if (abs >= 1e5) return `${(n / 1e5).toFixed(2)}L`;
    if (abs >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
    return `${n}`;
  },
  time: (iso?: string | null) => {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleTimeString("en-IN", {
        hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "Asia/Kolkata",
      });
    } catch { return "—"; }
  },
};
