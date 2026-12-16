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

type Filter = "all" | "live" | "ended";
const FILTERS: [Filter, string][] = [["all", "All"], ["live", "Live now"], ["ended", "Ended"]];

export default function Games() {
  const { boxes, matches, error, reload } = useBoxes();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const q = query.trim().toLowerCase();
  const hit = (name: string, id: string) => !q || `${name} ${id}`.toLowerCase().includes(q);
  const live = boxes?.filter((b) => b.status === "ready" && hit(b.name, b.id)) ?? [];
  const starting = boxes?.filter((b) => b.status === "starting" && hit(b.name, b.id)) ?? [];
  const ended = matches?.filter((m) => hit(m.device.name, m.device.id)) ?? null;
  const showLive = filter !== "ended";
  const showEnded = filter !== "live";

  return (
    <div className="stack">
      <h1>Games</h1>
      <div className="row wrap">
        <label className="sr-only" htmlFor="game-search">Search games</label>
        <input id="game-search" type="search" className="search" placeholder="Search by box name"
          value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="chips" role="group" aria-label="Show">
          {FILTERS.map(([key, label]) => (
            <button key={key} className={`chip ${filter === key ? "on" : ""}`} aria-pressed={filter === key}
              onClick={() => setFilter(key)}>{label}</button>
          ))}
        </div>
      </div>
      {error && <p className="error" role="alert">{error} <button className="link" onClick={reload}>Retry</button></p>}

      {showLive && (
        <>
          <h2>Live now <span className="count">{live.length}</span></h2>
          {live.length ? (
            <div className="grid">{live.map((b) => <LiveCard key={b.id} box={b} />)}</div>
          ) : (
            <p className="muted">{q ? "No live game matches your search." : `No match is live. A game appears here while your ${BOX} is streaming.`}</p>
          )}
        </>
      )}

      {showLive && starting.length > 0 && (
        <>
          <h2>Starting up <span className="count">{starting.length}</span></h2>
          <div className="grid">
            {starting.map((b) => (
              <article className="card game-card" key={b.id}>
                <div className="thumb starting"><span className="tag">STARTING</span></div>
                <h3>{b.name || b.id}</h3>
                <p className="muted">The analysis server is starting. This takes one to three minutes.</p>
                <Link className="btn block" href={`/live/${encodeURIComponent(b.id)}`}>Open</Link>
              </article>
            ))}
          </div>
        </>
      )}

      {showEnded && (
        <>
          <h2>Recently ended {ended && <span className="count">{ended.length}</span>}</h2>
          {ended === null ? (error ? null : <div className="spinner" aria-label="Loading" />)
            : ended.length === 0 ? <p className="muted">{q ? "No finished match fits your search." : "No finished matches saved yet."}</p>
              : <div className="grid">{ended.map((m) => <MatchCard key={m.id} match={m} />)}</div>}
        </>
      )}
    </div>
  );
}
