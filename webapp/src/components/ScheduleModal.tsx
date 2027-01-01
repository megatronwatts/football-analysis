"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { planned } from "@/lib/format";
import { GAME_NAMES, type Schedule, type Visibility } from "@/lib/types";
import { WhoCanWatch } from "./Choice";
import { Seal } from "./Icon";
import { Modal } from "./Modal";

const ymd = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export function ScheduleModal({ game, visibility, onClose, onDone }: { game: string; visibility: Visibility; onClose: () => void; onDone: () => void }) {
  const [g, setG] = useState(game);
  const [date, setDate] = useState("");
  const [time, setTime] = useState("");
  const [who, setWho] = useState<Visibility>(visibility);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<Schedule | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const at = Math.floor(new Date(`${date}T${time}`).getTime() / 1000);
      setMade(await api<Schedule>("/api/schedules", { method: "POST", body: { game: g, starts_at: at, visibility: who } }));
      onDone();
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };

  if (made) return (
    <Modal title="Successful" onClose={onClose}>
      <div className="center"><Seal tone="ok" /><h3>Stream Scheduled</h3>
        <p className="muted">{made.game}, {planned(made.starts_at)}. {made.visibility === "public" ? "Bettors can now set a reminder for it." : "The people you invited can now set a reminder for it."}</p></div>
      <button className="btn primary block" onClick={onClose}>Done</button>
    </Modal>
  );
  return (
    <Modal title="Schedule a Stream" onClose={onClose}>
      <form onSubmit={save}>
        <label htmlFor="sc-game">Game</label>
        <select id="sc-game" value={g} onChange={(e) => setG(e.target.value)}>{GAME_NAMES.map((x) => <option key={x}>{x}</option>)}</select>
        <label htmlFor="sc-date">Date</label>
        <input id="sc-date" type="date" required min={ymd(new Date())} value={date} onChange={(e) => setDate(e.target.value)} />
        <label htmlFor="sc-time">Time</label>
        <input id="sc-time" type="time" required value={time} onChange={(e) => setTime(e.target.value)} />
        <label>Who Can Watch your Stream</label>
        <WhoCanWatch value={who} onChange={setWho} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>Schedule Stream</button>
      </form>
    </Modal>
  );
}
