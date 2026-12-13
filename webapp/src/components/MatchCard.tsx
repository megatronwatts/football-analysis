import Link from "next/link";
import { when } from "@/lib/format";
import type { Match } from "@/lib/useBoxes";

export function MatchCard({ match }: { match: Match }) {
  const [home, away] = match.score ? match.score.split("-") : ["–", "–"];
  return (
    <article className="card game-card">
      <div className="thumb ended"><span className="tag">ENDED</span></div>
      <h3>{match.device.name || match.device.id}</h3>
      <div className="scoreline">
        <span>Home</span>
        <b>{home}</b><i>—</i><b>{away}</b>
        <span>Away</span>
      </div>
      <p className="muted center">{when(match.created)}</p>
      <Link className="btn block" href={`/matches/${match.id}`}>View results</Link>
    </article>
  );
}
