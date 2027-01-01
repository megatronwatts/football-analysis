"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";
import { money } from "@/lib/money";
import { EMOJI, type Activity, type Emoji, type Team } from "@/lib/types";
import { Icon } from "./Icon";
import { Avatar } from "./bits";

type Social = Pick<Activity, "comments" | "reactions" | "reactions_on">;

/** Emoji that drift up over the picture as new reactions come in. */
export function ReactionLayer({ counts }: { counts: Activity["reactions"] }) {
  const before = useRef<Activity["reactions"]>(undefined);
  const next = useRef(0);
  const [flying, setFlying] = useState<{ id: number; icon: string; x: number }[]>([]);
  useEffect(() => {
    if (!counts) return;
    const old = before.current;
    before.current = counts;
    if (!old) return;
    const fresh: { id: number; icon: string; x: number }[] = [];
    for (const side of ["home", "away"] as Team[]) for (const [key, icon] of EMOJI) {
      const n = Math.min(4, counts[side][key] - old[side][key]);
      for (let i = 0; i < n; i++) fresh.push({ id: next.current++, icon, x: (side === "home" ? 6 : 62) + Math.random() * 30 });
    }
    if (!fresh.length) return;
    setFlying((f) => [...f, ...fresh].slice(-24));
    const ids = new Set(fresh.map((f) => f.id));
    setTimeout(() => setFlying((f) => f.filter((x) => !ids.has(x.id))), 2600);
  }, [counts]);
  return <div className="fly" aria-hidden="true">{flying.map((f) => <span key={f.id} style={{ left: `${f.x}%` }}>{f.icon}</span>)}</div>;
}

/** The five reactions under one side of the match. */
export function Reactions({ id, side, label, counts, disabled, onChange }: {
  id: string; side: Team; label: string; counts: Activity["reactions"]; disabled?: boolean; onChange: (s: Social) => void;
}) {
  const send = (emoji: Emoji) => api<Social>(`/api/games/${encodeURIComponent(id)}/reactions`, { method: "POST", body: { side, emoji } }).then(onChange).catch(() => {});
  const short = (n: number) => (n >= 1000 ? `${+(n / 1000).toFixed(1)}K` : String(n));
  return (
    <div className="reactions" role="group" aria-label={`React to ${label}`}>
      {EMOJI.map(([key, icon, name]) => (
        <button key={key} type="button" disabled={disabled} onClick={() => send(key)} aria-label={`${name}, ${counts?.[side][key] ?? 0}`}><span aria-hidden="true">{icon}</span><small>{short(counts?.[side][key] ?? 0)}</small></button>
      ))}
    </div>
  );
}

/** Bets and comments in one list, newest at the bottom, with a box to write in. */
export function Chat({ id, activity, cur, live, moderate, me, onChange }: {
  id: string; activity: Activity | null; cur: string; live: boolean; moderate?: boolean; me?: string; onChange: (s: Social) => void;
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const list = useRef<HTMLUListElement>(null);
  const items = [
    ...(activity?.recent ?? []).map((r) => ({ at: r.placed_at, key: `b${r.placed_at}${r.username}${r.stake}`, id: "", who: r.username, body: `just placed ${money(r.stake, cur)} on ${r.pick_label.toLowerCase()}` })),
    ...(activity?.comments ?? []).map((m) => ({ at: m.created, key: m.id, id: m.id, who: m.username, body: m.body })),
  ].sort((a, b) => a.at - b.at);
  const last = items[items.length - 1]?.key;
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }); }, [last]);

  const post = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    try { onChange(await api<Social>(`/api/games/${encodeURIComponent(id)}/comments`, { method: "POST", body: { body: text } })); setText(""); setError(""); }
    catch (err) { setError((err as Error).message); }
  };
  const drop = (cid: string) => api<Social>(`/api/games/${encodeURIComponent(id)}/comments/${cid}`, { method: "DELETE" }).then(onChange).catch((e) => setError((e as Error).message));

  return (
    <div className="chat">
      <ul ref={list}>
        {items.length === 0 && <li className="muted">No bets or comments on this game yet.</li>}
        {items.map((m) => (
          <li key={m.key}>
            <Avatar name={m.who} user={m.who} size={24} />
            <span><b>@{m.who}</b> <small className="muted">{ago(m.at)}</small><span className="block-line">{m.body}</span></span>
            {m.id && (moderate || m.who === me) && <button type="button" className="link muted" onClick={() => drop(m.id)} aria-label={`Remove comment by ${m.who}`}><Icon name="close" size={14} /></button>}
          </li>
        ))}
      </ul>
      {live && (
        <form onSubmit={post}>
          <label className="sr-only" htmlFor={`say-${id}`}>Add a comment</label>
          <input id={`say-${id}`} value={text} maxLength={200} placeholder="Add a comment" autoComplete="off" onChange={(e) => setText(e.target.value)} />
          <button aria-label="Send comment" disabled={!text.trim()}><Icon name="send" /></button>
        </form>
      )}
      {error && <p className="error small-text" role="alert">{error}</p>}
    </div>
  );
}
