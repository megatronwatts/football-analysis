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

export function eventLabel(e: MatchEvent): string {
  switch (e.event) {
    case "goal":
      return `⚽ Goal ${teamName(e.team)}${e.score ? ` · ${e.score}` : ""}${e.unseen ? " (missed live)" : ""}`;
    case "match_start": return `▶ Match start${e.joined_late ? " (joined late)" : ""}`;
    case "period_end": return `⏸ ${(e.name ?? "").replace(/_/g, " ")}${e.score ? ` · ${e.score}` : ""}`;
    case "period_start": return `▶ ${PERIOD[e.name ?? ""] ?? e.name}`;
    case "full_time": return `⏹ Full time · ${e.score ?? ""}`;
    case "dangerous_attack": return `↗ ${teamName(e.team)} attack in the final third`;
    case "score_correction": return `Score corrected ${e.from} → ${e.to}`;
    default: return e.event;
  }
}
