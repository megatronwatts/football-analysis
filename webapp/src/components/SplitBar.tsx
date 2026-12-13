/** The centre-out home / away bar from the live view designs. Values are 0-100, or null when unknown. */
export function SplitBar({ icon, label, home, away }: { icon: string; label: string; home: number | null; away: number | null }) {
  const text = (v: number | null) => (v === null ? "–" : `${Math.round(v)}%`);
  return (
    <div className="split-stat">
      <h4><span aria-hidden="true">{icon}</span> {label}</h4>
      <div className="split-line">
        <span className="home-text">{text(home)}</span>
        <div className="track" role="img" aria-label={`${label}: home ${text(home)}, away ${text(away)}`}>
          <div className="half left"><i style={{ width: `${home ?? 0}%` }} /></div>
          <div className="half right"><i style={{ width: `${away ?? 0}%` }} /></div>
        </div>
        <span className="away-text">{text(away)}</span>
      </div>
    </div>
  );
}
