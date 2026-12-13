"use client";

import { useEffect } from "react";
import MinimalHeader from "@/components/MinimalHeader";
import ChartPanel from "@/components/ChartPanel";
import AICallPanel from "@/components/AICallPanel";
import PaperWorkspace from "@/components/PaperWorkspace";
import AutonomousReplay from "@/components/AutonomousReplay";
import SettingsModal from "@/components/SettingsModal";
import CallAlert from "@/components/CallAlert";
import { useStore } from "@/lib/store";
import { unlockAudio } from "@/lib/audio";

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

  useEffect(() => {
    hydrate();
    const t = setInterval(() => fetchState({ silent: true }), 6000);
    return () => clearInterval(t);
  }, [hydrate, fetchState]);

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
    // In autonomous paper mode the backend owns the scan cadence. Running the
    // browser scan too would duplicate decisions and AI calls.
    if (paperMode === "autonomous") return;
    const interval = INTERVALS[autoScan] || (Number(String(autoScan).replace("m", "")) || 5) * 60_000;
    const t = setInterval(() => {
      if (!useStore.getState().scanning) scan(false, true);
    }, interval);
    return () => clearInterval(t);
  }, [autoScan, scan, paperMode]);

  useEffect(() => {
    fetchState({ silent: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenario, simTime]);

  useEffect(() => {
    if (booted && !signals.length && !scanning) scan(false, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [booted]);

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <MinimalHeader />
      {view === "signals" ? (
        <main className="flex-1 min-h-0 p-3 grid grid-cols-1 min-[980px]:grid-cols-[minmax(0,1fr)_380px] gap-3">
          <div className="min-h-0 h-[44vh] min-[980px]:h-auto">
            <ChartPanel minimal />
          </div>
          <div className="min-h-0 h-[56vh] min-[980px]:h-auto">
            <AICallPanel />
          </div>
        </main>
      ) : view === "replay" ? (
        <main className="flex-1 min-h-0 overflow-y-auto p-3">
          <AutonomousReplay />
        </main>
      ) : (
        <main className="flex-1 min-h-0 overflow-hidden">
          <PaperWorkspace />
        </main>
      )}
      <SettingsModal />
      <CallAlert />
    </div>
  );
}
