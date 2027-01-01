"use client";

import { useEffect, useRef } from "react";
import type { LiveState, MatchEvent } from "../types";

const LATE_S = 25;          // older news than this is not celebrated (a tab that was asleep, a lost connection)
const keyOf = (e: MatchEvent) => `${e.event}|${e.team ?? ""}|${e.time ?? e.timestamp ?? ""}|${e.score ?? ""}`;

/** Calls `onEvent` once for every match event that happens while somebody is watching. The worker pushes events within half
 *  a second; the list in the regular state is the safety net. What happened before the page was opened is not replayed. */
export function useMatchEvents(state: LiveState | null, stateUrl: string | undefined, on: boolean, onEvent: (e: MatchEvent) => void) {
  const seen = useRef<Set<string> | null>(null);
  const newest = useRef(0);
  const call = useRef(onEvent);
  const url = useRef(stateUrl);
  useEffect(() => { call.current = onEvent; url.current = stateUrl; });

  const take = useRef((list: MatchEvent[], first: boolean) => {
    const known = seen.current ?? (seen.current = new Set());
    const fresh = list.filter((e) => e.event && e.event !== "hello" && e.event !== "goal_check" && !known.has(keyOf(e)));
    for (const e of fresh) { known.add(keyOf(e)); newest.current = Math.max(newest.current, e.time ?? 0); }
    if (first || document.hidden) return;
    for (const e of fresh) if (e.time === undefined || e.time > newest.current - LATE_S) call.current(e);
  });

  const events = state?.events;
  useEffect(() => {
    if (!events) return;
    const last = Math.max(0, ...events.map((e) => e.time ?? 0));
    if (last < newest.current - LATE_S) newest.current = last;      // the stream was started again, so its clock did too
    take.current(events, seen.current === null);
  }, [events]);

  const base = stateUrl?.split("?")[0] ?? "";
  useEffect(() => {
    if (!on || !base) return;
    let ws: WebSocket | undefined, timer: ReturnType<typeof setTimeout>, wait = 2000, done = false;
    const open = () => {
      if (done) return;
      try { ws = new WebSocket(url.current!.replace(/^http/, "ws").replace("/state?", "/events?")); } catch { return; }
      ws.onmessage = (m) => {
        wait = 2000;
        try {
          const e = JSON.parse(m.data) as MatchEvent & { history?: MatchEvent[] };
          if (e.event === "hello") take.current(e.history ?? [], seen.current === null); else if (seen.current) take.current([e], false);
        } catch { /* not for us */ }
      };
      ws.onclose = () => { if (!done) { timer = setTimeout(open, wait); wait = Math.min(wait * 2, 60_000); } };
    };
    open();
    return () => { done = true; clearTimeout(timer); ws?.close(); };
  }, [base, on]);
}
