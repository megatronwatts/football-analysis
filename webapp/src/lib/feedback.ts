"use client";

/** Sound effects and haptics (Settings, Preferences). The two switches are kept on this device as well as on the account. */
const KEY = "fb_feel";

export function saveFeel(sound: boolean, haptics: boolean) {
  localStorage.setItem(KEY, JSON.stringify({ sound, haptics }));
}

function feel(): { sound: boolean; haptics: boolean } {
  try { return { sound: true, haptics: true, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; }
  catch { return { sound: true, haptics: true }; }
}

/** The match effects (fire, ribbons, goal animation). Kept on this device only: a slow phone is a reason to switch them off. */
const FX = "fb_effects";
export const effectsOn = () => { try { return localStorage.getItem(FX) !== "0"; } catch { return true; } };
export function setEffects(on: boolean) { try { localStorage.setItem(FX, on ? "1" : "0"); } catch { /* private window: lasts for this page */ } window.dispatchEvent(new Event(FX)); }
export const onEffects = (f: () => void) => { window.addEventListener(FX, f); return () => window.removeEventListener(FX, f); };

let arena: { ctx: AudioContext; noise: AudioBuffer } | null = null;
function openArena() {
  if (arena || !feel().sound || !navigator.userActivation?.hasBeenActive) return;
  try {
    const ctx = new AudioContext(), noise = ctx.createBuffer(1, ctx.sampleRate * 2.4, ctx.sampleRate), d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    arena = { ctx, noise };
    void ctx.suspend();
  } catch { /* no audio available */ }
}
/** Opening the sound device can take most of a second, so it is done ahead of time and never while a goal is on screen.
 *  Browsers only allow it once the visitor has touched the page. Returns the clean-up. */
export function readyGoalSound() {
  const t = setTimeout(openArena, 1200);
  const touch = () => { openArena(); if (arena) off(); };
  const off = () => { clearTimeout(t); window.removeEventListener("pointerup", touch); window.removeEventListener("keyup", touch); };
  window.addEventListener("pointerup", touch); window.addEventListener("keyup", touch);
  return off;
}

/** A rush of air, then a deep hit when the ball reaches the screen. Made from noise and one low tone. */
export function goalSound() {
  const f = feel();
  if (f.haptics && typeof navigator !== "undefined" && "vibrate" in navigator) navigator.vibrate([0, 900, 90, 50, 60]);
  if (!f.sound || !arena) return;
  const { ctx, noise } = arena, called = performance.now();
  void ctx.resume().then(() => {
    const late = (performance.now() - called) / 1000;
    if (late > 0.8) return;                       // too late to match the picture
    const t = ctx.currentTime, hit = t + 0.95 - late;
    const air = ctx.createBufferSource(), band = ctx.createBiquadFilter(), g = ctx.createGain();
    air.buffer = noise; band.type = "bandpass"; band.Q.value = 0.9;
    band.frequency.setValueAtTime(250, t); band.frequency.exponentialRampToValueAtTime(2600, hit); band.frequency.exponentialRampToValueAtTime(160, hit + 1.3);
    g.gain.setValueAtTime(0.001, t); g.gain.exponentialRampToValueAtTime(0.16, hit - 0.05); g.gain.setValueAtTime(0.3, hit); g.gain.exponentialRampToValueAtTime(0.001, hit + 1.35);
    air.connect(band).connect(g).connect(ctx.destination); air.start(t); air.stop(hit + 1.4);
    const low = ctx.createOscillator(), lg = ctx.createGain();
    low.frequency.setValueAtTime(130, hit); low.frequency.exponentialRampToValueAtTime(38, hit + 0.5);
    lg.gain.setValueAtTime(0.4, hit); lg.gain.exponentialRampToValueAtTime(0.001, hit + 0.8);
    low.connect(lg).connect(ctx.destination); low.start(hit); low.stop(hit + 0.85);
    air.onended = () => void ctx.suspend();
  }).catch(() => { /* no audio available: stay silent */ });
}

type Cue = "placed" | "won" | "lost" | "error";
const TONES: Record<Cue, [number, number][]> = {
  placed: [[660, 0.09], [880, 0.12]],
  won: [[523, 0.1], [659, 0.1], [784, 0.2]],
  lost: [[330, 0.14], [262, 0.22]],
  error: [[200, 0.2]],
};
const BUZZ: Record<Cue, number[]> = { placed: [30], won: [40, 40, 80], lost: [120], error: [80, 60, 80] };

export function cue(c: Cue) {
  const f = feel();
  if (f.haptics && typeof navigator !== "undefined" && "vibrate" in navigator) navigator.vibrate(BUZZ[c]);
  if (!f.sound) return;
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new AC();
    let t = ctx.currentTime;
    for (const [hz, len] of TONES[c]) {
      const o = ctx.createOscillator(); const g = ctx.createGain();
      o.frequency.value = hz; g.gain.setValueAtTime(0.12, t); g.gain.exponentialRampToValueAtTime(0.001, t + len);
      o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + len); t += len;
    }
    setTimeout(() => ctx.close(), (t - ctx.currentTime) * 1000 + 200);
  } catch { /* no audio available: stay silent */ }
}
