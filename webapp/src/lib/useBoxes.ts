"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { BoxStatus, Device, MatchRow, Me, Session } from "./types";

export type Box = Device & { status?: BoxStatus; session?: Session };
export type Match = MatchRow & { device: Device };

/** The account's boxes, each with its live status and finished matches. */
export function useBoxes(withMatches = true) {
  const [boxes, setBoxes] = useState<Box[] | null>(null);
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const me = await api<Me>("/api/me");
      setBoxes(me.devices);
      for (const d of me.devices) {
        api<Session>(`/api/devices/${encodeURIComponent(d.id)}/session`)
          .then((s) => setBoxes((list) => list && list.map((b) =>
            b.id === d.id ? { ...b, status: s.status, session: s } : b)))
          .catch(() => {});
      }
      if (!withMatches) return;
      const lists = await Promise.all(me.devices.map((d) =>
        api<MatchRow[]>(`/api/devices/${encodeURIComponent(d.id)}/matches`)
          .then((rows) => rows.map((m) => ({ ...m, device: d })))));
      setMatches(lists.flat().sort((a, b) => b.created - a.created));
    } catch (err) {
      setError((err as Error).message);
    }
  }, [withMatches]);

  useEffect(() => { load(); }, [load]);

  return { boxes, matches, error, reload: load };
}

export const statusLabel: Record<BoxStatus, string> = {
  none: "Not running",
  stopped: "Not running",
  starting: "Starting",
  ready: "Live",
};
