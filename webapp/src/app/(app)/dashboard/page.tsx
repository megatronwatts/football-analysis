"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { GoLiveModal } from "@/components/GoLive";
import { Icon } from "@/components/Icon";
import { BOX } from "@/components/Logo";
import { ScheduleModal } from "@/components/ScheduleModal";
import { api } from "@/lib/api";
import { planned } from "@/lib/format";
import { GAME_NAMES, type Me, type Schedule, type StreamStats } from "@/lib/types";
import { useBoxes } from "@/lib/useBoxes";
import { usePrefs } from "@/lib/usePrefs";

export default function Dashboard() {
  const router = useRouter();
  const { boxes, error, reload } = useBoxes(false);
  const { prefs } = usePrefs();
  const [me, setMe] = useState<Me | null>(null);
  const [stats, setStats] = useState<StreamStats | null>(null);
  const [plans, setPlans] = useState<Schedule[] | null>(null);
  const [chosen, setChosen] = useState("");
  const [game, setGame] = useState("");
  const [dialog, setDialog] = useState<"" | "live" | "schedule">("");
  const [problem, setProblem] = useState("");

  const loadPlans = useCallback(() => {
    api<{ items: Schedule[] }>("/api/schedules").then((d) => setPlans(d.items.filter((s) => s.own))).catch(() => setPlans([]));
  }, []);
  useEffect(() => {
    api<Me>("/api/me").then(setMe).catch(() => {});
    api<StreamStats>("/api/me/streaming").then(setStats).catch(() => {});
    loadPlans();
  }, [loadPlans]);

  const connected = boxes?.some((b) => b.online);
  const box = boxes?.find((b) => b.id === chosen) ?? boxes?.find((b) => b.live) ?? boxes?.find((b) => b.online) ?? boxes?.[0];
  const playing = game || prefs?.stream_game || prefs?.interests[0] || "Football";
  const remove = async (s: Schedule) => {
    if (!window.confirm(`Remove your ${s.game} stream planned for ${planned(s.starts_at)}?`)) return;
    try { await api(`/api/schedules/${s.id}`, { method: "DELETE" }); setProblem(""); loadPlans(); } catch (e) { setProblem((e as Error).message); }
  };

  return (
    <div className="stack">
      <header>
        <div className="row wrap">
          <h1>Welcome back{me ? `, ${(me.name || me.username).split(" ")[0]}` : ""}</h1>
          {boxes && boxes.length > 0 && <span className={`pill ${connected ? "ok" : ""}`}>{BOX} {connected ? "connected" : "offline"}</span>}
        </div>
        <p className="muted">Here is your streaming hub</p>
      </header>
      {(error || problem) && <p className="error" role="alert">{error || problem} {error && <button className="link" onClick={reload}>Retry</button>}</p>}

      <section className="card">
        {boxes === null ? <div className="spinner" aria-label="Loading" /> : boxes.length === 0 ? (
          <>
            <h2>Set up your {BOX}™</h2>
            <p className="muted">Claim your box with the codes on its label, then connect it to your Wi-Fi.</p>
            <Link className="btn primary" href="/setup">Set up a {BOX}</Link>
          </>
        ) : (
          <>
            <h2>Ready to go live?</h2>
            <p className="muted">Pick a game and start streaming straight from {BOX}.</p>
            <label className="sr-only" htmlFor="game">Select game</label>
            <select id="game" value={playing} onChange={(e) => setGame(e.target.value)} disabled={box?.live}>{GAME_NAMES.map((g) => <option key={g}>{g}</option>)}</select>
            {boxes.length > 1 && (
              <><label htmlFor="box">{BOX}</label>
                <select id="box" value={box?.id ?? ""} onChange={(e) => setChosen(e.target.value)}>
                  {boxes.map((b) => <option key={b.id} value={b.id}>{b.name || b.id} · {b.live ? "Live" : b.online ? "Online" : "Offline"}</option>)}
                </select></>
            )}
            <div className="row wrap card-actions">
              {box?.live
                ? <button className="btn primary" onClick={() => router.push(`/live/${encodeURIComponent(box.id)}`)}>Open Your Live Stream</button>
                : <button className="btn" disabled={!box} onClick={() => setDialog("live")}>Go Live</button>}
            </div>
          </>
        )}
      </section>

      <h2>Settings</h2>
      <button type="button" className="card setting" onClick={() => setDialog("schedule")} disabled={!boxes?.length}>
        <span className="round"><Icon name="calendar" /></span><span><b>Schedule a Game</b><small>Let bettors set reminders in advance</small></span>
      </button>
      <Link className="card setting" href="/devices">
        <span className="round"><Icon name="box" /></span><span><b>Manage Device</b><small>{BOX} settings and connections</small></span>
      </Link>

      <h2>Upcoming Scheduled Streams</h2>
      {plans === null ? <div className="spinner" aria-label="Loading" /> : plans.length === 0 ? (
        <div className="quiet-empty"><Icon name="calendar" size={30} /><b>No Scheduled Stream Yet</b><p className="muted">Schedule one so bettors can set reminders to watch your stream later.</p></div>
      ) : plans.map((s) => (
        <div key={s.id} className="card row between">
          <div><b>{s.game}</b> <span className="pill small">{s.visibility === "public" ? "Public" : "Invited only"}</span>
            <small className="muted block-line">{planned(s.starts_at)} · {s.interested} interested</small></div>
          <button className="link muted" onClick={() => remove(s)} aria-label={`Remove ${s.game} stream`}><Icon name="trash" /></button>
        </div>
      ))}

      <h2>Your Streaming Stats</h2>
      <dl className="stats">
        <div><dt>Total Streams</dt><dd>{stats?.streams.toLocaleString("en-US") ?? "–"}</dd></div>
        <div><dt>Total Viewers</dt><dd>{stats?.viewers.toLocaleString("en-US") ?? "–"}</dd></div>
        <div><dt>Most Played</dt><dd>{stats?.most_played ?? "–"}</dd></div>
      </dl>

      {dialog === "live" && box && prefs && <GoLiveModal id={box.id} name={box.name || box.id} game={playing} visibility={prefs.visibility} onClose={() => { setDialog(""); reload(); }} />}
      {dialog === "schedule" && prefs && <ScheduleModal game={playing} visibility={prefs.visibility} onClose={() => setDialog("")} onDone={loadPlans} />}
    </div>
  );
}
