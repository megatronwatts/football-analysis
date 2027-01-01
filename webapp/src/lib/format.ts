import type { MatchEvent, Team } from "./types";

export const teamName = (t?: Team | null) => (t === "home" ? "Home" : t === "away" ? "Away" : "–");

export const num = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(digits);

export const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export const PERIOD: Record<string, string> = {
  first_half: "1st half",
  second_half: "2nd half",
  extra_time_first_half: "Extra time 1",
  extra_time_second_half: "Extra time 2",
};

/** Stoppages nobody could name are in the list for settling bets, not for reading. */
export const shown = (events: MatchEvent[] | undefined) => (events ?? []).filter((e) => e.event !== "set_piece_unknown");

export function eventLabel(e: MatchEvent): string {
  switch (e.event) {
    case "goal":
      return `⚽ Goal ${teamName(e.team)}${e.score ? ` · ${e.score}` : ""}${e.unseen ? " (missed live)" : ""}`;
    case "match_start": return `▶ Match start${e.joined_late ? " (joined late)" : ""}`;
    case "period_end": return `⏸ ${(e.name ?? "").replace(/_/g, " ")}${e.score ? ` · ${e.score}` : ""}`;
    case "period_start": return `▶ ${PERIOD[e.name ?? ""] ?? e.name}`;
    case "full_time": return `⏹ Full time · ${e.score ?? ""}`;
    case "corner": return `⚑ Corner${e.team ? ` ${teamName(e.team)}` : ""}`;
    case "throw_in": return `↩ Throw-in${e.team ? ` ${teamName(e.team)}` : ""}`;
    case "free_kick": return `◎ Free kick${e.team ? ` ${teamName(e.team)}` : ""}`;
    case "offside": return `🚩 Offside${e.team ? ` ${teamName(e.team)}` : ""}`;
    case "dangerous_attack": return `↗ ${teamName(e.team)} attack in the final third`;
    case "score_correction": return `Score corrected ${e.from} → ${e.to}`;
    default: return e.event;
  }
}

/** Play coins, as in "1,850". The sign is added by the caller where one is wanted. */
export const coins = (n: number) => Math.round(n).toLocaleString("en-US");
export const signed = (n: number) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${coins(Math.abs(n))}`;

const SAME_DAY = (a: Date, b: Date) => a.toDateString() === b.toDateString();

/** "Today", "Yesterday", "This week" or a date: the group headings of the bets and notifications lists. */
export function dayGroup(seconds: number, now = new Date()): string {
  const d = new Date(seconds * 1000);
  if (SAME_DAY(d, now)) return "Today";
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (SAME_DAY(d, y)) return "Yesterday";
  const startOfWeek = new Date(now); startOfWeek.setHours(0, 0, 0, 0); startOfWeek.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  return d >= startOfWeek ? "This week" : d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

export const clock = (seconds: number) => new Date(seconds * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
export const dayTime = (seconds: number) => `${dayGroup(seconds)}, ${clock(seconds)}`;

export function ago(seconds: number, now = Date.now()): string {
  const s = Math.max(0, Math.round(now / 1000 - seconds));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min${s < 120 ? "" : "s"} ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} hr${s < 7200 ? "" : "s"} ago`;
  return `${Math.floor(s / 86400)} day${s < 172800 ? "" : "s"} ago`;
}

/** Local midnight at the start of a yyyy-mm-dd date, and the last second of it. */
export const startOfDay = (ymd: string) => Math.floor(new Date(`${ymd}T00:00:00`).getTime() / 1000);
export const endOfDay = (ymd: string) => Math.floor(new Date(`${ymd}T23:59:59`).getTime() / 1000);

/** Groups items by day heading, keeping the order they came in. */
export function groupByDay<T>(items: T[], at: (i: T) => number): [string, T[]][] {
  const out: [string, T[]][] = [];
  for (const it of items) {
    const g = dayGroup(at(it));
    const last = out[out.length - 1];
    if (last && last[0] === g) last[1].push(it); else out.push([g, [it]]);
  }
  return out;
}

/** "Tomorrow at 8:00 PM", "Fri 9 Jan at 8:00 PM": when a planned stream starts. */
export function planned(seconds: number, now = new Date()): string {
  const d = new Date(seconds * 1000);
  const t = new Date(now); t.setDate(now.getDate() + 1);
  const day = SAME_DAY(d, now) ? "Today" : SAME_DAY(d, t) ? "Tomorrow" : d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
  return `${day} at ${d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`;
}

/** "10:50" or "1:02:05". */
export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds)), two = (n: number) => String(n).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}
