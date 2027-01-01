"use client";

import { useEffect, useState } from "react";
import { Switch } from "@/components/Switch";
import { api } from "@/lib/api";
import { cue, effectsOn, saveFeel, setEffects } from "@/lib/feedback";
import type { Prefs } from "@/lib/types";

type Theme = "system" | "light" | "dark";

export default function Preferences() {
  const [p, setP] = useState<Prefs | null>(null);
  const [fx, setFx] = useState(true);
  useEffect(() => setFx(effectsOn()), []);
  const [error, setError] = useState("");
  const [theme, setTheme] = useState<Theme>("system");

  useEffect(() => {
    api<Prefs>("/api/me/prefs").then((x) => { setP(x); saveFeel(x.sound, x.haptics); }).catch((e) => setError((e as Error).message));
    const t = localStorage.getItem("fb_theme");
    setTheme(t === "light" || t === "dark" ? t : "system");
  }, []);

  const pickTheme = (t: Theme) => {
    setTheme(t);
    const root = document.documentElement;
    if (t === "system") {
      localStorage.removeItem("fb_theme");
      root.dataset.theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
    } else { localStorage.setItem("fb_theme", t); root.dataset.theme = t; }
  };

  const feel = async (key: "sound" | "haptics", v: boolean) => {
    if (!p) return;
    const next = { ...p, [key]: v };
    setP(next); saveFeel(next.sound, next.haptics);
    try { await api("/api/me/prefs", { method: "PUT", body: { [key]: v } }); setError(""); if (v) cue("placed"); }
    catch (e) { setP(p); saveFeel(p.sound, p.haptics); setError((e as Error).message); }
  };

  return (
    <>
      <h1>Preferences</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="card">
        <h2>Appearance</h2>
        <p className="muted">Select how you want your UI theme to appear.</p>
        <div className="chips" role="radiogroup" aria-label="Theme">
          {([["system", "System default"], ["light", "Light"], ["dark", "Dark"]] as [Theme, string][]).map(([k, label]) => (
            <button key={k} role="radio" aria-checked={theme === k} className={`chip ${theme === k ? "on" : ""}`} onClick={() => pickTheme(k)}>{label}</button>
          ))}
        </div>
      </section>
      <section className="card">
        <h2>Sounds &amp; Haptics</h2>
        {!p ? <div className="spinner" aria-label="Loading" /> : (
          <>
            <Switch label="Sound effects" hint="A short sound when you place a bet, when a bet settles and when a goal goes in." checked={p.sound} onChange={(v) => feel("sound", v)} />
            <Switch label="Match effects" hint="Fire, ribbons and the goal animation over live games. Saved on this device." checked={fx} onChange={(v) => { setEffects(v); setFx(v); }} />
            <Switch label="Haptic feedback" hint="Vibrates when you place a bet and when a bet settles (phones only)." checked={p.haptics} onChange={(v) => feel("haptics", v)} />
          </>
        )}
      </section>
      <section className="card">
        <h2>App Language</h2>
        <label htmlFor="lang" className="sr-only">App language</label>
        <select id="lang" value="en" disabled aria-describedby="lang-hint"><option value="en">English</option></select>
        <small id="lang-hint" className="muted">English is the only language for now.</small>
      </section>
    </>
  );
}
