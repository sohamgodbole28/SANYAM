"use client";

// One shared AudioContext. Browsers block audio until the first user gesture,
// so the app unlocks it on the first pointer/key event and reuses it for every
// BUY/SELL alert. Creating a context per alert leaks contexts and can be muted
// by the autoplay policy.
let ctx: AudioContext | null = null;

function context(): AudioContext | null {
  if (typeof window === "undefined") return null;
  try {
    const Ctx = window.AudioContext || (window as any).webkitAudioContext;
    if (!Ctx) return null;
    if (!ctx) ctx = new Ctx();
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    return ctx;
  } catch {
    return null;
  }
}

export function unlockAudio() {
  const c = context();
  if (c && c.state === "suspended") c.resume().catch(() => {});
}

export function playCallSound(kind: "BUY" | "SELL") {
  const c = context();
  if (!c) return;
  const notes = kind === "BUY" ? [523.25, 659.25, 783.99] : [783.99, 587.33, 392.0];
  notes.forEach((freq, i) => {
    const at = c.currentTime + i * 0.11;
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = kind === "BUY" ? "triangle" : "sine";
    osc.frequency.setValueAtTime(freq, at);
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(0.11, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.34);
    osc.connect(gain).connect(c.destination);
    osc.start(at);
    osc.stop(at + 0.36);
  });
}
