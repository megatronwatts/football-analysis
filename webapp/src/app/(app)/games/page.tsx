"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Avatar } from "@/components/bits";
import { Icon } from "@/components/Icon";
import { BOX } from "@/components/Logo";
import { MatchCard } from "@/components/MatchCard";
import { Modal } from "@/components/Modal";
import { api } from "@/lib/api";
import { planned } from "@/lib/format";
import { moneyShort, useMoney } from "@/lib/money";
import { useBoxes } from "@/lib/useBoxes";
import { usePrefs } from "@/lib/usePrefs";
import { GAME_NAMES, type GameCard, type Schedule } from "@/lib/types";

const count = (n: number) => n.toLocaleString("en-US");

function LiveCard({ game, cur, top, wide }: { game: GameCard; cur: string; top: string; wide?: boolean }) {
  return (
    <article className={`card game-card ${wide ? "wide" : ""}`}>
      <div className="thumb"><span className="tag live">LIVE{game.viewers ? ` ${count(game.viewers)}` : ""}</span>{top && <span className="tag hot">{top}</span>}</div>
      <div className="game-info">
        <h3>{game.game} — {game.home || "Home"} vs {game.away || "Away"}{game.invite_only && <span className="pill small">Invited only</span>}</h3>
        <div className="duel">
          <span><Avatar name={game.streamer} user={game.streamer} size={32} /><small>@{game.streamer}</small></span>
          <b>{game.score[0]}</b><i>—<small>{game.minute ?? ""}</small></i><b>{game.score[1]}</b>
          <span><Avatar name={game.away || "Away"} size={32} /><small>{game.away || "Away"}</small></span>
        </div>
        <dl className="mini-stats"><div><dd>{moneyShort(game.wagered, cur)}</dd><dt>Wagered</dt></div><div><dd>{count(game.bets)}</dd><dt>Bets</dt></div><div><dd>{count(game.bettors)}</dd><dt>Bettors</dt></div></dl>
        <Link className="btn primary block" href={`/games/${encodeURIComponent(game.device_id)}`}>{game.betting_open ? "Join This Game" : "Watch This Game"}</Link>
      </div>
    </article>
  );
}

function SoonCard({ s, onChange }: { s: Schedule; onChange: (s: Schedule) => void }) {
  const [busy, setBusy] = useState(false);
  const flip = async () => {
    setBusy(true);
    try { onChange(await api<Schedule>(`/api/schedules/${s.id}/reminder`, { method: s.reminded ? "DELETE" : "POST" })); } catch { /* stays as it was */ }
    setBusy(false);
  };
  return (
    <article className="card game-card">
      <div className="thumb starting"><span className="tag soon">STARTING SOON</span></div>
      <h3>{s.game}</h3>
      <div className="row"><Avatar name={s.streamer} user={s.streamer} size={32} /><span>@{s.streamer}</span></div>
      <dl className="mini-stats two"><div><dd>{count(s.interested)}</dd><dt>Interested</dt></div><div><dd>{planned(s.starts_at)}</dd><dt>Starts</dt></div></dl>
      {s.own ? <Link className="btn block" href="/dashboard">Your stream</Link>
        : <button className={`btn block ${s.reminded ? "" : "gold"}`} disabled={busy} aria-pressed={s.reminded} onClick={flip}>{s.reminded ? "Reminder Set" : "Remind Me"}</button>}
    </article>
  );
}

type Show = "all" | "live" | "soon" | "ended";
type Sort = "" | "trending" | "bettors" | "ending" | "wagered";
const SHOW: [Show, string][] = [["all", "All"], ["live", "Live Now"], ["soon", "Starting Soon"], ["ended", "Recently Ended"]];
const SORTS: [Sort, string][] = [["trending", "Trending"], ["bettors", "Most bettors"], ["ending", "Ending soon"], ["wagered", "Most wagered"]];
const minute = (g: GameCard) => parseInt(g.minute ?? "", 10) || 0;
const SORT: Record<Exclude<Sort, "">, (g: GameCard) => number> = {
  trending: (g) => (g.viewers ?? 0) * 3 + g.bets, bettors: (g) => g.bettors, ending: minute, wagered: (g) => g.wagered,
};

