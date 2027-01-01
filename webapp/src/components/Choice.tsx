"use client";

import { GAME_NAMES, type Visibility } from "@/lib/types";

/** The outlined radio cards of the stream set-up screens. */
export function Choice<T extends string>({ name, value, onChange, options }: {
  name: string; value: T; onChange: (v: T) => void; options: { value: T; title: string; hint?: string }[];
}) {
  return (
    <div className="choices" role="radiogroup" aria-label={name}>
      {options.map((o) => (
        <label key={o.value} className={`choice ${value === o.value ? "on" : ""}`}>
          <input type="radio" name={name} checked={value === o.value} onChange={() => onChange(o.value)} />
          <i aria-hidden="true" />
          <span><b>{o.title}</b>{o.hint && <small>{o.hint}</small>}</span>
        </label>
      ))}
    </div>
  );
}

export const WhoCanWatch = ({ value, onChange }: { value: Visibility; onChange: (v: Visibility) => void }) => (
  <Choice name="Who can watch your stream" value={value} onChange={onChange} options={[
    { value: "public", title: "Public", hint: "Anyone on FastBet can find and watch you, and place bets on your games." },
    { value: "invite", title: "Only those invited", hint: "Only those you invited via your link can watch you, and bet on your games." },
  ]} />
);

/** The square game tags; `min` keeps at least that many picked. */
export function GameTags({ value, onChange, min = 0, disabled }: { value: string[]; onChange: (v: string[]) => void; min?: number; disabled?: boolean }) {
  const flip = (g: string) => {
    const next = value.includes(g) ? value.filter((x) => x !== g) : [...value, g];
    if (next.length >= min) onChange(next);
  };
  return (
    <div className="tags" role="group" aria-label="Games">
      {GAME_NAMES.map((g) => (
        <button key={g} type="button" className={`tag-btn ${value.includes(g) ? "on" : ""}`} aria-pressed={value.includes(g)} disabled={disabled} onClick={() => flip(g)}>{g}</button>
      ))}
    </div>
  );
}
