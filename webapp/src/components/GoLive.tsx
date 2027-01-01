"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { LiveState, Session, Visibility } from "@/lib/types";
import { BOX } from "./Logo";
import { Modal } from "./Modal";

type Phase = "connecting" | "starting" | "picture" | "data" | "done";

const STEPS: { phase: Phase; label: string }[] = [
  { phase: "connecting", label: `Checking your ${BOX} is online` },
  { phase: "starting", label: "Starting the analysis server (1–3 min)" },
  { phase: "picture", label: "Waiting for the game picture" },
  { phase: "data", label: "Setting up live data" },
];
const ORDER: Phase[] = ["connecting", "starting", "picture", "data", "done"];

/**
 * Go Live: confirm, then ask the API to start this account's analysis server and follow it through the
 * stages the designs show. The box starts sending as soon as the server is up; then the live view opens.
 */
export function GoLiveModal({ id, name, game, visibility, onClose }: { id: string; name: string; game: string; visibility: Visibility; onClose: () => void }) {
  const router = useRouter();
  const [started, setStarted] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [phase, setPhase] = useState<Phase>("connecting");
  const [error, setError] = useState("");
  const [fatal, setFatal] = useState(false);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!started) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    setPhase("connecting"); setError(""); setFatal(false); setSeconds(0);
    const clock = setInterval(() => setSeconds((s) => s + 1), 1000);

    const tick = async () => {
      let next: Phase = "connecting";
      try {
        const s = await api<Session>(`/api/devices/${encodeURIComponent(id)}/session`);
        if (s.status === "ready") {
          next = "picture";
          const r = await fetch(s.state_url!).catch(() => null);
          const live = r?.ok ? ((await r.json()) as LiveState) : null;
          if (live?.stream_live) next = live.analysis_active || live.phase ? "done" : "data";
        } else if (s.online || s.status === "starting") {
          next = "starting";
        }
        if (stopped) return;
        setError("");
      } catch (err) {
        if (stopped) return;
        setError((err as Error).message);
      }
      if (stopped) return;
      setPhase((old) => (ORDER.indexOf(next) >= ORDER.indexOf(old) ? next : old));
      if (next === "done") return router.push(`/live/${encodeURIComponent(id)}`);
      timer = setTimeout(tick, 3000);
    };

    // Starting the server is the API's job; this call is what makes Go Live start a pod.
    api(`/api/devices/${encodeURIComponent(id)}/golive`, { method: "POST", body: { game, visibility } })
      .then(() => { if (!stopped) tick(); })
      .catch((err: Error) => { if (!stopped) { setError(err.message); setFatal(true); } });
    return () => { stopped = true; clearTimeout(timer); clearInterval(clock); };
  }, [started, attempt, id, game, visibility, router]);

  if (!started) {
    return (
      <Modal title="Go Live?" onClose={onClose}>
        <div className="center"><h3>Go Live Now</h3>
          <p className="muted">Bettors will be able to watch and place bets as soon as you go live. Switch your console on and make sure the {BOX} is plugged into it.</p></div>
        <dl className="facts boxed">
          <div><dt>Game</dt><dd>{game}</dd></div>
          <div><dt>Visibility</dt><dd>{visibility === "public" ? "Public" : "Only those invited"}</dd></div>
          <div><dt>{BOX}</dt><dd>{name}</dd></div>
        </dl>
        <button className="btn primary block" onClick={() => setStarted(true)}>Start Streaming</button>
      </Modal>
    );
  }

  const at = ORDER.indexOf(phase);
  return (
    <Modal title="Starting Stream" onClose={onClose}>
      {!fatal && <div className="spinner big" aria-hidden="true" />}
      <ol className="progress" role="status">
        {STEPS.map((s, i) => (
          <li key={s.phase} className={i < at ? "done" : i === at ? "now" : ""}>
            <span aria-hidden="true">{i < at ? "✓" : i === at ? "…" : ""}</span>{s.label}
          </li>
        ))}
      </ol>
      {error && <p className="error" role="alert">{error}</p>}
      {fatal && <button className="btn primary block" onClick={() => setAttempt((n) => n + 1)}>Try again</button>}
      {!fatal && seconds > 90 && phase === "connecting" && (
        <p className="muted">
          Your {BOX} has not reported in. Check it has power and Wi-Fi. This window can stay open.
        </p>
      )}
      {!fatal && seconds > 60 && phase === "picture" && (
        <p className="muted">The server is ready but the {BOX} is not sending a picture. Is the console on?</p>
      )}
      <button className="btn block" onClick={onClose}>Cancel</button>
    </Modal>
  );
}