export default function Games() {
  const { matches, error } = useBoxes();
  const { cur } = useMoney();
  const { prefs } = usePrefs();
  const [games, setGames] = useState<GameCard[] | null>(null);
  const [soon, setSoon] = useState<Schedule[]>([]);
  const [problem, setProblem] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [show, setShow] = useState<Show>("all");
  const [sort, setSort] = useState<Sort>("");
  const [draft, setDraft] = useState<Sort | null>(null);
  const [toast, setToast] = useState("");

  // Everybody's live games and planned streams, refreshed while the page is open.
  const load = useCallback(() => {
    api<{ games: GameCard[] }>(`/api/games?currency=${cur}`).then((d) => { setGames(d.games); setProblem(""); }).catch((e) => setProblem((e as Error).message));
    api<{ items: Schedule[] }>("/api/schedules").then((d) => setSoon(d.items)).catch(() => {});
  }, [cur]);
  useEffect(() => { load(); const t = setInterval(load, 10_000); return () => clearInterval(t); }, [load]);

  const q = query.trim().toLowerCase();
  const hit = (text: string, game: string) => (!q || text.toLowerCase().includes(q)) && (!kind || game === kind);
  const liked = (g: string) => (prefs?.watch.includes(g) ? 1 : 0);
  const live = (games ?? []).filter((g) => hit(`${g.name} ${g.streamer} ${g.game} ${g.home ?? ""} ${g.away ?? ""}`, g.game))
    .sort((a, b) => (sort ? SORT[sort](b) - SORT[sort](a) : liked(b.game) - liked(a.game) || SORT.trending(b) - SORT.trending(a)));
  const coming = soon.filter((s) => hit(`${s.streamer} ${s.game}`, s.game)).sort((a, b) => liked(b.game) - liked(a.game) || a.starts_at - b.starts_at);
  const ended = (kind && kind !== "Football" ? [] : matches ?? []).filter((m) => hit(`${m.device.name} ${m.device.id}`, kind));
  const top = (g: GameCard, key: "bettors" | "viewers") => live.length > 1 && (g[key] ?? 0) > 0 && (g[key] ?? 0) === Math.max(...live.map((x) => x[key] ?? 0));
  const changed = (s: Schedule) => {
    setSoon((l) => l.map((x) => (x.id === s.id ? s : x)));
    if (s.reminded) { setToast(`We will remind you when @${s.streamer} goes live`); setTimeout(() => setToast(""), 4000); }
  };
  const nothing = q || kind;

  return (
    <div className="stack">
      {toast && <div className="toast" role="status"><b>{toast}</b></div>}
      <h1 className="sr-only">Games</h1>
      <div className="row wrap">
        <label className="sr-only" htmlFor="game-search">Search games or streamers</label>
        <input id="game-search" type="search" className="search" placeholder="Search games or streamers" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className={`chip ${sort ? "on" : ""}`} onClick={() => setDraft(sort)}><Icon name="filter" size={16} /> Filter</button>
      </div>
      <div className="tags scroll" role="group" aria-label="Game">
        {["", ...GAME_NAMES].map((g) => <button key={g || "all"} type="button" className={`tag-btn ${kind === g ? "on" : ""}`} aria-pressed={kind === g} onClick={() => setKind(g)}>{g || "All"}</button>)}
      </div>
      <div className="tabs" role="group" aria-label="Show">
        {SHOW.map(([k, label]) => <button key={k} className={show === k ? "on" : ""} aria-pressed={show === k} onClick={() => setShow(k)}>{label}</button>)}
      </div>
      {(problem || error) && <p className="error" role="alert">{problem || error} <button className="link" onClick={load}>Retry</button></p>}

      {(show === "all" || show === "live") && (
        <>
          <h2>Live Now <span className="count">{live.length}</span></h2>
          {games === null ? (problem ? null : <div className="spinner" aria-label="Loading" />) : live.length ? (
            <div className="grid">{live.map((g, i) => <LiveCard key={g.device_id} game={g} cur={cur} wide={i === 0} top={top(g, "bettors") ? "MOST ACTIVE" : top(g, "viewers") ? "TRENDING" : ""} />)}</div>
          ) : <p className="muted">{nothing ? "No live game matches your search." : `No game is live right now. A game appears here while a streamer's ${BOX} is streaming.`}</p>}
        </>
      )}
      {(show === "all" || show === "soon") && (
        <>
          <h2>Starting Soon <span className="count">{coming.length}</span></h2>
          {coming.length ? <div className="grid">{coming.map((s) => <SoonCard key={s.id} s={s} onChange={changed} />)}</div>
            : <p className="muted">{nothing ? "No planned stream matches your search." : "No stream is planned yet. Check back later."}</p>}
        </>
      )}
      {(show === "all" || show === "ended") && (
        <>
          <h2>Recently Ended</h2>
          {matches === null ? (error ? null : <div className="spinner" aria-label="Loading" />) : ended.length
            ? <div className="grid">{ended.map((m) => <MatchCard key={m.id} match={m} />)}</div>
            : <p className="muted">{nothing ? "No finished match fits your search." : "Matches you streamed show here once they finish."}</p>}
        </>
      )}

      {draft !== null && (
        <Modal title="Filter" onClose={() => setDraft(null)}>
          <fieldset className="radios"><legend className="sr-only">Order live games by</legend>
            {SORTS.map(([k, label]) => <label key={k} className="check"><input type="radio" name="sort" checked={draft === k} onChange={() => setDraft(k)} /> {label}</label>)}
          </fieldset>
          <div className="row"><button className="btn block" onClick={() => { setSort(""); setDraft(null); }}>Delete All Filters</button>
            <button className="btn primary block" onClick={() => { setSort(draft); setDraft(null); }}>Apply Filters</button></div>
        </Modal>
      )}
    </div>
  );
}
