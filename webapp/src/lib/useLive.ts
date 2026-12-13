"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import type { LiveState, Session, Totals } from "./types";

/**
 * Follows one box: asks the API where its GPU pod is, then reads the pod directly once a second.
 * The pod URLs carry a 30-minute view pass, renewed a minute before it runs out.
 */
export function useLive(id: string) {
  const [session, setSession] = useState<Session | null>(null);
  const [state, setState] = useState<LiveState | null>(null);
  const [totals, setTotals] = useState<Totals | null>(null);
  const [problem, setProblem] = useState<"" | "not-yours" | "unreachable">("");

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let current: Session | null = null;
    let totalsAt = 0;
    setSession(null); setState(null); setTotals(null); setProblem("");

    const again = (ms: number) => { if (!stopped) timer = setTimeout(tick, ms); };

    async function tick() {
      try {
        const expiring = (current?.view_expires ?? 0) * 1000 - Date.now() < 60_000;
        if (current?.status !== "ready" || expiring) {
          const next = await api<Session>(`/api/devices/${encodeURIComponent(id)}/session`);
          if (stopped) return;
          current = next;
          setSession(next);
          setProblem("");
        }
        if (current.status !== "ready") {
          setState(null);
          return again(5000);
        }
        const res = await fetch(current.state_url!);
        if (res.status === 401) { current = null; return again(1000); }
        if (!res.ok) throw new Error("pod");
        const live = (await res.json()) as LiveState;
        if (stopped) return;
        setState(live);
        setProblem("");
        if (Date.now() - totalsAt > 10_000) {
          totalsAt = Date.now();
          fetch(current.summary_url!)
            .then((r) => (r.ok ? r.json() : null))
            .then((s) => { if (!stopped && s) setTotals(s.stats ?? null); })
            .catch(() => {});
        }
        again(1000);
      } catch (err) {
        if (stopped) return;
        if (err instanceof ApiError && err.status === 404) return setProblem("not-yours");
        current = null;
        setProblem("unreachable");
        again(5000);
      }
    }

    tick();
    return () => { stopped = true; clearTimeout(timer); };
  }, [id]);

  return { session, state, totals, problem };
}
