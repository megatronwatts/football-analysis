"use client";

import { useState } from "react";
import { Modal } from "./Modal";
import { coins } from "@/lib/format";
import type { BetStatus } from "@/lib/types";

export const Coins = ({ n, sign }: { n: number; sign?: boolean }) => (
  <span className="coins">🪙 {sign && n > 0 ? "+" : ""}{coins(n)}</span>
);

export function Avatar({ name, size = 36, ring }: { name: string; size?: number; ring?: string }) {
  return (
    <span className="avatar" aria-hidden="true"
      style={{ width: size, height: size, fontSize: size * 0.42, ...(ring ? { boxShadow: `0 0 0 3px ${ring}` } : {}) }}>
      {name.replace(/^@/, "").slice(0, 1).toUpperCase() || "?"}
    </span>
  );
}

const STATUS: Record<BetStatus | "live", [string, string]> = {
  open: ["LIVE", "live"], live: ["LIVE", "live"], won: ["WON", "won"], lost: ["LOST", "lost"], void: ["REFUNDED", "void"],
};
export function StatusTag({ status }: { status: BetStatus }) {
  const [text, cls] = STATUS[status];
  return <span className={`status-tag ${cls}`}>{cls === "live" && <i aria-hidden="true" />}{text}</span>;
}

/** The From / To pop-up from the designs (leaderboard and My Bets). Dates are yyyy-mm-dd, empty = no limit. */
export function DateRangeModal({ from, to, action, onClose, onSet }: {
  from: string; to: string; action: string; onClose: () => void; onSet: (from: string, to: string) => void;
}) {
  const [a, setA] = useState(from);
  const [b, setB] = useState(to);
  const bad = !!a && !!b && a > b;
  return (
    <Modal title="Choose dates" onClose={onClose}>
      <label htmlFor="from-date">From</label>
      <input id="from-date" type="date" value={a} max={b || undefined} onChange={(e) => setA(e.target.value)} />
      <label htmlFor="to-date">To</label>
      <input id="to-date" type="date" value={b} min={a || undefined} onChange={(e) => setB(e.target.value)} />
      {bad && <p className="error" role="alert">The start date is after the end date.</p>}
      <div className="row">
        <button className="btn block" onClick={() => onSet("", "")}>Clear</button>
        <button className="btn primary block" disabled={bad} onClick={() => onSet(a, b)}>{action}</button>
      </div>
    </Modal>
  );
}
