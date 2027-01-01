"use client";

import { useEffect, useRef, useState } from "react";
import { Bars, type Flame } from "@/lib/fx/bars";
import { calm } from "@/lib/fx/gl";
import type { Team } from "@/lib/types";
import { useEffects } from "./MatchFx";
import { SplitBar } from "./SplitBar";

type Pair = { home: number | null; away: number | null };
const heatOf = (v: number | null, from: number, full: number) => (v === null ? 0 : Math.min(1, Math.max(0, (v - from) / (full - from))));

/** Possession, momentum and the chance of a goal. Strong momentum and good chances burn. */
export function SplitStats({ possession, momentum, chance, side, chanceLabel = "Likely to Score" }: {
  possession?: Partial<Record<Team, number>>; momentum: number | null; chance: number | null; side: Team | null; chanceLabel?: string;
}) {
  const on = useEffects();
  const box = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null), bars = useRef<Bars | null>(null);
  const [width, setWidth] = useState(0);
  const mo: Pair = momentum === null ? { home: null, away: null } : { home: (momentum + 1) * 50, away: (1 - momentum) * 50 };
  const shot: Pair = { home: side === "home" ? chance : null, away: side === "away" ? chance : null };

  useEffect(() => {
    if (!on || calm() || !canvas.current || !box.current) return;
    try { bars.current = new Bars(canvas.current); } catch { return; }
    const r = new ResizeObserver(() => setWidth(box.current?.clientWidth ?? 0));
    r.observe(box.current);
    return () => { r.disconnect(); bars.current?.stop(); bars.current = null; };
  }, [on]);

  const key = [mo.home, shot.home, shot.away, width].join();
  useEffect(() => {
    const el = box.current, b = bars.current;
    if (!el || !b) return;
    const all = el.getBoundingClientRect(), tracks = el.querySelectorAll<HTMLElement>(".track");
    const flame = (row: number, team: Team, v: number | null, heat: number): Flame => {
      const t = tracks[row].getBoundingClientRect(), mid = (t.left + t.right) / 2 - all.left, half = t.width / 2, s = team === "home" ? -1 : 1;
      return { root: mid, tip: mid + s * half * (v ?? 0) / 100, y: t.top + t.height / 2 - all.top + 40, heat, side: team };     // the canvas starts 40 px higher
    };
    b.set([flame(1, "home", mo.home, heatOf(mo.home, 62, 100) * 0.55), flame(1, "away", mo.away, heatOf(mo.away, 62, 100) * 0.55),
      flame(2, "home", shot.home, heatOf(shot.home, 8, 50)), flame(2, "away", shot.away, heatOf(shot.away, 8, 50))]);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- key holds every number used here
  }, [key, on]);

  const big = chance !== null && chance >= 35;
  return (
    <div className={`split-stats ${on ? "alive" : ""}`} ref={box}>
      {on && <canvas ref={canvas} aria-hidden="true" />}
      <SplitBar icon="⚽" label="Possession" home={possession?.home ?? null} away={possession?.away ?? null} />
      <SplitBar icon="🚀" label="Momentum" home={mo.home} away={mo.away} />
      <SplitBar icon={big ? "🔥" : "🎯"} label={chanceLabel} home={shot.home} away={shot.away} hot={big} />
    </div>
  );
}
