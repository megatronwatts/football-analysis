"use client";

import { useEffect, useRef, useState } from "react";
import { effectsOn, goalSound, onEffects, readyGoalSound } from "@/lib/feedback";
import { calm } from "@/lib/fx/gl";
import { Stage } from "@/lib/fx/stage";
import { useMatchEvents } from "@/lib/fx/useMatchEvents";
import type { LiveState, MatchEvent, Team } from "@/lib/types";

/** Effects are switched per device (Settings, Preferences, or the button on the picture). */
export function useEffects() {
  const [on, setOn] = useState(false);
  useEffect(() => { const read = () => setOn(effectsOn()); read(); return onEffects(read); }, []);
  return on;
}

interface Ribbon { id: number; icon: string; text: string; sub: string; side: Team | null; goal?: boolean; ms: number }
const SMALL: Record<string, [string, string]> = {
  corner: ["🚩", "Corner"], free_kick: ["🎯", "Free Kick"], throw_in: ["🙌", "Throw-In"], offside: ["✋", "Offside"], dangerous_attack: ["🔥", "On The Attack"],
};
const ATTACK_EVERY_MS = 25_000;
const HOT = 0.35, COOL = 0.22;          // a chance this good lights the edge of the picture; it goes out below the second one

export function MatchFx({ state, stateUrl, home, away }: { state: LiveState | null; stateUrl?: string; home: string; away: string }) {
  const on = useEffects();
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage | null>(null);
  const names = useRef({ home, away });
  const lastAttack = useRef(0), hot = useRef(false), next = useRef(0);
  const [queue, setQueue] = useState<Ribbon[]>([]);
  useEffect(() => { names.current = { home, away }; });

  useEffect(() => {
    if (!on || calm() || !canvas.current) return;
    try {
      stage.current = new Stage(canvas.current, () => box.current?.parentElement?.animate(
        [{ transform: "none" }, { transform: "translate(-7px,5px) rotate(-.25deg)" }, { transform: "translate(6px,-5px) rotate(.2deg)" }, { transform: "translate(-4px,-2px)" }, { transform: "translate(2px,2px)" }, { transform: "none" }],
        { duration: 420, easing: "ease-out" }));
    } catch { return; }                    // no WebGL: the ribbons still tell the story
    if (process.env.NODE_ENV !== "production") (window as unknown as { fbStage?: Stage }).fbStage = stage.current;
    return () => { stage.current?.stop(); stage.current = null; };
  }, [on]);

  useEffect(() => (on ? readyGoalSound() : undefined), [on]);

  const show = (r: Omit<Ribbon, "id">) => setQueue((q) => (r.goal ? [{ ...r, id: next.current++ }] : [...q, { ...r, id: next.current++ }].slice(-3)));
  useMatchEvents(state, stateUrl, on, (e: MatchEvent) => {
    const side = e.team === "home" || e.team === "away" ? e.team : null, name = side ? names.current[side] : "";
    const at = e.minute ?? "";
    if (e.event === "goal" && side) {
      if (e.unseen) return show({ icon: "⚽", text: "Goal", sub: [name, at].filter(Boolean).join(" · "), side, ms: 3200 });
      stage.current?.score(side); goalSound();
      show({ icon: "⚽", text: name, sub: [e.score?.replace("-", " – "), at].filter(Boolean).join(" · "), side, goal: true, ms: 4900 });
    } else if (SMALL[e.event]) {
      if (e.event === "dangerous_attack") { if (Date.now() - lastAttack.current < ATTACK_EVERY_MS) return; lastAttack.current = Date.now(); }
      const [icon, text] = SMALL[e.event];
      show({ icon, text, sub: [name, at].filter(Boolean).join(" · "), side, ms: 2600 });
      if (side) stage.current?.sparks(side === "home" ? -0.55 : 0.55, 0.3, side);
    } else if (e.event === "match_start" && !e.joined_late) show({ icon: "▶", text: "Kick-Off", sub: `${names.current.home} v ${names.current.away}`, side: null, ms: 3000 });
    else if (e.event === "full_time") show({ icon: "🏁", text: "Full Time", sub: e.score ? `${names.current.home} ${e.score.replace("-", " – ")} ${names.current.away}` : "", side: null, ms: 4500 });
    else if (e.event === "score_correction") show({ icon: "↺", text: "Score Corrected", sub: e.to?.replace("-", " – ") ?? "", side: null, ms: 3000 });
  });

  const now = queue[0];
  useEffect(() => {
    if (!now) return;
    const t = setTimeout(() => setQueue((q) => q.filter((x) => x.id !== now.id)), now.ms);
    return () => clearTimeout(t);
  }, [now]);

  // an attack that gets hot sets the end it is heading for on fire
  const chance = state?.analysis_active && state.stream_live && state.possession ? state.shot_likelihood ?? 0 : 0;
  const side = state?.possession ?? "home", homeRight = state?.home_attacks_right;
  useEffect(() => {
    hot.current = chance > (hot.current ? COOL : HOT);
    if (homeRight == null) return;
    stage.current?.heat(hot.current ? Math.min(1, 0.45 + chance * 0.6) : 0, homeRight === (side === "home"), side);
  }, [chance, side, homeRight, on]);

  if (!on) return null;
  return (
    <div className="fx" ref={box} aria-hidden="true">
      <canvas ref={canvas} />
      {now && <div key={now.id} className={`fx-ribbon ${now.side ?? "both"} ${now.goal ? "goal" : ""}`} style={{ animationDuration: `${now.ms}ms` }}>
        <i style={{ animationDuration: `${now.ms}ms` }} /><span className="fx-plate"><b><em>{now.icon}</em>{now.text}</b>{now.sub && <small>{now.sub}</small>}</span></div>}
    </div>
  );
}
