"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Prefs } from "./types";

/** The account's settings. `set` shows the change at once and puts it back if the server refuses. */
export function usePrefs() {
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Prefs>("/api/me/prefs").then(setPrefs).catch((e) => setError((e as Error).message)); }, []);
  const set = useCallback(async (change: Partial<Prefs>) => {
    const before = prefs;
    if (!before) return false;
    setPrefs({ ...before, ...change });
    try { setPrefs(await api<Prefs>("/api/me/prefs", { method: "PUT", body: change })); setError(""); return true; }
    catch (e) { setPrefs(before); setError((e as Error).message); return false; }
  }, [prefs]);
  return { prefs, set, error };
}
