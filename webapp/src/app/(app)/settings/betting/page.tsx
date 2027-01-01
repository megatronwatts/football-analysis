"use client";

import { useEffect, useState } from "react";
import { GameTags } from "@/components/Choice";
import { Switch } from "@/components/Switch";
import { useMoney } from "@/lib/money";
import { usePrefs } from "@/lib/usePrefs";

export default function BettingPreferences() {
  const { prefs: p, set, error } = usePrefs();
  const { naira } = useMoney();
  const [stake, setStake] = useState("");
  const saved = p?.default_stake;
  useEffect(() => { if (saved !== undefined) setStake(String(saved)); }, [saved]);
  const keep = () => { const n = Number(stake); if (n > 0 && n !== saved) set({ default_stake: n }); else if (saved) setStake(String(saved)); };
  return (
    <>
      <h1>Betting Preferences</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!p ? (error ? null : <div className="spinner" aria-label="Loading" />) : <>
        <section className="card"><h2>Games You Like to Watch</h2><p className="muted small-text">We use this to personalize your Games tab and suggest streams worth watching.</p><GameTags value={p.watch} onChange={(watch) => set({ watch })} /></section>
        <section className="card">
          <label htmlFor="d-stake">Default Stake ({naira ? "₦" : "play coins"})</label>
          <input id="d-stake" inputMode="numeric" value={stake} aria-describedby="d-hint" onChange={(e) => setStake(e.target.value.replace(/\D/g, "").slice(0, 6))} onBlur={keep} onKeyDown={(e) => { if (e.key === "Enter") keep(); }} />
          <small id="d-hint" className="muted">Pre-fills the amount when you place a bet.</small>
          <Switch label="Confirm Before Placing a Bet" hint="Adds a final review step so you do not bet by accident." checked={p.confirm_bet} onChange={(confirm_bet) => set({ confirm_bet })} />
        </section>
        <section className="card"><h2>Privacy</h2><Switch label="Show My Profile on the Leaderboard" hint="Turn off to keep your rank, wins, and stats private from other bettors." checked={p.public_profile} onChange={(public_profile) => set({ public_profile })} /></section>
      </>}
    </>
  );
}
