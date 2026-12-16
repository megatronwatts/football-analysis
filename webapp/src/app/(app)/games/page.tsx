"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BOX } from "@/components/Logo";
import { MatchCard } from "@/components/MatchCard";
import { api } from "@/lib/api";
import { useBoxes } from "@/lib/useBoxes";
import type { GameCard } from "@/lib/types";

function LiveCard({ game }: { game: GameCard }) {
  return (
    <article className="card game-card">
      <div className="thumb"><span className="tag live">LIVE</span></div>
      <h3>@{game.streamer} · {game.game}</h3>
      <p className="muted small-text">{game.name}</p>
      <div className="scoreline">
        <span>Home</span>
        <b>{game.score[0]}</b><i>—</i><b>{game.score[1]}</b>
        <span>Away</span>
      </div>
      <p className="muted center">{game.minute || " "}</p>
      <p className="muted center small-text">{game.bettors} bettor{game.bettors === 1 ? "" : "s"} · 🪙 {game.wagered.toLocaleString("en-US")} wagered</p>
      <Link className="btn primary block" href={`/games/${encodeURIComponent(game.device_id)}`}>
        {game.betting_open ? "Watch & bet" : "Watch"}
      </Link>
    </article>
  );
}

type Filter = "all" | "live" | "ended";
const FILTERS: [Filter, string][] = [["all", "All"], ["live", "Live now"], ["ended", "Ended"]];

export default function Games() {
  const { boxes, matches, error, reload } = useBoxes();
  const [games, setGames] = useState<GameCard[] | null>(null);
  const [gamesError, setGamesError] = useState("");
  const [query, setQuery] = useState("");

  // Everybody's live games (not only the ones on this account's boxes); refreshed while the page is open.
  useEffect(() => {
    let stop = false;
    const load = () => api<{ games: GameCard[] }>("/api/games").then((d) => { if (!stop) { setGames(d.games); setGamesError(""); } })
      .catch((e) => { if (!stop) setGamesError((e as Error).message); });
    load();
    const t = setInterval(load, 10_000);
    return () => { stop = true; clearInterval(t); };
  }, []);
  const [filter, setFilter] = useState<Filter>("all");

  const q = query.trim().toLowerCase();
  const hit = (name: string, id: string) => !q || `${name} ${id}`.toLowerCase().includes(q);
  const live = games?.filter((g) => hit(`${g.name} ${g.streamer} ${g.game}`, g.device_id)) ?? [];
  const starting = boxes?.filter((b) => b.status === "starting" && hit(b.name, b.id)) ?? [];
  const ended = matches?.filter((m) => hit(m.device.name, m.device.id)) ?? null;
  const showLive = filter !== "ended";
  const showEnded = filter !== "live";

  return (
    <div className="stack">
      <h1>Games</h1>
      <div className="row wrap">
        <label className="sr-only" htmlFor="game-search">Search games</label>
        <input id="game-search" type="search" className="search" placeholder="Search by streamer, game or box name"
          value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="chips" role="group" aria-label="Show">
          {FILTERS.map(([key, label]) => (
            <button key={key} className={`chip ${filter === key ? "on" : ""}`} aria-pressed={filter === key}
              onClick={() => setFilter(key)}>{label}</button>
          ))}
        </div>
      </div>
      {(error || gamesError) && <p className="error" role="alert">{error || gamesError} <button className="link" onClick={reload}>Retry</button></p>}

      {showLive && (
        <>
          <h2>Live now <span className="count">{live.length}</span></h2>
          {games === null ? (gamesError ? null : <div className="spinner" aria-label="Loading" />) : live.length ? (
            <div className="grid">{live.map((g) => <LiveCard key={g.device_id} game={g} />)}</div>
          ) : (
            <p className="muted">{q ? "No live game matches your search." : `No game is live right now. A game appears here while a streamer's ${BOX} is streaming.`}</p>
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
