import { num, teamName } from "@/lib/format";
import type { Team, Totals as T } from "@/lib/types";

type Row = [label: string, home: number | null | undefined, away: number | null | undefined, fmt?: (v: number) => string, share?: boolean];

const pct = (v: number) => `${v.toFixed(0)}%`;
const whole = (v: number) => String(v);

export function Totals({ totals: t }: { totals: T | null | undefined }) {
  if (!t) return <p className="muted">No live play analysed yet.</p>;
  const both = <V,>(p: Partial<Record<Team, V>> | undefined): [V | undefined, V | undefined] => [p?.home, p?.away];
  const [ph, pa] = both(t.passes);
  const [sh, sa] = both(t.avg_shape);
  const rows: Row[] = [
    ["Possession", ...both(t.possession_pct), pct, true],
    ["Field tilt (final-third possession)", ...both(t.field_tilt_pct), pct, true],
    ["Passes", ph?.attempted, pa?.attempted, whole, true],
    ["Pass completion", ph?.completion_pct, pa?.completion_pct, pct],
    ["Dangerous attacks", ...both(t.dangerous_attacks), whole, true],
    ["Balls won high up the pitch", ...both(t.balls_won_high), whole, true],
    ["Turnovers (lost the ball)", ...both(t.turnovers), whole, true],
    ["PPDA (lower = more pressing)", ...both(t.ppda), (v) => num(v, 1)],
    ["Average pressure applied", ...both(t.avg_pressure_applied), (v) => num(v, 2)],
    ["Avg defensive line (m)", sh?.line_height_m, sa?.line_height_m, (v) => num(v, 1)],
    ["Minimap distance (km)", ...both(t.distance_km_minimap), (v) => num(v, 1)],
  ];
  const best = (t.best_shots ?? []).slice(0, 3).map((b) => `${teamName(b.team)} ${Math.round(b.likelihood * 100)}%`);

  return (
    <div>
      {t.per_minute_note && <p className="muted small-text">{t.per_minute_note}</p>}
      {rows.map(([label, h, a, fmt = whole, share]) => (
        <div className="stat-row" key={label}>
          <div className="stat-top">
            <b>{h == null ? "–" : fmt(h)}</b><span>{label}</span><b>{a == null ? "–" : fmt(a)}</b>
          </div>
          {share && h != null && a != null && h + a > 0 && (
            <div className="share" aria-hidden="true">
              <i style={{ width: `${(100 * h) / (h + a)}%` }} /><i style={{ width: `${(100 * a) / (h + a)}%` }} />
            </div>
          )}
        </div>
      ))}
      {best.length > 0 && <p className="muted">Best chances: {best.join(" · ")}</p>}
    </div>
  );
}
