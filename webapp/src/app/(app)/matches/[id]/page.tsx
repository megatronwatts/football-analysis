"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Totals } from "@/components/Totals";
import { api } from "@/lib/api";
import { eventLabel, shown, teamName, when } from "@/lib/format";
import type { MatchDetail } from "@/lib/types";

export default function Result() {
  const { id } = useParams<{ id: string }>();
  const [match, setMatch] = useState<MatchDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<MatchDetail>(`/api/matches/${encodeURIComponent(id)}`)
      .then(setMatch)
      .catch((err: Error) => setError(err.message === "not found" ? "That match is not on your account." : err.message));
  }, [id]);

  if (error) return <div className="stack"><p className="error" role="alert">{error}</p><Link className="btn" href="/games">Back to games</Link></div>;
  if (!match) return <div className="spinner" aria-label="Loading" />;

  const goals = (match.events ?? []).filter((e) => e.event === "goal");

  return (
    <div className="stack narrow">
      <Link className="link" href="/games">← Games</Link>
      <h1>Full time</h1>
      <p className="muted">{when(match.created)}</p>
      <section className="card">
        <div className="scoreboard">
          <span className="side home-side" title={match.home_team?.name ?? undefined}>{match.home_team?.code ?? "Home"}</span>
          <b>{match.score?.[0] ?? "–"}</b>
          <span className="clock"><i>—</i></span>
          <b>{match.score?.[1] ?? "–"}</b>
          <span className="side away-side" title={match.away_team?.name ?? undefined}>{match.away_team?.code ?? "Away"}</span>
        </div>
        <p className="muted center">
          {goals.length ? goals.map((g) => `${g.minute || "?"} ${teamName(g.team)}`).join(" · ") : "No goals recorded"}
        </p>
      </section>
      <section className="card"><h2>Match totals</h2><Totals totals={match.stats} /></section>
      {shown(match.events).length > 0 && (
        <section className="card">
          <h2>Events</h2>
          <ul className="feed">
            {shown(match.events).map((e, i) => <li key={i}><span>{e.minute || e.timestamp || ""}</span>{eventLabel(e)}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
