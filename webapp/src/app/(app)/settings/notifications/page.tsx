"use client";

import { useEffect, useState } from "react";
import { Switch } from "@/components/Switch";
import { api } from "@/lib/api";
import { useMoney } from "@/lib/money";
import type { Prefs } from "@/lib/types";

export default function NotificationSettings() {
  const { naira } = useMoney();
  const [p, setP] = useState<Prefs | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Prefs>("/api/me/prefs").then(setP).catch((e) => setError((e as Error).message)); }, []);

  const set = async (group: "push" | "email", key: string, v: boolean) => {
    if (!p) return;
    const before = p;
    setP({ ...p, [group]: { ...p[group], [key]: v } });          // switch at once, undo if the server says no
    try { setP(await api<Prefs>("/api/me/prefs", { method: "PUT", body: { [group]: { [key]: v } } })); setError(""); }
    catch (e) { setP(before); setError((e as Error).message); }
  };

  return (
    <>
      <h1>Notifications</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!p ? <div className="spinner" aria-label="Loading" /> : (
        <>
          <section className="card">
            <h2>In-app Notifications</h2>
            <Switch label="Bet settled" hint="The moment a bet you placed wins, loses or is refunded." checked={p.push.bet_settled} onChange={(v) => set("push", "bet_settled", v)} />
            <Switch label={naira ? "Deposits and withdrawals" : "Wallet activity"} hint={naira ? "When a deposit is credited, and when a withdrawal is sent or fails." : "When play coins are added to your wallet."} checked={p.push.wallet} onChange={(v) => set("push", "wallet", v)} />
            <Switch label="Live game starting" hint="When a game you set a reminder for goes live." checked={p.push.reminder} onChange={(v) => set("push", "reminder", v)} />
            <Switch label="Streamer goes live" hint="When someone you have bet on before starts streaming." checked={p.push.game_live} onChange={(v) => set("push", "game_live", v)} />
            <Switch label="Leaderboard moves" hint="When you climb the all-time leaderboard." checked={p.push.rank} onChange={(v) => set("push", "rank", v)} />
          </section>
          <section className="card">
            <h2>Email Notifications</h2>
            <Switch label="Bet settled" hint="A short email whenever one of your bets is settled." checked={p.email.bet_settled} onChange={(v) => set("email", "bet_settled", v)} />
            {naira && <Switch label="Deposit and withdrawal receipts" hint="An email for every deposit and withdrawal, for your records." checked={p.email.wallet} onChange={(v) => set("email", "wallet", v)} />}
          </section>
          <p className="muted small-text">Notifications show here and on the bell. Phone push notifications are not available yet.</p>
        </>
      )}
    </>
  );
}
