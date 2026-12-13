"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BOX } from "@/components/Logo";
import { MatchCard } from "@/components/MatchCard";
import { useBoxes, type Box } from "@/lib/useBoxes";
import type { LiveState } from "@/lib/types";

function LiveCard({ box }: { box: Box }) {
  const [state, setState] = useState<LiveState | null>(null);
  const url = box.session?.state_url;

  useEffect(() => {
    if (!url) return;
    fetch(url).then((r) => (r.ok ? r.json() : null)).then(setState).catch(() => {});
  }, [url]);

  return (
    <article className="card game-card">
      <div className="thumb"><span className="tag live">LIVE</span></div>
      <h3>{box.name || box.id}</h3>
      <div className="scoreline">
        <span>Home</span>
        <b>{state?.score?.[0] ?? "–"}</b><i>—</i><b>{state?.score?.[1] ?? "–"}</b>
        <span>Away</span>
      </div>
      <p className="muted center">{state?.minute || state?.clock || " "}</p>
      <Link className="btn primary block" href={`/live/${encodeURIComponent(box.id)}`}>Watch this game</Link>
    </article>
  );
}

export default function Games() {
  const { boxes, matches, error, reload } = useBoxes();
  const live = boxes?.filter((b) => b.status === "ready") ?? [];

  return (
    <div className="stack">
      <h1>Games</h1>
      {error && <p className="error" role="alert">{error} <button className="link" onClick={reload}>Retry</button></p>}

      <h2>Live now <span className="count">{live.length}</span></h2>
      {live.length ? (
        <div className="grid">{live.map((b) => <LiveCard key={b.id} box={b} />)}</div>
      ) : (
        <p className="muted">No match is live. A game appears here while your {BOX} is streaming.</p>
      )}

      <h2>Recently ended {matches && <span className="count">{matches.length}</span>}</h2>
      {matches === null ? (error ? null : <div className="spinner" aria-label="Loading" />)
        : matches.length === 0 ? <p className="muted">No finished matches saved yet.</p>
          : <div className="grid">{matches.map((m) => <MatchCard key={m.id} match={m} />)}</div>}
    </div>
  );
}
