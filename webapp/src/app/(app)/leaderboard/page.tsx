"use client";

import { useEffect, useState } from "react";
import { Avatar, DateRangeModal } from "@/components/bits";
import { Modal } from "@/components/Modal";
import { api } from "@/lib/api";
import { endOfDay, startOfDay } from "@/lib/format";
import { money, moneyShort, useMoney } from "@/lib/money";
import { GAME_NAMES, type Bet, type Bettor, type Board, type BoardRow } from "@/lib/types";
import { BetCard } from "@/components/BetCard";

type Period = "all" | "today" | "week";
const PERIODS: [Period, string][] = [["all", "All Time"], ["today", "Today"], ["week", "This Week"]];

function TierPill({ tier }: { tier: BoardRow["tier"] }) {
  return <span className={`tier ${tier.toLowerCase()}`}><i aria-hidden="true">●</i> {tier}</span>;
}

function Podium({ top, cur }: { top: BoardRow[]; cur: string }) {
  if (top.length === 0) return null;
  const slots = [top[1], top[0], top[2]]; // 2nd, 1st, 3rd as on the designs
  return (
    <div className="podium" aria-label="Top three">
      {slots.map((r, i) => {
        const place = [2, 1, 3][i];
        return (
          <div key={place} className={`podium-slot p${place}`}>
            {r ? (
              <>
                {place === 1 && <span className="crown" aria-hidden="true">👑</span>}
                <Avatar name={r.username} user={r.username} size={place === 1 ? 64 : 56} />
                <b>@{r.username}</b>
                <small className="muted">{moneyShort(r.won, cur)} won</small>
              </>
            ) : <span className="podium-empty" />}
            <div className="podium-block"><span>{place}</span></div>
          </div>
        );
      })}
    </div>
  );
}

function BettorModal({ username, cur, onClose }: { username: string; cur: string; onClose: () => void }) {
  const [b, setB] = useState<Bettor | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Bettor>(`/api/leaderboard/users/${encodeURIComponent(username)}?currency=${cur}`).then(setB).catch((e) => setError((e as Error).message));
  }, [username, cur]);
  return (
    <Modal title="Bettor Details" onClose={onClose}>
      {error && <p className="error" role="alert">{error}</p>}
      {!b && !error && <div className="spinner" aria-label="Loading" />}
      {b && (
        <>
          <div className="bettor-hero">
            <Avatar name={b.username} user={b.username} size={72} />
            <h3>@{b.username} <span className={`tier ${b.tier.toLowerCase()}`}><i aria-hidden="true">●</i> {b.tier}</span></h3>
            {b.rank && <span className="rank-chip">🏆 #{b.rank} All time</span>}
            {b.bio && <p className="muted small-text">{b.bio}</p>}
          </div>
          <div className="stat-tiles">
            <div><b className="won-text">{moneyShort(b.total_won, cur)}</b><span>Total Won</span></div>
            <div><b>{b.win_rate}%</b><span>Win Rate</span></div>
            <div><b>{b.bets_placed}</b><span>Bets Placed</span></div>
            <div><b>{b.best_odds ? b.best_odds.toFixed(2) : "–"}</b><span>Best Odds Won</span></div>
            <div><b className="won-text">{moneyShort(b.biggest_win, cur)}</b><span>Biggest Win</span></div>
            <div><b>{b.week_rank ? `#${b.week_rank}` : "–"}</b><span>This Week Rank</span></div>
          </div>
          <h3>Recent Bets</h3>
          {b.recent.length === 0 ? <p className="muted">No settled bets yet.</p>
            : <ul className="plain">{b.recent.map((x: Bet) => <li key={x.id}><BetCard bet={x} compact /></li>)}</ul>}
        </>
      )}
    </Modal>
  );
}

