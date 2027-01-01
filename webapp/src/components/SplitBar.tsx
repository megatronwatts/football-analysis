"use client";

import { useEffect, useRef, useState } from "react";

/** Counts to a new value instead of jumping. */
function Count({ v }: { v: number | null }) {
  const [n, setN] = useState(v);
  const from = useRef(v);
  useEffect(() => {
    if (v === null || from.current === null) { from.current = v; setN(v); return; }
    const a = from.current, t0 = performance.now();
    let raf = requestAnimationFrame(function go(t) {
      const u = Math.min(1, Math.max(0, (t - t0) / 600)), x = a + (v - a) * (1 - (1 - u) ** 3);
      from.current = x; setN(x);
      if (u < 1) raf = requestAnimationFrame(go);
    });
    return () => cancelAnimationFrame(raf);
  }, [v]);
  return <>{n === null ? "–" : `${Math.round(n)}%`}</>;
}

/** The centre-out home / away bar from the live view designs. Values are 0-100, or null when unknown. */
export function SplitBar({ icon, label, home, away, hot }: { icon: string; label: string; hot?: boolean; home: number | null; away: number | null }) {
  const text = (v: number | null) => (v === null ? "–" : `${Math.round(v)}%`);
  return (
    <div className={`split-stat ${hot ? "hot" : ""}`}>
      <h4><span aria-hidden="true">{icon}</span> {label}</h4>
      <div className="split-line">
        <span className="home-text"><Count v={home} /></span>
        <div className="track" role="img" aria-label={`${label}: home ${text(home)}, away ${text(away)}`}>
          <div className="half left"><i style={{ width: `${home ?? 0}%` }} /></div>
          <div className="half right"><i style={{ width: `${away ?? 0}%` }} /></div>
        </div>
        <span className="away-text"><Count v={away} /></span>
      </div>
    </div>
  );
}
