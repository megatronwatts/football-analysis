"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { money } from "@/lib/money";
import type { Bet } from "@/lib/types";
import { Modal } from "./Modal";

export function BetModal({ id, onClose }: { id: string; onClose: () => void }) {
  const [bet, setBet] = useState<Bet | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Bet>(`/api/bets/${id}`).then(setBet).catch((e) => setError((e as Error).message));
  }, [id]);
  return (
    <Modal title="Bet Details" onClose={onClose}>
      {error && <p className="error" role="alert">{error}</p>}
      {!bet && !error && <div className="spinner" aria-label="Loading" />}
      {bet && <BetBody bet={bet} onClose={onClose} />}
    </Modal>
  );
}

export function BetBody({ bet, onClose }: { bet: Bet; onClose: () => void }) {
  const open = bet.status === "open";
  const hero = open ? { icon: "🔴", head: "Live · in play" } : bet.status === "won" ? { icon: "🏆", head: "WON!" }
    : bet.status === "lost" ? { icon: "💸", head: "LOST" } : { icon: "↩", head: "REFUNDED" };
  const score = open ? bet.live?.score.join(" — ") : bet.final_score?.replace("-", " — ");
  return (
    <>
      <div className={`bet-hero ${open ? "live" : bet.status}`}>
        <span className="hero-icon" aria-hidden="true">{hero.icon}</span>
        <small>{hero.head}</small>
        <b>{bet.market_title}</b>
        <span>{bet.pick_label} at {bet.odds.toFixed(2)}</span>
      </div>
      <div className="bet-score">
        <span>Home</span>
        <b>{score ?? "–"}</b>
        <span>Away</span>
      </div>
      <p className="muted center small-text">{bet.stream}{bet.streamer ? ` · @${bet.streamer}` : ""} · {bet.game}</p>
      <dl className="facts">
        <div><dt>Stake</dt><dd>{money(bet.stake, bet.currency)}</dd></div>
        <div><dt>{open ? "Potential return" : "Return"}</dt><dd>{money(open ? bet.potential : bet.payout, bet.currency)}</dd></div>
        <div><dt>Placed</dt><dd>{dayTime(bet.placed_at)}</dd></div>
      </dl>
      <h3>Timeline</h3>
      <ol className="timeline">
        {(bet.timeline ?? []).map((s, i) => (
          <li key={i} className={s.tone}>
            <b>{s.label}</b>
            <small>{[s.at ? dayTime(s.at) : "", s.note].filter(Boolean).join(" · ")}</small>
          </li>
        ))}
      </ol>
      <div className="row">
        <Link className="btn block" href="/games" onClick={onClose}>Browse Other Games</Link>
        <Link className="btn primary block" href={`/games/${encodeURIComponent(bet.device_id)}`} onClick={onClose}>
          {open ? "Watch Live Game" : "Bet Again"}
        </Link>
      </div>
    </>
  );
}

