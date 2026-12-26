"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries, ColorType, CrosshairMode, LineSeries, LineStyle, createChart, createSeriesMarkers,
} from "lightweight-charts";
import { BarChart3, ChevronRight, Eye, EyeOff, Layers, Pause, Play, RotateCcw, Waves } from "lucide-react";
import clsx from "clsx";
import { useStore } from "@/lib/store";
import { fmt } from "@/lib/api";
import { Chip, Segmented, Tip } from "./ui/Bits";

const IST_OFFSET = 19800;

function ema(values: number[], period: number): number[] {
  const k = 2 / (period + 1);
  const out: number[] = [];
  values.forEach((v, i) => out.push(i === 0 ? v : v * k + out[i - 1] * (1 - k)));
  return out;
}

/** ISO timestamp -> IST wall-clock epoch seconds. Naive timestamps are IST. */
function istEpoch(iso?: string | null): number | null {
  if (!iso) return null;
  let s = String(iso).trim();
  if (!/[zZ]|[+-]\d{2}:?\d{2}$/.test(s)) s += "+05:30";
  s = s.replace(/(\.\d{3})\d+/, "$1");
  const ms = Date.parse(s);
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
}

/** Snap an event timestamp to the nearest visible candle. */
function nearestCandle(candles: any[], ts: number | null): any | null {
  if (ts == null || !candles.length) return null;
  let best: any = null;
  let bestDiff = Infinity;
  for (const c of candles) {
    const d = Math.abs(Number(c.t) - ts);
    if (d < bestDiff) { bestDiff = d; best = c; }
  }
  // Do not pin a previous day's signal onto today's chart.
  return best && bestDiff <= 900 ? best : null;
}

