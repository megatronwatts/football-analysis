/** The line icons of the designs, drawn on a 24 x 24 grid. */
const PATHS = {
  home: "M4 11 12 4l8 7v9h-5v-6H9v6H4z",
  games: "M8 7h8a5 5 0 0 1 5 5c0 3-1 6-3 6-1.5 0-2-2-3.5-2h-5C8 16 7.500 18 6 18c-2 0-3-3-3-6a5 5 0 0 1 5-5ZM8 10v4M6 12h4M15 11v.01M17 13v.01",
  bets: "M5 4h14v16H5zM9 9h6M9 13h6M9 17h3",
  board: "M4 20v-7h5v7M9 20V6h6v14M15 20v-9h5v9M3 20h18",
  bell: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19 12a7 7 0 0 0-.1-1.300l2-1.500-2-3.400-2.300 1a7 7 0 0 0-2.200-1.300L14 3h-4l-.4 2.500a7 7 0 0 0-2.200 1.300l-2.300-1-2 3.400 2 1.500a7 7 0 0 0 0 2.600l-2 1.500 2 3.400 2.300-1a7 7 0 0 0 2.200 1.300L10 21h4l.4-2.500a7 7 0 0 0 2.200-1.300l2.300 1 2-3.400-2-1.500c.1-.4.1-.9.1-1.300Z",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21a8 8 0 0 1 16 0",
  shield: "M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6zM12 10v4",
  sliders: "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5ZM9 19.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5Z",
  target: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 12v.01",
  cast: "M4 6h16v10h-4M4 11a6 6 0 0 1 6 6M4 15a2 2 0 0 1 2 2M4 6v2",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.300-1 .8-1 1.700M12 16.500v.01",
  logout: "M14 4H6v16h8M10 12h10M17 9l3 3-3 3",
  panel: "M4 5h16v14H4zM9 5v14",
  calendar: "M5 6h14v14H5zM5 10h14M9 3v4M15 3v4",
  box: "M4 9h16v8H4zM8 13h.01M12 13h5",
  plus: "M12 5v14M5 12h14",
  close: "M7 7l10 10M17 7 7 17",
  back: "m15 5-7 7 7 7",
  next: "m9 5 7 7-7 7",
  down: "m6 9 6 6 6-6",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  deposit: "M12 4v11M7 10l5 5 5-5M5 20h14",
  withdraw: "M12 15V4M7 9l5-5 5 5M5 20h14",
  bank: "M4 10 12 4l8 6zM6 10v7M10 10v7M14 10v7M18 10v7M4 20h16",
  eye: "M2 12s3.600-7 10-7 10 7 10 7-3.600 7-10 7S2 12 2 12ZM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  eyeoff: "M3 3l18 18M10.600 5.100A9.600 9.600 0 0 1 12 5c6.400 0 10 7 10 7a17 17 0 0 1-3 3.900M6.600 6.600C3.800 8.400 2 12 2 12s3.600 7 10 7c1.600 0 3-.4 4.300-1",
  trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM16 16l4 4",
  filter: "M4 6h16M7 12h10M10 18h4",
  send: "M4 12 20 4l-5 16-4-7z",
  full: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  chat: "M4 5h16v11H10l-4 4v-4H4z",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7v5l3 2",
  warn: "M12 4 2.500 20h19zM12 10v4M12 17v.01",
  check: "m5 12 5 5 9-10",
  link: "M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
  device: "M4 5h16v11H4zM9 20h6M12 16v4",
};
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.800" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

/** The big mark on result pop-ups: a scalloped seal (ok), or a round warning / error / waiting sign. */
export function Seal({ tone }: { tone: "ok" | "bad" | "warn" | "wait" }) {
  if (tone === "ok") {
    const pts = Array.from({ length: 48 }, (_, i) => {
      const a = (i / 48) * 2 * Math.PI, r = 30 + 2.5 * Math.cos(a * 12);
      return `${(34 + r * Math.cos(a)).toFixed(1)},${(34 + r * Math.sin(a)).toFixed(1)}`;
    }).join(" ");
    return (
      <svg className="seal" width="76" height="76" viewBox="0 0 68 68" aria-hidden="true">
        <polygon points={pts} fill="#34b55a" /><circle cx="34" cy="34" r="18" fill="#8fdca6" />
        <path d="m26 35 6 6 11-13" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  return <span className={`seal round-seal ${tone}`} aria-hidden="true"><Icon name={tone === "bad" ? "close" : tone === "warn" ? "warn" : "clock"} size={34} /></span>;
}