export default function Leaderboard() {
  const { cur, naira } = useMoney();
  const [period, setPeriod] = useState<Period>("all");
  const [game, setGame] = useState("");
  const [range, setRange] = useState<{ from: string; to: string }>({ from: "", to: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Board | null>(null);
  const [error, setError] = useState("");
  const [dialog, setDialog] = useState<"" | "filter" | "dates">("");
  const [open, setOpen] = useState("");

  useEffect(() => {
    const q = new URLSearchParams({ period, page: String(page), currency: cur });
    if (game) q.set("game", game);
    if (period === "all" && range.from) q.set("since", String(startOfDay(range.from)));
    if (period === "all" && range.to) q.set("until", String(endOfDay(range.to)));
    let stop = false;
    api<Board>(`/api/leaderboard?${q}`).then((d) => { if (!stop) { setData(d); setError(""); } })
      .catch((e) => { if (!stop) setError((e as Error).message); });
    return () => { stop = true; };
  }, [period, game, range, page, cur]);

  const pick = (p: Period) => { setPeriod(p); setPage(1); if (p !== "all") setRange({ from: "", to: "" }); };
  const first = data ? (data.page - 1) * data.per_page : 0;

  return (
    <div className="stack">
      <div className="row between wrap">
        <h1>Leaderboard</h1>
        <div className="row wrap">
          <div className="chips" role="group" aria-label="Period">
            {PERIODS.map(([k, label]) => (
              <button key={k} className={`chip ${period === k ? "on" : ""}`} aria-pressed={period === k} onClick={() => pick(k)}>{label}</button>
            ))}
          </div>
          <button className="chip" onClick={() => setDialog("filter")}>Game: {game || "All"} ▾</button>
          <button className={`chip ${range.from || range.to ? "on" : ""}`} onClick={() => setDialog("dates")}
            disabled={period !== "all"} aria-label="Choose dates" title={period !== "all" ? "Dates apply to All Time" : "Choose dates"}>📅</button>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <div className="spinner" aria-label="Loading" />}

      {data && data.total === 0 && (
        <section className="card center">
          <h2>No one is ranked yet</h2>
          <p className="muted">The leaderboard fills as bets settle. Place a bet on a live game to be first on it.</p>
        </section>
      )}

      {data && data.total > 0 && (
        <>
          <Podium top={data.podium} cur={cur} />
          <div className="table-wrap">
            <table className="board">
              <thead>
                <tr><th scope="col">Position</th><th scope="col">Bettor</th><th scope="col">Wagered</th><th scope="col">Won</th>
                  <th scope="col">Tier</th><th scope="col">Win Rate</th></tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.rank} className={r.username === data.me_username ? "me" : ""}>
                    <td>{r.rank}</td>
                    <td><button className="link-row" onClick={() => setOpen(r.username)}><Avatar name={r.username} user={r.username} size={24} /> @{r.username}</button></td>
                    <td>{moneyShort(r.wagered, cur)}</td>
                    <td className="won-text">{moneyShort(r.won, cur)}</td>
                    <td><TierPill tier={r.tier} /></td>
                    <td>{r.win_rate}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="row between">
            <span className="muted small-text">Tier: Gold from {naira ? "₦" : ""}100,000 won, Silver from {naira ? "₦" : ""}20,000, otherwise Bronze</span>
            <div className="pager">
              <b>{first + 1}–{first + data.rows.length}</b> of {data.total}
              <button aria-label="Previous page" disabled={data.page <= 1} onClick={() => setPage(page - 1)}>‹</button>
              <button aria-label="Next page" disabled={first + data.rows.length >= data.total} onClick={() => setPage(page + 1)}>›</button>
            </div>
          </div>
        </>
      )}

      {data && (data.me ? (
        <div className="you-row" aria-label="Your position">
          <span>{data.me.rank}</span>
          <span className="row"><Avatar name={data.me.username} user={data.me.username} size={24} /> @{data.me.username} (You)</span>
          <span>{money(data.me.wagered, cur)}</span>
          <span className="won-text">{money(data.me.won, cur)}</span>
          <TierPill tier={data.me.tier} />
          <span>{data.me.win_rate}%</span>
        </div>
      ) : data.total > 0 && <p className="muted center">You are not ranked here yet. Bets count once they settle.</p>)}

      {dialog === "filter" && (
        <Modal title="Filter" onClose={() => setDialog("")}>
          <fieldset className="radios">
            <legend className="sr-only">Game</legend>
            {["", ...GAME_NAMES].map((g) => (
              <label key={g || "all"} className="check">
                <input type="radio" name="game" checked={game === g} onChange={() => setGame(g)} /> {g || "All Games"}
              </label>
            ))}
          </fieldset>
          <p className="muted small-text">Every game is analysed the same way; a bet is filed under the game its streamer plays.</p>
          <div className="row">
            <button className="btn block" onClick={() => { setGame(""); setPage(1); setDialog(""); }}>Delete All Filters</button>
            <button className="btn primary block" onClick={() => { setPage(1); setDialog(""); }}>Apply Filters</button>
          </div>
        </Modal>
      )}
      {dialog === "dates" && (
        <DateRangeModal from={range.from} to={range.to} action="Set Date" onClose={() => setDialog("")}
          onSet={(from, to) => { setRange({ from, to }); setPage(1); setDialog(""); }} />
      )}
      {open && <BettorModal username={open} cur={cur} onClose={() => setOpen("")} />}
    </div>
  );
}
