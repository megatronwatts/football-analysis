"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { LiveState, Session } from "@/lib/types";
import { BOX } from "./Logo";
import { Modal } from "./Modal";

type Phase = "connecting" | "starting" | "picture" | "data" | "done";

const STEPS: { phase: Phase; label: string }[] = [
  { phase: "connecting", label: `Reaching your ${BOX}` },
  { phase: "starting", label: "Starting the analysis server (1–3 min)" },
  { phase: "picture", label: "Waiting for the game picture" },
  { phase: "data", label: "Setting up live data" },
];
const ORDER: Phase[] = ["connecting", "starting", "picture", "data", "done"];

/**
 * Go Live: confirm, then follow the box through the same stages the designs show.
 * The box itself asks for the analysis server once it sees a picture; this screen only watches
 * that happen, then opens the live view.
 */
export function GoLiveModal({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const router = useRouter();
  const [started, setStarted] = useState(false);
  const [phase, setPhase] = useState<Phase>("connecting");
  const [error, setError] = useState("");
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!started) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    setPhase("connecting"); setError(""); setSeconds(0);
    const clock = setInterval(() => setSeconds((s) => s + 1), 1000);

    const tick = async () => {
      let next: Phase = "connecting";
      try {
        const s = await api<Session>(`/api/devices/${encodeURIComponent(id)}/session`);
        if (s.status === "starting") next = "starting";
        else if (s.status === "ready") {
          next = "picture";
          const r = await fetch(s.state_url!).catch(() => null);
          const live = r?.ok ? ((await r.json()) as LiveState) : null;
          if (live?.stream_live) next = live.analysis_active || live.phase ? "done" : "data";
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
    tick();
    return () => { stopped = true; clearTimeout(timer); clearInterval(clock); };
  }, [started, id, router]);

  if (!started) {
    return (
      <Modal title="Go live?" onClose={onClose}>
        <p className="muted">
          Switch your console on and make sure the {BOX} is plugged into it. The match shows here as soon
          as the box sees a picture.
        </p>
        <dl className="facts">
          <div><dt>{BOX}</dt><dd>{name}</dd></div>
        </dl>
        <button className="btn primary block" onClick={() => setStarted(true)}>Start streaming</button>
        <button className="btn block" onClick={onClose}>Cancel</button>
      </Modal>
    );
  }

  const at = ORDER.indexOf(phase);
  return (
    <Modal title="Starting stream" onClose={onClose}>
      <ol className="progress" role="status">
        {STEPS.map((s, i) => (
          <li key={s.phase} className={i < at ? "done" : i === at ? "now" : ""}>
            <span aria-hidden="true">{i < at ? "✓" : i === at ? "…" : ""}</span>{s.label}
          </li>
        ))}
      </ol>
      {error && <p className="error" role="alert">{error}</p>}
      {seconds > 120 && phase === "connecting" && (
        <p className="muted">
          Still nothing from the {BOX}. Check it has power and Wi-Fi, and that the console is on. You can leave
          this open or close it; the box connects by itself.
        </p>
      )}
      <button className="btn block" onClick={onClose}>Cancel</button>
    </Modal>
  );
}
