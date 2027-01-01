"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { BetBody } from "@/components/BetModal";
import { Modal } from "@/components/Modal";
import { api } from "@/lib/api";
import { ago, dayTime, groupByDay } from "@/lib/format";
import { money, moneySigned, useMoney } from "@/lib/money";
import type { Bet, GameDetail, Note, NoteCategory, Notes } from "@/lib/types";

type Tab = "all" | NoteCategory;
const TABS: [Tab, string][] = [["all", "All"], ["bets", "Bets"], ["games", "Games"], ["wallet", "Wallet"]];
const ICON: Record<string, string> = { bet_won: "🏆", bet_lost: "💸", bet_void: "↩", game_live: "📡", rank_up: "🏅", wallet: "👛", reminder: "⏰" };
const ACTION: Record<string, string> = { bet_won: "View Bet", bet_lost: "View Bet", bet_void: "View Bet", game_live: "Join Now", rank_up: "View Rank", wallet: "Open Wallet", reminder: "Watch Game" };

function Detail({ note, onClose }: { note: Note; onClose: () => void }) {
  const { cur } = useMoney();
  const isGame = note.kind === "game_live" || note.kind === "reminder";
  const [bet, setBet] = useState<Bet | null>(null);
  const [game, setGame] = useState<GameDetail | null>(null);
  const [error, setError] = useState("");
  const isBet = note.kind.startsWith("bet_");
  useEffect(() => {
    if (isBet && note.ref) api<Bet>(`/api/bets/${note.ref}`).then(setBet).catch((e) => setError((e as Error).message));
    if (isGame && note.ref) api<GameDetail>(`/api/games/${encodeURIComponent(note.ref)}?currency=${cur}`).then(setGame).catch((e) => setError((e as Error).message));
  }, [note, isBet, isGame, cur]);

  const [from, to] = (note.ref ?? "").split(">");
  return (
    <Modal title="Notifications Details" onClose={onClose}>
      {error && <p className="error" role="alert">{error}</p>}
      {isBet && !bet && !error && <div className="spinner" aria-label="Loading" />}
      {isBet && bet && <BetBody bet={bet} onClose={onClose} />}

      {isGame && (
        <>
          <div className="bet-hero live"><span className="hero-icon" aria-hidden="true">{ICON[note.kind]}</span><b>{note.title}</b><span>{note.body}</span></div>
          {game && (
            <>
              <div className="bet-score"><span>Home</span><b>{game.score[0]} — {game.score[1]}</b><span>Away</span></div>
              <dl className="facts">
                <div><dt>Total wagered</dt><dd>{money(game.wagered, cur)}</dd></div>
                <div><dt>Bets placed</dt><dd>{game.bets}</dd></div>
                <div><dt>Bettors</dt><dd>{game.bettors}</dd></div>
              </dl>
              {!game.live && <p className="muted center">{note.kind === "reminder" && Date.now() / 1000 - note.created < 3600 ? "The stream has not started yet." : "This game has ended."}</p>}
            </>
          )}
          <div className="row">
            <button className="btn block" onClick={onClose}>Done</button>
            {game?.live && <Link className="btn primary block" href={`/games/${encodeURIComponent(game.device_id)}`} onClick={onClose}>Watch Live Game</Link>}
          </div>
        </>
      )}

      {note.kind === "rank_up" && (
        <>
          <div className="bet-hero"><span className="hero-icon" aria-hidden="true">🏅</span><small>Leaderboard · Moved up</small><b>{note.title}</b></div>
          <dl className="facts">
            <div><dt>Previous rank</dt><dd>{from && from !== "new" ? from : "Unranked"}</dd></div>
            <div><dt>New rank</dt><dd>{to}</dd></div>
            <div><dt>Time</dt><dd>{dayTime(note.created)}</dd></div>
          </dl>
          <div className="row">
            <button className="btn block" onClick={onClose}>Done</button>
            <Link className="btn primary block" href="/leaderboard" onClick={onClose}>View Leaderboard</Link>
          </div>
        </>
      )}

      {note.kind === "wallet" && (
        <>
          <div className="bet-hero won"><span className="hero-icon" aria-hidden="true">👛</span><b>{note.title}</b><span>{note.body}</span></div>
          <div className="row">
            <button className="btn block" onClick={onClose}>Done</button>
            <Link className="btn primary block" href="/wallet" onClick={onClose}>Open Wallet</Link>
          </div>
        </>
      )}
    </Modal>
  );
}

export default function Notifications() {
  const [tab, setTab] = useState<Tab>("all");
  const [data, setData] = useState<Notes | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<Note | null>(null);

  const load = useCallback(() => {
    api<Notes>(`/api/notifications?category=${tab}`).then((d) => { setData(d); setError(""); }).catch((e) => setError((e as Error).message));
  }, [tab]);
  useEffect(() => { load(); const t = setInterval(load, 20_000); return () => clearInterval(t); }, [load]);

  const tell = () => window.dispatchEvent(new Event("fb:notes"));
  const readAll = async () => { await api("/api/notifications/read", { method: "POST", body: {} }); load(); tell(); };
  const show = (n: Note) => {
    setOpen(n);
    if (!n.is_read) api("/api/notifications/read", { method: "POST", body: { id: n.id } }).then(() => { load(); tell(); }).catch(() => {});
  };

  return (
    <div className="stack">
      <div className="row between wrap">
        <div className="row">
          <h1>Notifications</h1>
          <button className="btn small" onClick={readAll} disabled={!data || data.unread.all === 0}>Mark All as Read</button>
        </div>
        <div className="chips" role="group" aria-label="Show">
          {TABS.map(([k, label]) => (
            <button key={k} className={`chip ${tab === k ? "on" : ""}`} aria-pressed={tab === k} onClick={() => setTab(k)}>
              {label}{k !== "all" && data && data.unread[k] > 0 && <b className="dot-badge inline">{data.unread[k]}</b>}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <div className="spinner" aria-label="Loading" />}
      {data && data.items.length === 0 && (
        <section className="card center empty">
          <div className="empty-icon" aria-hidden="true">🔕</div>
          <h2>No Notifications Yet</h2>
          <p className="muted">When you place bets, move up the leaderboard or a streamer you follow goes live, it shows up here.</p>
          <Link className="btn primary" href="/games">Browse Live Games</Link>
        </section>
      )}
      {data && groupByDay(data.items, (n) => n.created).map(([day, items]) => (
        <section key={day} className="stack">
          <h2 className="day-heading"><span>{day}</span></h2>
          {items.map((n) => (
            <button key={n.id} type="button" className={`card note ${n.is_read ? "" : "unread"}`} onClick={() => show(n)}>
              <span className="note-icon" aria-hidden="true">{ICON[n.kind] ?? "🔔"}{!n.is_read && <i />}</span>
              <span className="note-text">
                <b>{n.title}</b>
                <small>{n.body}</small>
                <small className="muted">{ago(n.created)}</small>
              </span>
              <span className="note-side">
                {n.amount !== null && <b className={n.amount > 0 ? "won-text" : "lost-text"}>{moneySigned(n.amount)}</b>}
                <span className="link">{ACTION[n.kind] ?? "View"}</span>
              </span>
            </button>
          ))}
        </section>
      ))}
      {open && <Detail note={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
