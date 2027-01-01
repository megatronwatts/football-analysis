"use client";

import { useEffect, useState } from "react";
import { api, getToken } from "./api";

// Who has a profile photo. The names that appear on one screen are asked for together and remembered for a few minutes.
const KEEP_MS = 5 * 60_000;
const known = new Map<string, { key: string; at: number }>();
let waiting = new Set<string>();
let timer: ReturnType<typeof setTimeout> | undefined;
const heard = new Set<() => void>();
const tell = () => heard.forEach((f) => f());

function ask(name: string) {
  const have = known.get(name);
  if (have && Date.now() - have.at < KEEP_MS) return;
  known.set(name, { key: have?.key ?? "", at: Date.now() });            // asked; also stops a second request
  waiting.add(name);
  timer ??= setTimeout(async () => {
    const names = [...waiting];
    waiting = new Set(); timer = undefined;
    for (let i = 0; i < names.length; i += 50) {
      const part = names.slice(i, i + 50);
      try {
        const r = await api<{ avatars: Record<string, string> }>(`/api/avatars?names=${encodeURIComponent(part.join(","))}`);
        for (const n of part) known.set(n, { key: r.avatars[n] ?? "", at: Date.now() });
      } catch { /* the letter stays; asked again in a few minutes */ }
    }
    tell();
  }, 60);
}

/** After changing my own photo ("" = removed). */
export function setPhoto(username: string, key: string) {
  known.set(username.toLowerCase(), { key, at: Date.now() });
  tell();
}

/** The address of somebody's photo, or "" when they have none. */
export function usePhoto(username?: string): string {
  const name = (username ?? "").replace(/^@/, "").toLowerCase();
  const [key, setKey] = useState("");
  useEffect(() => {
    if (!/^[a-z0-9_]{3,20}$/.test(name) || !getToken()) { setKey(""); return; }
    const read = () => setKey(known.get(name)?.key ?? "");
    heard.add(read);
    ask(name); read();
    return () => { heard.delete(read); };
  }, [name]);
  return key && `/api/avatars/${key}.jpg`;
}
