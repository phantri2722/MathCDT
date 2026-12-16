let audioCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return null;
  const Ctor = window.AudioContext ?? (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctor) return null;
  if (!audioCtx) audioCtx = new Ctor();
  if (audioCtx.state === "suspended") void audioCtx.resume().catch(() => undefined);
  return audioCtx;
}

function beep(ctx: AudioContext, freq: number, delaySec: number, durationSec: number) {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = "sine";
  osc.frequency.value = freq;
  const start = ctx.currentTime + delaySec;
  gain.gain.setValueAtTime(0.05, start);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + durationSec);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(start);
  osc.stop(start + durationSec);
}

/** Play a subtle non-intrusive earcon for mathematical step outcomes when enabled by user preferences. */
export function playFeedbackTone(kind: "valid" | "completed" | "invalid"): void {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    if (kind === "valid") {
      beep(ctx, 523.25, 0, 0.09);
    } else if (kind === "completed") {
      beep(ctx, 523.25, 0, 0.09);
      beep(ctx, 659.25, 0.1, 0.12);
    } else {
      beep(ctx, 246.94, 0, 0.11);
    }
  } catch {
    // Ignore audio context errors on restricted browsers.
  }
}
