"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Choice, GameTags, WhoCanWatch } from "@/components/Choice";
import { Seal } from "@/components/Icon";
import { BOX, Logo } from "@/components/Logo";
import { Modal } from "@/components/Modal";
import { Switch } from "@/components/Switch";
import { ThemeToggle } from "@/components/ThemeToggle";
import { api, getToken } from "@/lib/api";
import type { Prefs } from "@/lib/types";

/** "Set up Your Stream": shown once after the first box is online. Everything here can be changed later in Streamer Settings. */
export default function StreamSetup() {
  const router = useRouter();
  const [p, setP] = useState<Prefs | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!getToken()) return void router.replace("/login");
    api<Prefs>("/api/me/prefs").then((x) => (x.stream_setup ? router.replace("/dashboard") : setP(x))).catch((e) => setError((e as Error).message));
  }, [router]);

  const save = async (skip: boolean) => {
    if (!p) return;
    setBusy(true); setError("");
    try {
      await api("/api/me/prefs", { method: "PUT", body: skip ? { stream_setup: true } : {
        interests: p.interests, visibility: p.visibility, schedule_ahead: p.schedule_ahead, auto_start: p.auto_start, reactions: p.reactions, stream_setup: true } });
      if (skip) router.replace("/dashboard"); else setDone(true);
    } catch (e) { setError((e as Error).message); setBusy(false); }
  };

  return (
    <main className="wide-form">
      <header className="row between"><Logo /><ThemeToggle /></header>
      <h1>Set up Your Stream</h1>
      <p className="muted">A few quick things before you go live. You can change any of this later in Streamer settings.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!p ? (error ? null : <div className="spinner" aria-label="Loading" />) : (
        <>
          <h2>Interests</h2>
          <section className="card">
            <h3>Games You Play</h3>
            <p className="muted small-text">Bettors will see these as filter tags on your channel. Select at least one.</p>
            <GameTags value={p.interests} min={1} onChange={(interests) => setP({ ...p, interests })} />
          </section>
          <h2>Who Can Watch your Stream</h2>
          <section className="card"><WhoCanWatch value={p.visibility} onChange={(visibility) => setP({ ...p, visibility })} /></section>
          <h2>Scheduling Your Games</h2>
          <section className="card">
            <Choice name="Scheduling your games" value={p.schedule_ahead ? "ahead" : "now"} onChange={(v) => setP({ ...p, schedule_ahead: v === "ahead" })} options={[
              { value: "now", title: "I will just go live when I am ready", hint: "No schedule needed. You will show up under Live Now once you start streaming." },
              { value: "ahead", title: "I want to schedule my streams in advance", hint: "Bettors will see your upcoming sessions under Starting Soon and can set reminders." },
            ]} />
            {p.schedule_ahead && <p className="notice small-text">You can schedule your first stream from your streamer dashboard after finishing setup.</p>}
          </section>
          <h2>Stream preferences</h2>
          <section className="card"><Switch label={`Auto-start stream when ${BOX} connects`} hint="Skip manually pressing go live each time." checked={p.auto_start} onChange={(auto_start) => setP({ ...p, auto_start })} /></section>
          <section className="card"><Switch label="Show live reactions overlay" hint="Bettor reactions appear on your stream." checked={p.reactions} onChange={(reactions) => setP({ ...p, reactions })} /></section>
          <div className="setup-actions narrow-actions">
            <button className="btn primary" disabled={busy} onClick={() => save(false)}>Finish Setup</button>
            <button className="btn" disabled={busy} onClick={() => save(true)}>Skip For Now</button>
          </div>
        </>
      )}
      {done && (
        <Modal title="You’re All Set" onClose={() => router.replace("/dashboard")}>
          <div className="center">
            <Seal tone="ok" /><h3>You Are Ready to Stream</h3>
            <p className="muted">Your preferences are saved. Head to your dashboard whenever you are ready to go live.</p>
          </div>
          <Link className="btn primary block" href="/dashboard">Go to Dashboard</Link>
        </Modal>
      )}
    </main>
  );
}