/** Format the chart's IST-shifted epoch seconds as HH:MM market time. */
function chartClock(ts: any): string {
  const n = Number(ts);
  if (!Number.isFinite(n)) return "";
  const d = new Date(n * 1000);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

function shortReason(reason?: string | null): string {
  const r = String(reason || "").toUpperCase();
  if (r.includes("TARGET")) return "TGT";
  if (r === "SL" || r.includes("STOP")) return "SL";
  if (r.includes("PROFIT_LOCK")) return "LOCK";
  if (r.includes("MOMENTUM")) return "MOM";
  if (r.includes("SQUARE")) return "SQOFF";
  return "EXIT";
}

export default function ChartPanel({ minimal = false }: { minimal?: boolean }) {
  const {
    snapshot, chartTf, setChartTf, showPivots, showVwap, showEma, showOiWalls, toggle,
    overlay, setOverlay, pivotRef, setPivotRef, replay, replayMode, replayStep, setReplayStep, setReplayMode,
    signals, paperHistory, paperPositions, latestSignal, luxalgoAnalysis, engineMode,
  } = useStore();
  const isLux = engineMode === "luxalgo";
  const luxData: any = (latestSignal as any)?.engine_mode === "luxalgo"
    ? (latestSignal as any)?.luxalgo
    : luxalgoAnalysis;
  const effPivots = !isLux && showPivots;
  const effVwap = isLux ? false : (minimal ? true : showVwap);
  const effEma = isLux ? false : (minimal ? true : showEma);
  const effOiWalls = isLux ? false : (minimal ? false : showOiWalls);
  const box = useRef<HTMLDivElement>(null);
  const tfRestored = useRef(false);
  const visibleRange = useRef<any>(null);
  const fitKeyRef = useRef("");
  const chartRef = useRef<any>(null);
  const seriesRef = useRef<any>(null);
  const emaSeriesRef = useRef<any[]>([]);
  const vwapSeriesRef = useRef<any>(null);
  const markersRef = useRef<any>(null);
  const priceLinesRef = useRef<any[]>([]);
  const chartDataRef = useRef<any>(null);
  const resizeRafRef = useRef<number | null>(null);

  // Remember the chart timeframe across reloads. The store default is 5m, but
  // a trader who chose 1m should not have to choose it again after a refresh.
  useEffect(() => {
    if (tfRestored.current) return;
    tfRestored.current = true;
    try {
      const saved = window.localStorage.getItem("sanyam.chartTf");
      if (saved && ["1m", "3m", "5m", "15m"].includes(saved) && saved !== chartTf) setChartTf(saved);
    } catch {}
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [showPatterns, setShowPatterns] = useState(false);
  const [showCalls, setShowCalls] = useState(true);
  const [showLuxLevels, setShowLuxLevels] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [selectedCandle, setSelectedCandle] = useState<{
    candle: any;
    time: string;
    change: number;
    changePct: number;
    range: number;
    calls: any[];
    trades: any[];
    positions: any[];
  } | null>(null);

  const chartData = useMemo(() => {
    if (replayMode && replay) {
      const candles = replay.candles.slice(0, Math.max(1, Math.min(replayStep, replay.candles.length)));
      return { candles, pivots: replay.pivots as any, signals: replay.signals.filter((s) => s.chart_time <= (candles[candles.length - 1]?.t || 0)), calls: [], trades: [], positions: [], source: "replay" as const };
    }
    const candles = snapshot?.candles?.[chartTf] || [];
    const dayPivots = snapshot?.pivots?.day;
    const pivots = overlay === "fib"
      ? dayPivots?.fib
      : overlay === "classic"
        ? dayPivots?.classic
        : overlay === "camarilla"
          ? dayPivots?.camarilla
          : snapshot?.pivots?.weekly?.fib;
    return {
      candles, pivots: pivots as any, cpr: dayPivots?.cpr as any, signals: [],
      calls: signals || [], trades: paperHistory || [], positions: paperPositions || [],
      source: "live" as const,
    };
  }, [snapshot?.candles, snapshot?.pivots, chartTf, overlay, replay, replayMode, replayStep, signals, paperHistory, paperPositions]);

  const last = chartData.candles[chartData.candles.length - 1];
  const prev = chartData.candles[chartData.candles.length - 2];
  const ind = snapshot?.indicators?.[chartTf];
  const up = (last?.c ?? 0) >= (prev?.c ?? 0);
  const tradingDate = snapshot?.meta?.trading_date;
  const activeCall: any = ((chartData.calls as any[]) || []).find((s: any) =>
    String(s.action || "").startsWith("BUY") &&
    String(s.created_at || "").slice(0, 10) === tradingDate
  );
  const callPlan = activeCall?.setup?.trigger_level
    ? {
        name: activeCall.setup.name,
        entry: Number(activeCall.setup.trigger_level.price),
        targets: (activeCall.setup.targets || []).slice(0, 2).map((t: any) => Number(t.price)).filter((n: number) => Number.isFinite(n) && n > 0),
      }
    : null;

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      const total = replay?.candles.length || 0;
      const next = useStore.getState().replayStep + 1;
      if (next >= total) { setPlaying(false); setReplayStep(total); }
      else setReplayStep(next);
    }, 220);
    return () => clearInterval(t);
  }, [playing, replay, setReplayStep]);

  // Create the chart once. Live data updates call setData/setMarkers in place
  // (instead of tearing down and rebuilding the chart every few seconds),
  // which removes the flicker/glitch and keeps zoom, crosshair and clicks stable.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const initialW = Math.max(160, Math.floor(el.clientWidth));
    const initialH = Math.max(180, Math.floor(el.clientHeight));
    const chart = createChart(el, {
      width: initialW,
      height: initialH,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#b3b3bd",
        fontSize: 11.5,
        fontFamily: "JetBrains Mono, monospace",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "rgba(58,50,37,0.42)", style: LineStyle.Dotted },
        horzLines: { color: "rgba(58,50,37,0.42)", style: LineStyle.Dotted },
      },
      rightPriceScale: { borderColor: "#2a2a32", scaleMargins: { top: 0.08, bottom: 0.12 } },
      localization: { timeFormatter: (t: any) => `${chartClock(t)} IST` },
      timeScale: {
        borderColor: "#2a2a32", timeVisible: true, secondsVisible: false,
        rightOffset: 4, barSpacing: 7,
        tickMarkFormatter: (time: any) => chartClock(time),
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: "#4a4a55", width: 1, style: LineStyle.Dashed, labelBackgroundColor: "#2a2a32" },
        horzLine: { color: "#4a4a55", width: 1, style: LineStyle.Dashed, labelBackgroundColor: "#2a2a32" },
      },
      handleScale: { axisPressedMouseMove: true },
    });

    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e", downColor: "#ef4444", borderVisible: false,
      wickUpColor: "#22c55e", wickDownColor: "#ef4444",
      priceLineColor: "#b3b3bd", priceLineStyle: LineStyle.Dotted,
    });
    const emaSeries = ["#d4d4d8", "#ff8a3d", "#ff8a3d"].map((color) =>
      chart.addSeries(LineSeries, {
        color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
      }),
    );
    const vwapSeries = chart.addSeries(LineSeries, {
      color: "#a1a1aa", lineWidth: 1, lineStyle: LineStyle.Dashed,
      priceLineVisible: false, lastValueVisible: false,
    });
    const markersPlugin = createSeriesMarkers(series, []);
    chartRef.current = chart;
    seriesRef.current = series;
    emaSeriesRef.current = emaSeries;
    vwapSeriesRef.current = vwapSeries;
    markersRef.current = markersPlugin;

    const clickHandler = (param: any) => {
      const data = chartDataRef.current;
      if (!data || !param?.time) { setSelectedCandle(null); return; }
      const candle = nearestCandle(data.candles, Number(param.time) - IST_OFFSET);
      if (!candle) { setSelectedCandle(null); return; }
      const idx = data.candles.findIndex((x: any) => Number(x.t) === Number(candle.t));
      const prevCandle = idx > 0 ? data.candles[idx - 1] : null;
      const change = prevCandle ? Number(candle.c) - Number(prevCandle.c) : 0;
      const changePct = prevCandle?.c ? (change / Number(prevCandle.c)) * 100 : 0;
      const atCandle = (iso: any) => {
        const ts = istEpoch(iso);
        return ts != null && nearestCandle([candle], ts)?.t === candle.t;
      };
      const payload = {
        candle,
        time: candle.time || "",
        change,
        changePct,
        range: Number(candle.h) - Number(candle.l),
        calls: (data.calls || []).filter((s: any) => atCandle(s.created_at)),
        trades: (data.trades || []).filter((t: any) => atCandle(t.entry_ts) || atCandle(t.exit_ts)),
        positions: (data.positions || []).filter((p: any) => atCandle(p.entry_ts)),
      };
      setSelectedCandle((cur) => (cur?.candle?.t === candle.t ? null : payload));
    };
    chart.subscribeClick(clickHandler);

    let lastW = initialW;
    let lastH = initialH;
    const ro = new ResizeObserver(() => {
      if (!box.current) return;
      const w = Math.max(160, Math.floor(box.current.clientWidth));
      const h = Math.max(180, Math.floor(box.current.clientHeight));
      if (w === lastW && h === lastH) return;
      lastW = w;
      lastH = h;
      if (resizeRafRef.current != null) cancelAnimationFrame(resizeRafRef.current);
      resizeRafRef.current = requestAnimationFrame(() => {
        if (!chartRef.current) return;
        chartRef.current.applyOptions({ width: w, height: h });
      });
    });
    ro.observe(el);

    return () => {
      try { visibleRange.current = chart.timeScale().getVisibleLogicalRange(); } catch {}
      if (resizeRafRef.current != null) cancelAnimationFrame(resizeRafRef.current);
      chart.unsubscribeClick(clickHandler);
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      emaSeriesRef.current = [];
      vwapSeriesRef.current = null;
      markersRef.current = null;
      priceLinesRef.current = [];
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    const series = seriesRef.current;
    const markersPlugin = markersRef.current;
    if (!chart || !series || !markersPlugin) return;
    chartDataRef.current = chartData;

    // Capture the user's current viewport before refreshing data.
    let prevRange: any = null;
    try { prevRange = chart.timeScale().getVisibleLogicalRange(); } catch {}

    // Remove previous price lines; overlays are rebuilt against fresh prices.
    for (const line of priceLinesRef.current) {
      try { series.removePriceLine(line); } catch {}
    }
    priceLinesRef.current = [];
    const addPriceLine = (opts: any) => {
      try {
        const line = series.createPriceLine(opts);
        priceLinesRef.current.push(line);
      } catch {}
    };

    series.setData(chartData.candles.map((c: any) => ({
      time: (c.t + IST_OFFSET) as any, open: c.o, high: c.h, low: c.l, close: c.c,
    })));

    const closes = chartData.candles.map((c: any) => c.c);
    if (effEma && closes.length > 3) {
      const periods = [9, 21, 50];
      const lines = periods.map((period) => ema(closes, period));
      emaSeriesRef.current.forEach((line, i) => {
        line.setData(chartData.candles.map((c: any, idx: number) => ({
          time: (c.t + IST_OFFSET) as any, value: lines[i][idx],
        })));
      });
    } else {
      emaSeriesRef.current.forEach((line) => line.setData([]));
    }

    if (effVwap && chartData.candles.length > 2) {
      let pv = 0, vv = 0;
      const vals = chartData.candles.map((c: any) => {
        const tp = (c.h + c.l + c.c) / 3;
        pv += tp * (c.v || 0); vv += c.v || 0;
        return { time: (c.t + IST_OFFSET) as any, value: vv ? pv / vv : tp };
      });
      vwapSeriesRef.current?.setData(vals);
    } else {
      vwapSeriesRef.current?.setData([]);
    }

    // LuxAlgo SMC overlay: premium/discount dealing range, MTF highs/lows,
    // active order blocks, fair value gaps and equal highs/lows.
    if (isLux && showLuxLevels && luxData) {
      const pd = luxData.premium_discount || {};
      if (Number.isFinite(Number(pd.range_high))) {
        addPriceLine({ price: Number(pd.range_high), color: "#ef444488", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "PREMIUM" });
      }
      if (Number.isFinite(Number(pd.equilibrium))) {
        addPriceLine({ price: Number(pd.equilibrium), color: "#ff8a3d88", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: "EQ" });
      }
      if (Number.isFinite(Number(pd.range_low))) {
        addPriceLine({ price: Number(pd.range_low), color: "#22c55e88", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "DISCOUNT" });
      }
      const mtf = luxData.mtf || {};
      ([["daily", "PDH", "PDL"], ["weekly", "PWH", "PWL"], ["monthly", "PMH", "PML"]] as const).forEach(([key, hiLabel, loLabel]) => {
        const lv = mtf[key] || {};
        if (!lv.available) return;
        if (Number.isFinite(Number(lv.high))) {
          addPriceLine({ price: Number(lv.high), color: "#f8717155", lineWidth: 1, lineStyle: LineStyle.SparseDotted, axisLabelVisible: false, title: hiLabel });
        }
        if (Number.isFinite(Number(lv.low))) {
          addPriceLine({ price: Number(lv.low), color: "#86efac55", lineWidth: 1, lineStyle: LineStyle.SparseDotted, axisLabelVisible: false, title: loLabel });
        }
      });
      const activeObs = [
        ...((luxData.order_blocks || {}).internal || []),
        ...((luxData.order_blocks || {}).swing || []),
      ].filter((o: any) => o?.active).slice(-4);
      activeObs.forEach((ob: any) => {
        const color = ob.bias === "bullish" ? "#22c55e99" : "#ef444499";
        if (Number.isFinite(Number(ob.low))) addPriceLine({ price: Number(ob.low), color, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: `${ob.bias === "bullish" ? "Bull" : "Bear"} OB` });
        if (Number.isFinite(Number(ob.high))) addPriceLine({ price: Number(ob.high), color, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "" });
      });
      (luxData.fvgs || []).filter((g: any) => g?.active).slice(-4).forEach((g: any) => {
        if (Number.isFinite(Number(g.mid))) {
          addPriceLine({ price: Number(g.mid), color: g.bias === "bullish" ? "#4ade8055" : "#f8717155", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "FVG" });
        }
      });
      [...(luxData.equal_highs || [])].slice(-2).forEach((x: any) => {
        if (Number.isFinite(Number(x.level))) addPriceLine({ price: Number(x.level), color: "#ef444466", lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: "EQH" });
      });
      [...(luxData.equal_lows || [])].slice(-2).forEach((x: any) => {
        if (Number.isFinite(Number(x.level))) addPriceLine({ price: Number(x.level), color: "#22c55e66", lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: "EQL" });
      });
    }

    if (effPivots && chartData.pivots) {
      const levels = chartData.pivots as Record<string, number>;
      const colors: Record<string, string> = {
        R3: "#ef4444", R2: "#f87171", R1: "#fca5a5", P: "#ff8a3d",
        S1: "#86efac", S2: "#86efac", S3: "#22c55e",
        H4: "#ef4444", H3: "#fca5a5", H2: "#fecaca", H1: "#fee2e2",
        L1: "#dcfce7", L2: "#bbf7d0", L3: "#4ade80", L4: "#22c55e",
      };
      const order = overlay === "camarilla"
        ? ["H4", "H3", "H2", "H1", "L1", "L2", "L3", "L4"]
        : ["R3", "R2", "R1", "P", "S1", "S2", "S3"];
      order.forEach((name) => {
        const price = Number(levels?.[name]);
        if (!Number.isFinite(price)) return;
        addPriceLine({
          price, color: colors[name] || "#85858f", lineWidth: 1,
          lineStyle: name === "P" ? LineStyle.Solid : LineStyle.Dashed,
          axisLabelVisible: name === "P", title: name,
        });
      });
      if (overlay === "classic" && chartData.cpr) {
        ([["CPR TC", chartData.cpr.tc], ["CPR P", chartData.cpr.pivot], ["CPR BC", chartData.cpr.bc]] as [string, number][]).forEach(([name, price]) => {
          if (!Number.isFinite(Number(price))) return;
          addPriceLine({ price: Number(price), color: "#d4d4d8", lineWidth: 1, lineStyle: LineStyle.SparseDotted, axisLabelVisible: false, title: name });
        });
      }
    }

    if (effOiWalls && snapshot?.option_chain) {
      const walls = snapshot.option_chain.walls;
      if (walls?.resistance_strike) {
        addPriceLine({ price: Number(walls.resistance_strike), color: "#ef444488", lineWidth: 1, lineStyle: LineStyle.SparseDotted, axisLabelVisible: false, title: "CE WALL" });
      }
      if (walls?.support_strike) {
        addPriceLine({ price: Number(walls.support_strike), color: "#22c55e88", lineWidth: 1, lineStyle: LineStyle.SparseDotted, axisLabelVisible: false, title: "PE WALL" });
      }
    }

    // Current actionable call's spot trigger and pivot targets. Option premiums
    // are deliberately not drawn on the spot chart.
    if (showCalls && chartData.source === "live") {
      const tradingDate = snapshot?.meta?.trading_date;
      const call: any = (chartData.calls || []).find((s: any) =>
        String(s.action || "").startsWith("BUY") &&
        String(s.created_at || "").slice(0, 10) === tradingDate
      );
      const setup = call?.setup || {};
      const trigger = Number(setup?.trigger_level?.price);
      if (Number.isFinite(trigger) && trigger > 0) {
        addPriceLine({
          price: trigger, color: "#d4d4d8", lineWidth: 2, lineStyle: LineStyle.Solid,
          axisLabelVisible: true, title: "CALL ENTRY",
        });
      }
    }

    const allMarkers: any[] = [];

    if (showPatterns && chartData.source === "live") {
      const pats = snapshot?.patterns?.[chartTf] || [];
      pats.filter((p: any) => p.strength >= 3).slice(-3).forEach((p: any) => {
        const candle = chartData.candles[p.index];
        if (!candle) return;
        allMarkers.push({
          time: (candle.t + IST_OFFSET) as any,
          position: p.bias === "bullish" ? ("belowBar" as const) : ("aboveBar" as const),
          color: p.bias === "bullish" ? "#22c55e" : p.bias === "bearish" ? "#ef4444" : "#ff8a3d",
          shape: p.bias === "bullish" ? ("arrowUp" as const) : p.bias === "bearish" ? ("arrowDown" as const) : ("circle" as const),
          text: minimal ? "" : p.name.replace("Bullish ", "").replace("Bearish ", "").replace("Inside Bar Compression", "IB"),
          size: 1,
        });
      });
    }

    if (chartData.source === "replay" && chartData.signals.length) {
      chartData.signals.forEach((s: any) => {
        allMarkers.push({
          time: (s.chart_time + IST_OFFSET) as any,
          position: s.action === "BUY_CE" ? ("belowBar" as const) : ("aboveBar" as const),
          color: s.outcome === "WIN" ? "#22c55e" : s.outcome === "LOSS" ? "#ef4444" : "#ff8a3d",
          shape: s.action === "BUY_CE" ? ("arrowUp" as const) : ("arrowDown" as const),
          text: `${s.action === "BUY_CE" ? "CE" : "PE"} ${s.outcome}`,
          size: 1.2,
        });
      });
    }

    if (showCalls && chartData.source === "live") {
      const candles = chartData.candles;
      const positions = chartData.positions || [];
      const trades = (chartData.trades || []).slice(0, 24);
      const tradedSignalIds = new Set<number>();
      [...positions, ...trades].forEach((p: any) => {
        const id = Number(p.signal_id);
        if (id) tradedSignalIds.add(id);
      });

      (chartData.calls || []).slice(0, 14).forEach((s: any) => {
        if (s.id && tradedSignalIds.has(Number(s.id))) return;
        const c = nearestCandle(candles, istEpoch(s.created_at));
        if (!c) return;
        if (s.action === "BUY_CE" || s.action === "BUY_PE") {
          const isCall = s.action === "BUY_CE";
          allMarkers.push({
            time: (c.t + IST_OFFSET) as any,
            position: isCall ? ("belowBar" as const) : ("aboveBar" as const),
            color: isCall ? "#22c55e" : "#ef4444",
            shape: isCall ? ("arrowUp" as const) : ("arrowDown" as const),
            text: `${isCall ? "CE" : "PE"}${s.confidence ? ` ${s.confidence}` : ""}`,
            size: 1.4,
          });
        } else if (s.action === "NO_TRADE") {
          allMarkers.push({
            time: (c.t + IST_OFFSET) as any,
            position: "aboveBar" as const,
            color: "#b3b3bd",
            shape: "circle" as const,
            text: "WAIT",
            size: 0.6,
          });
        }
      });

      positions.forEach((p: any) => {
        const c = nearestCandle(candles, istEpoch(p.entry_ts));
        if (!c) return;
        const isCall = String(p.option_type).toUpperCase() === "CE";
        allMarkers.push({
          time: (c.t + IST_OFFSET) as any,
          position: isCall ? ("belowBar" as const) : ("aboveBar" as const),
          color: "#d4d4d8",
          shape: isCall ? ("arrowUp" as const) : ("arrowDown" as const),
          text: `OPEN ${Math.round(Number(p.strike))}${p.option_type}`,
          size: 1.2,
        });
      });

      trades.forEach((t: any) => {
        const type = String(t.option_type || "").toUpperCase();
        const isCall = type === "CE";
        const entry = nearestCandle(candles, istEpoch(t.entry_ts));
        if (entry) {
          allMarkers.push({
            time: (entry.t + IST_OFFSET) as any,
            position: isCall ? ("belowBar" as const) : ("aboveBar" as const),
            color: "#d4d4d8",
            shape: isCall ? ("arrowUp" as const) : ("arrowDown" as const),
            text: `BUY ${Math.round(Number(t.strike))}${type}`,
            size: 1,
          });
        }
        const exit = nearestCandle(candles, istEpoch(t.exit_ts));
        if (exit) {
          const pnl = Number(t.realized_pnl || 0);
          const pnlText = `${pnl >= 0 ? "+" : ""}${(Math.round(pnl / 100) / 10).toFixed(1)}k`;
          allMarkers.push({
            time: (exit.t + IST_OFFSET) as any,
            position: pnl >= 0 ? ("aboveBar" as const) : ("belowBar" as const),
            color: pnl >= 0 ? "#22c55e" : "#ef4444",
            shape: "square" as const,
            text: `${shortReason(t.exit_reason)} ${pnlText}`,
            size: 1,
          });
        }
      });
    }

    const merged = new Map<string, any>();
    for (const m of allMarkers) {
      const key = `${m.time}:${m.position}`;
      const row = merged.get(key);
      if (row) {
        if (!String(row.text).includes(String(m.text))) row.text = `${row.text} · ${m.text}`;
      } else {
        merged.set(key, { ...m });
      }
    }
    const markers = [...merged.values()].sort((a, b) => Number(a.time) - Number(b.time));
    markersPlugin.setMarkers(markers as any);

    const fitKey = `${chartTf}|${overlay}|${minimal}`;
    if (fitKeyRef.current !== fitKey) {
      chart.timeScale().fitContent();
      fitKeyRef.current = fitKey;
    } else if (prevRange) {
      try {
        chart.timeScale().setVisibleLogicalRange(prevRange);
        if (chartData.source === "live" && prevRange.to >= chartData.candles.length - 4) {
          chart.timeScale().scrollToRealTime();
        }
      } catch {
        chart.timeScale().fitContent();
      }
    } else {
      chart.timeScale().fitContent();
    }
  }, [chartData, effPivots, effVwap, effEma, effOiWalls, showPatterns, showCalls,
      snapshot?.option_chain, snapshot?.patterns, snapshot?.meta?.trading_date, chartTf, overlay, minimal,
      isLux, showLuxLevels, luxData]);

  const totalReplay = replay?.candles.length || 0;

  return (
    <section className="panel flex flex-col h-full min-h-0 overflow-hidden">
      <div className="flex items-center gap-1.5 sm:gap-2 px-2 sm:px-3 py-1.5 sm:py-2 border-b border-[var(--color-line)] flex-wrap">
        <div className="flex items-center gap-1.5">
          <BarChart3 size={13} className="text-[var(--color-up)]" />
          <span className="text-[11px] sm:text-[12px] font-bold tracking-wide">NIFTY 50</span>
          <span className="text-[10px] sm:text-[10.5px] text-[var(--color-dim)]">· {pivotRef === "spot" ? "SPOT" : "FUTURES"}</span>
          {isLux && <Chip tone="warn">LUXALGO SMC</Chip>}
          {replayMode && <Chip tone="violet" className="!text-[10.5px]">REPLAY {replay?.date || ""}</Chip>}
        </div>
        <div className="num text-[14px] sm:text-[16px] font-bold">{fmt.num(last?.c, 2)}</div>
        <span className={clsx("num text-[10px] sm:text-[11px]", up ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
          {fmt.num((last?.c || 0) - (prev?.c || 0), 2)}
        </span>

        <div className="flex-1" />

        <Tip text="Chart timeframe. Signals are still evaluated on completed candles, not the current partial bar." side="bottom">
          <Segmented value={chartTf} onChange={setChartTf} options={["1m", "3m", "5m", "15m"].map((v) => ({ value: v, label: v }))} />
        </Tip>
        {!minimal && (
          <>
            <Tip text="Use spot or futures as the pivot reference." side="bottom">
              <Segmented value={pivotRef} onChange={(v) => setPivotRef(v as any)} options={[{ value: "spot", label: "SPOT" }, { value: "futures", label: "FUT" }]} />
            </Tip>
            <Tip text="Choose the pivot overlay: Fibonacci, classic, Camarilla or previous week." side="bottom">
              <Segmented value={overlay} onChange={(v) => setOverlay(v as any)} options={[{ value: "fib", label: "FIB" }, { value: "classic", label: "CLASSIC" }, { value: "camarilla", label: "CAM" }, { value: "weekly", label: "WEEKLY" }]} />
            </Tip>
          </>
        )}
      </div>

      <div className="flex items-center gap-1 px-2 sm:px-3 py-1 sm:py-1.5 border-b border-[var(--color-line)] text-[10px] sm:text-[11px] flex-wrap">
        <Toggle on={showCalls} onClick={() => setShowCalls((v) => !v)} label="CALLS / DECISIONS" color="#22c55e" tip="Show or hide call arrows, WAIT dots, paper entries, exits and the current call plan." />
        {isLux ? (
          <>
            <Toggle on={showLuxLevels} onClick={() => setShowLuxLevels((v) => !v)} label="SMC LEVELS" color="#ff8a3d" tip="LuxAlgo SMC overlay: premium/discount range + EQ, daily/weekly/monthly highs & lows, active order blocks, FVGs and equal highs/lows. Sanyam pivots/EMA/VWAP/OI overlays are hidden in this mode." />
            <span className="text-[var(--color-dim)] hidden sm:inline">· SMC engine independent of Sanyam</span>
          </>
        ) : minimal ? (
          <span className="hidden sm:flex text-[var(--color-dim)] items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-[#d4d4d8]" /> EMA 9/21
            <span className="w-1.5 h-1.5 rounded-full bg-[#a1a1aa]" /> VWAP
          </span>
        ) : (
          <>
            <Toggle on={showPivots} onClick={() => toggle("showPivots")} label="LEVELS" color="#ff8a3d" tip="Previous-session reference levels. Not used by the scalping engine." />
            <Toggle on={showVwap} onClick={() => toggle("showVwap")} label="VWAP" color="#a1a1aa" tip="Volume-weighted average price for the visible session." />
            <Toggle on={showEma} onClick={() => toggle("showEma")} label="EMA" color="#d4d4d8" tip="EMA 9 / 21 / 50 ribbon. Alignment is part of the trend context." />
            <Toggle on={showOiWalls} onClick={() => toggle("showOiWalls")} label="OI WALLS" color="#f87171" tip="Highest call and put open-interest strikes from the live chain." />
            <Toggle on={showPatterns} onClick={() => setShowPatterns((v) => !v)} label="PATTERNS" color="#ff8a3d" tip="Candlestick patterns that passed the strength filter." />
          </>
        )}
        <div className="flex-1" />
        {chartData.source === "live" && (
          <span className="text-[var(--color-dim)] flex items-center gap-1">
            {isLux ? (
              <>
                <Waves size={10} /> {String(luxData?.colored_trend || "neutral")} · {String(luxData?.premium_discount?.zone || "—")}
                {" "}· ATR {fmt.num(luxData?.atr, 1)} · OB-FVG {[...((luxData?.order_blocks || {}).internal || []), ...((luxData?.order_blocks || {}).swing || [])].filter((o: any) => o?.active).length}/
                {(luxData?.fvgs || []).filter((g: any) => g?.active).length}
                <span className="hidden xl:inline text-[var(--color-dim)]/80">· click a candle for OHLC</span>
              </>
            ) : (
              <>
                <Waves size={10} /> ADX {fmt.num((ind as any)?.adx?.adx, 1)} · RSI {fmt.num(ind?.rsi14, 1)} · ATR {fmt.num(ind?.atr14, 1)}
                <span className="hidden xl:inline text-[var(--color-dim)]/80">· click a candle for OHLC</span>
                {!minimal && <> · VWAP {fmt.num(ind?.vwap?.vwap, 2)} · VolZ {fmt.num(ind?.volume_z, 2)}</>}
              </>
            )}
          </span>
        )}
        {chartData.source === "replay" && (
          <button className="btn btn-ghost !py-0.5 !text-[11px]" onClick={() => { setReplayMode(false); setPlaying(false); }}>
            <RotateCcw size={10} /> Exit replay
          </button>
        )}
      </div>

      <div className="relative flex-1 min-h-[280px]" ref={box}>
        {!chartData.candles.length && (
          <div className="absolute inset-0 flex items-center justify-center text-[12px] text-[var(--color-dim)]">Waiting for the first snapshot…</div>
        )}
        <div className="absolute left-2 top-1.5 z-10 pointer-events-none rounded-md border border-[var(--color-line)] bg-[#08080a]/85 px-2 py-1 text-[10px] sm:text-[11px] leading-relaxed backdrop-blur">
          <div className="flex gap-2 num">
            <span className="text-[var(--color-dim)]">O</span><span>{fmt.num(last?.o, 1)}</span>
            <span className="text-[var(--color-dim)]">H</span><span className="text-[var(--color-up)]">{fmt.num(last?.h, 1)}</span>
            <span className="text-[var(--color-dim)]">L</span><span className="text-[var(--color-down)]">{fmt.num(last?.l, 1)}</span>
            <span className="text-[var(--color-dim)]">C</span><span className={up ? "text-[var(--color-up)]" : "text-[var(--color-down)]"}>{fmt.num(last?.c, 1)}</span>
          </div>
          <div className="flex gap-2 num mt-0.5 text-[var(--color-muted)]">
            {isLux ? (
              <>
                <span>SMC {luxData?.internal?.trend || "—"} / {luxData?.swing?.trend || "—"}</span>
                <span>·</span><span>{luxData?.premium_discount?.zone || "—"} zone</span>
              </>
            ) : (
              <>
                <span>EMA {ind?.ema_alignment || "—"}</span>
                <span>·</span><span>{ind?.vwap?.above ? "Above VWAP" : "Below VWAP"}</span>
              </>
            )}
          </div>
          {showCalls && callPlan && (
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 border-t border-white/5 pt-1 text-[10.5px]">
              <span className="num text-[#d4d4d8]">CALL ENTRY {fmt.num(callPlan.entry, 1)}</span>
              {callPlan.targets.map((t: number, i: number) => (
                <span key={i} className="num text-[var(--color-up)]">T{i + 1} {fmt.num(t, 1)}</span>
              ))}
              <span className="text-[var(--color-dim)]">{callPlan.name}</span>
            </div>
          )}
        </div>
      </div>

      {selectedCandle && (
        <div className="border-t border-[var(--color-line)] bg-[#0b0b0e] px-3 py-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px]">
          <span className="num font-semibold text-[var(--color-orange)]">{selectedCandle.time || "—"}</span>
          <span className="num text-[var(--color-muted)]">
            O {fmt.num(selectedCandle.candle.o, 1)} · H {fmt.num(selectedCandle.candle.h, 1)} · L {fmt.num(selectedCandle.candle.l, 1)} · C {fmt.num(selectedCandle.candle.c, 1)}
          </span>
          <span className={clsx("num font-medium", selectedCandle.change >= 0 ? "text-[var(--color-up)]" : "text-[var(--color-down)]")}>
            {selectedCandle.change >= 0 ? "+" : ""}{fmt.num(selectedCandle.change, 1)} ({selectedCandle.change >= 0 ? "+" : ""}{fmt.num(selectedCandle.changePct, 2)}%)
          </span>
          <span className="text-[var(--color-dim)] num">Range {fmt.num(selectedCandle.range, 1)}</span>
          <span className="text-[var(--color-dim)] num">Vol {Number(selectedCandle.candle.v || 0) > 0 ? fmt.num(selectedCandle.candle.v, 0) : "—"}</span>
          <div className="flex-1" />
          {[...selectedCandle.calls, ...selectedCandle.positions, ...selectedCandle.trades].length === 0 ? (
            <span className="text-[var(--color-dim)]">No call or trade on this candle.</span>
          ) : (
            <div className="flex items-center gap-1.5 flex-wrap">
              {selectedCandle.calls.map((s, i) => (
                <Chip key={`c${i}`} tone={String(s.action).startsWith("BUY") ? (s.action === "BUY_CE" ? "up" : "down") : "muted"}>
                  {String(s.action).startsWith("BUY") ? `${s.action === "BUY_CE" ? "CE" : "PE"} ${s.confidence}` : "WAIT"}
                </Chip>
              ))}
              {selectedCandle.positions.map((p, i) => (
                <Chip key={`p${i}`} tone="info">OPEN {Math.round(Number(p.strike))}{p.option_type}</Chip>
              ))}
              {selectedCandle.trades.map((t, i) => (
                <Chip key={`t${i}`} tone={Number(t.realized_pnl || 0) >= 0 ? "up" : "down"}>
                  {t.exit_reason || "TRADE"} {Number(t.realized_pnl || 0) >= 0 ? "+" : ""}{fmt.inr(t.realized_pnl)}
                </Chip>
              ))}
            </div>
          )}
          <Tip text="Clear the selected candle." side="left">
            <button className="btn btn-ghost !px-2 !py-1 !text-[10.5px]" onClick={() => setSelectedCandle(null)}>Clear</button>
          </Tip>
        </div>
      )}

      {replayMode && replay && (
        <div className="border-t border-[var(--color-line)] bg-[#111114] px-3 py-2 flex items-center gap-2">
          <button className="btn !px-2 !py-1" title={playing ? "Pause replay" : "Play replay"} onClick={() => setPlaying((v) => !v)}>
            {playing ? <Pause size={12} /> : <Play size={12} />}
          </button>
          <span className="text-[11px] text-[var(--color-dim)] num w-[76px]">{chartData.candles[chartData.candles.length - 1]?.time || "—"}</span>
          <input
            type="range" title="Scrub through the replay." min={5} max={totalReplay} value={Math.min(replayStep, totalReplay)}
            onChange={(e) => { setPlaying(false); setReplayStep(Number(e.target.value)); }}
            className="flex-1 accent-[#22c55e]"
          />
          <span className="text-[11px] text-[var(--color-muted)] num">{Math.min(replayStep, totalReplay)}/{totalReplay}</span>
          <span className="text-[10.5px] text-[var(--color-dim)]">Replay {replay.date} · {replay.scenario}</span>
          <Segmented value="5m" onChange={() => {}} options={[{ value: "5m", label: "5m" }]} size="xs" />
        </div>
      )}
    </section>
  );
}

function Toggle({ on, onClick, label, color, tip }: { on: boolean; onClick: () => void; label: string; color: string; tip?: string }) {
  const button = (
    <button
      onClick={onClick}
      className={clsx("flex items-center gap-1 rounded px-1.5 py-0.5 border transition", on ? "border-[var(--color-line2)] bg-[#1e1e24] text-[var(--color-fg)]" : "border-transparent text-[var(--color-dim)]")}
    >
      {on ? <Eye size={10} /> : <EyeOff size={10} />}
      <span className="w-1.5 h-1.5 rounded-full" style={{ background: on ? color : "#3a3a45" }} />
      {label}
    </button>
  );
  return tip ? <Tip text={tip} side="bottom">{button}</Tip> : button;
}
