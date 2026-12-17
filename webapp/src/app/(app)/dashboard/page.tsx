"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { GoLiveModal } from "@/components/GoLive";
import { BOX } from "@/components/Logo";
import { when } from "@/lib/format";
import { useBoxes } from "@/lib/useBoxes";

export default function Dashboard() {
  const router = useRouter();
  const { boxes, matches, error, reload } = useBoxes();
  const [chosen, setChosen] = useState("");
  const [going, setGoing] = useState(false);

  const connected = boxes?.some((b) => b.online);
  const box = boxes?.find((b) => b.id === chosen) ?? boxes?.find((b) => b.status === "ready") ?? boxes?.[0];
  const goals = matches?.reduce((n, m) => n + (m.score ? m.score.split("-").reduce((a, v) => a + Number(v), 0) : 0), 0);

  return (
    <div className="stack">
      <header>
        <div className="row wrap">
          <h1>Welcome back</h1>
          {boxes && boxes.length > 0 && (
            <span className={`pill ${connected ? "ok" : ""}`}>{BOX} {connected ? "connected" : "offline"}</span>
          )}
        </div>
        <p className="muted">Here is your streaming hub</p>
      </header>

      {error && <p className="error" role="alert">{error} <button className="link" onClick={reload}>Retry</button></p>}

      <section className="card">
        {boxes === null ? <div className="spinner" aria-label="Loading" /> : boxes.length === 0 ? (
          <>
            <h2>Set up your {BOX}</h2>
            <p className="muted">Claim your box with the codes on its label, then give it Wi-Fi.</p>
            <Link className="btn primary" href="/setup">Set up a {BOX}</Link>
          </>
        ) : (
          <>
            <h2>Ready to go live?</h2>
            <p className="muted">
              Switch your console on, then press Go live. Your analysis server starts and the match shows here.
            </p>
            <label className="sr-only" htmlFor="box">{BOX}</label>
            <select id="box" value={box?.id ?? ""} onChange={(e) => setChosen(e.target.value)}>
              {boxes.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name || b.id} · {b.status === "ready" ? "Live" : b.status === "starting" ? "Starting" : b.online ? "Online" : "Offline"}
                </option>
              ))}
            </select>
            <div className="row wrap">
              <button className="btn primary" disabled={!box} onClick={() => setGoing(true)}>Go live</button>
              <button className="btn" onClick={() => box && router.push(`/live/${encodeURIComponent(box.id)}`)}>
                Open live view
              </button>
            </div>
          </>
        )}
      </section>

      {going && box && <GoLiveModal id={box.id} name={box.name || box.id} onClose={() => setGoing(false)} />}

      <h2>Settings</h2>
      <Link className="card setting" href="/setup">
        <span className="round" aria-hidden="true">+</span>
        <span><b>Add a {BOX}</b><small>Claim a new box and connect it to Wi-Fi</small></span>
      </Link>
      <Link className="card setting" href="/devices">
        <span className="round" aria-hidden="true">▣</span>
        <span><b>Manage devices</b><small>Your boxes and their connections</small></span>
      </Link>

      <h2>Your streaming stats</h2>
      <dl className="stats">
        <div><dt>Matches</dt><dd>{matches?.length ?? "–"}</dd></div>
        <div><dt>Goals</dt><dd>{goals ?? "–"}</dd></div>
        <div><dt>Last played</dt><dd>{matches?.[0] ? when(matches[0].created) : "–"}</dd></div>
      </dl>
    </div>
  );
}
