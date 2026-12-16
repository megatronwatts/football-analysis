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
