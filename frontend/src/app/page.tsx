"use client";

import { useEffect } from "react";
import clsx from "clsx";
import MinimalHeader from "@/components/MinimalHeader";
import ChartPanel from "@/components/ChartPanel";
import AICallPanel from "@/components/AICallPanel";
import LuxCallPanel from "@/components/LuxCallPanel";
import LuxGuideModal from "@/components/LuxGuideModal";
import PaperWorkspace from "@/components/PaperWorkspace";
import AutonomousReplay from "@/components/AutonomousReplay";
import SettingsModal from "@/components/SettingsModal";
import CallAlert from "@/components/CallAlert";
import CallOfferPopup from "@/components/CallOfferPopup";
import PersonaCard from "@/components/PersonaCard";
import LuxPanel from "@/components/LuxPanel";
import { useStore } from "@/lib/store";
import { unlockAudio } from "@/lib/audio";
import { WS_BASE } from "@/lib/api";

const INTERVALS: Record<string, number> = {
  "1m": 60_000, "2m": 120_000, "3m": 180_000, "4m": 240_000,
  "5m": 300_000, "6m": 360_000, "7m": 420_000, "10m": 600_000, "15m": 900_000,
};

export default function Home() {
  const hydrate = useStore((s) => s.hydrate);
  const fetchState = useStore((s) => s.fetchState);
  const scan = useStore((s) => s.scan);
  const autoScan = useStore((s) => s.autoScan);
  const scenario = useStore((s) => s.scenario);
  const simTime = useStore((s) => s.simTime);
  const view = useStore((s) => s.view);
  const booted = useStore((s) => s.booted);
  const scanning = useStore((s) => s.scanning);
  const signals = useStore((s) => s.signals);
  const paperMode = useStore((s) => s.settings?.paper?.mode);
  const instantTrigger = useStore((s) => s.settings?.risk?.decision_trigger === "instant");
  const engineMode = useStore((s) => s.engineMode);
  const guideOpen = useStore((s) => s.guideOpen);
  const setGuideOpen = useStore((s) => s.setGuideOpen);

  useEffect(() => {
    hydrate();
    const t = setInterval(() => fetchState({ silent: true }), 6000);
    return () => clearInterval(t);
  }, [hydrate, fetchState]);

  useEffect(() => {
    // Live feed socket: the backend pushes the V3 index tick and rolling candles
    // about once per second. The REST /api/state poll remains the fallback and
    // keeps settings, positions and the full chain in sync.
    let ws: WebSocket | null = null;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const connect = () => {
      if (stopped) return;
      try {
        ws = new WebSocket(`${WS_BASE}/ws/live`);
      } catch {
        timer = setTimeout(connect, 3000);
        return;
      }
      ws.onmessage = (ev) => {
        try {
          useStore.getState().applyLiveTick(JSON.parse(ev.data));
        } catch {}
      };
      ws.onclose = () => {
        if (!stopped) timer = setTimeout(connect, 3000);
      };
      ws.onerror = () => {
        try { ws?.close(); } catch {}
      };
    };
    connect();
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      try { ws?.close(); } catch {}
    };
  }, []);

  useEffect(() => {
    // Browsers block audio until the first user gesture. Unlock once so an
    // auto-scan BUY/SELL alert can still make a sound later.
    const unlock = () => unlockAudio();
    window.addEventListener("pointerdown", unlock, { once: true });
    window.addEventListener("keydown", unlock, { once: true });
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  useEffect(() => {
    if (autoScan === "off") return;
    // In autonomous paper mode and instant-trigger mode the backend owns the
    // scan cadence. Running the browser scan too would duplicate decisions.
    if (paperMode === "autonomous" || instantTrigger) return;
    const interval = INTERVALS[autoScan] || (Number(String(autoScan).replace("m", "")) || 5) * 60_000;
    const t = setInterval(() => {
      if (!useStore.getState().scanning) scan(false, true);
    }, interval);
    return () => clearInterval(t);
  }, [autoScan, scan, paperMode, instantTrigger]);

  useEffect(() => {
    fetchState({ silent: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenario, simTime]);

  useEffect(() => {
    if (booted && !signals.length && !scanning) scan(false, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [booted]);

  return (
    <div className={clsx("flex h-screen flex-col overflow-hidden", engineMode === "luxalgo" && "lux-mode")}>
      <MinimalHeader />
      {view === "signals" ? (
        engineMode === "luxalgo" ? (
          <main className="flex-1 min-h-0 p-2.5 sm:p-3 flex flex-col gap-3 overflow-y-auto overscroll-contain">
            <div className="flex-1 min-h-[420px] xl:min-h-[360px] grid grid-cols-1 xl:grid-cols-[minmax(0,1.3fr)_minmax(380px,0.92fr)] xl:grid-rows-[minmax(0,1fr)] gap-3">
              <div className="h-[48vh] min-h-[360px] xl:h-full xl:min-h-0 min-w-0 overflow-hidden">
                <ChartPanel minimal />
              </div>
              <div className="h-[540px] max-h-[72vh] xl:h-full xl:max-h-none xl:min-h-0 min-w-0 overflow-hidden">
                <LuxPanel />
              </div>
            </div>
            <div className="shrink-0 h-[380px] xl:h-[348px] min-h-[340px] overflow-hidden">
              <LuxCallPanel />
            </div>
          </main>
        ) : (
        <main className="flex-1 min-h-0 p-2.5 sm:p-3 grid grid-cols-1 min-[1024px]:grid-cols-[minmax(0,1fr)_380px] min-[1024px]:grid-rows-[minmax(0,1fr)] gap-3 overflow-y-auto overscroll-contain min-[1024px]:overflow-hidden">
          <div className="min-w-0 flex flex-col gap-3 min-[1024px]:min-h-0">
            <div className="h-[56vh] min-h-[420px] max-h-[720px] min-[1024px]:h-auto min-[1024px]:flex-1 min-[1024px]:min-h-[340px]">
              <ChartPanel minimal />
            </div>
            <div className="shrink-0 min-[1024px]:max-h-[42%] min-[1024px]:overflow-y-auto overscroll-contain">
              <PersonaCard />
            </div>
          </div>
          <div className="min-h-0 h-[70vh] min-h-[440px] min-[1024px]:h-auto overflow-hidden">
            <AICallPanel />
          </div>
        </main>
        )
      ) : view === "replay" ? (
        <main className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-3">
          <AutonomousReplay />
        </main>
      ) : (
        <main className="flex-1 min-h-0 overflow-hidden flex">
          <PaperWorkspace />
        </main>
      )}
      <SettingsModal />
      <LuxGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />
      <CallAlert />
      <CallOfferPopup />
    </div>
  );
}
