"use client";

import { useEffect, useRef } from "react";
import type { LiveState, Team } from "@/lib/types";

const L = 105;
const W = 68;
const COLOR: Record<Team, string> = { home: "#beffde", away: "#ffd966" };

/** Positions read from the game's minimap, in pitch metres. */
export function Pitch({ state }: { state: LiveState | null }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const c = ref.current;
    const g = c?.getContext("2d");
    if (!c || !g) return;
    const sx = c.width / L;
    const sy = c.height / W;
    const mm = state?.minimap;
    const stats = state?.stats;
    const attacks = state?.home_attacks_right;

    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = "#1b4d2e";
    g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "rgba(255,255,255,0.025)";
    for (let i = 1; i < 10; i += 2) g.fillRect((i * c.width) / 10, 0, c.width / 10, c.height);
    g.strokeStyle = "#7fae8d";
    g.lineWidth = 2;
    g.strokeRect(1, 1, c.width - 2, c.height - 2);
    g.beginPath(); g.moveTo(c.width / 2, 0); g.lineTo(c.width / 2, c.height); g.stroke();
    g.beginPath(); g.arc(c.width / 2, c.height / 2, 9.15 * sx, 0, Math.PI * 2); g.stroke();
    for (const side of [0, 1]) {
      const x0 = side ? c.width : 0;
      const dir = side ? -1 : 1;
      g.strokeRect(Math.min(x0, x0 + dir * 16.5 * sx), (W / 2 - 20.16) * sy, 16.5 * sx, 40.32 * sy);
      g.strokeRect(Math.min(x0, x0 + dir * 5.5 * sx), (W / 2 - 9.16) * sy, 5.5 * sx, 18.32 * sy);
    }

    if (!mm || !state?.analysis_active) {
      g.fillStyle = "rgba(0,0,0,.35)";
      g.fillRect(0, 0, c.width, c.height);
      g.fillStyle = "#e8ecf4";
      g.font = "32px system-ui";
      g.textAlign = "center";
      g.fillText("Positions show while the ball is in play", c.width / 2, c.height / 2);
      return;
    }

    if (attacks != null && stats?.shape) {
      g.setLineDash([10, 8]);
      for (const team of ["home", "away"] as const) {
        const line = stats.shape[team]?.line_height;
        if (line == null) continue;
        const right = team === "home" ? attacks : !attacks;
        const x = (right ? line : L - line) * sx;
        g.strokeStyle = COLOR[team];
        g.beginPath(); g.moveTo(x, 0); g.lineTo(x, c.height); g.stroke();
      }
      g.setLineDash([]);
    }

    for (const team of ["home", "away"] as const) {
      for (const p of mm[team] ?? []) {
        const x = p.x * sx;
        const y = p.y * sy;
        g.strokeStyle = COLOR[team];
        g.lineWidth = 2;
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + p.vx * sx * 0.8, y + p.vy * sy * 0.8); g.stroke();
        g.fillStyle = COLOR[team];
        g.beginPath();
        if (team === "home") g.arc(x, y, 13, 0, Math.PI * 2);
        else { g.moveTo(x, y - 15); g.lineTo(x + 14, y + 11); g.lineTo(x - 14, y + 11); g.closePath(); }
        g.fill();
        if (team === state.possession && p.id === stats?.carrier_id) {
          g.strokeStyle = "#fff";
          g.lineWidth = 4;
          g.beginPath(); g.arc(x, y, 21, 0, Math.PI * 2); g.stroke();
        }
      }
    }
    if (mm.ball) {
      g.fillStyle = "#fff";
      g.strokeStyle = "#000";
      g.lineWidth = 2;
      g.beginPath(); g.arc(mm.ball[0] * sx, mm.ball[1] * sy, 9, 0, Math.PI * 2); g.fill(); g.stroke();
    }
  }, [state]);

  return <canvas ref={ref} className="pitch" width={1050} height={680} role="img" aria-label="Pitch map of player positions" />;
}
