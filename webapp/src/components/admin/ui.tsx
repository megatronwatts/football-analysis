"use client";
// Small building blocks of the admin panel: icons, tabs, status pills, modal, toast, data hook.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { aapi } from "@/lib/adminApi";

// ---- icons (24px stroke icons) ---------------------------------------------------------------------------------------------
const PATHS: Record<string, string> = {
  dashboard: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c.6-3.4 3.2-5.5 6.5-5.5s5.9 2.1 6.5 5.5M16 4.4a3.5 3.5 0 0 1 0 6.2M18 14.8c1.9.7 3.1 2.4 3.5 5.2",
  streams: "M12 13a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8.6 15.4a5 5 0 0 1 0-6.8M15.4 8.6a5 5 0 0 1 0 6.8M5.7 18.3a9 9 0 0 1 0-12.6M18.3 5.7a9 9 0 0 1 0 12.6",
  money: "M3 6h18v12H3zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM6.5 9v.01M17.5 15v.01",
  target: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
  devices: "M6 10V7a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v3M3 10h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM8 15h.01M12 15h4",
  shield: "M12 3 5 6v5c0 4.5 3 8.2 7 10 4-1.8 7-5.5 7-10V6z",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1 1-1.1 1.8M12 17v.01",
  support: "M4 14v-2a8 8 0 0 1 16 0v2M4 14h3v5H5a1 1 0 0 1-1-1zM20 14h-3v5h2a1 1 0 0 0 1-1z",
  logout: "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10",
  bell: "M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM20 20l-4-4",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z",
  panel: "M4 5h16v14H4zM9 5v14",
  plus: "M12 5v14M5 12h14",
  up: "M7 17 17 7M8 7h9v9",
  eye: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12ZM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  eyeoff: "M3 3l18 18M10.6 5.1A9.6 9.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3 3.9M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7c1.6 0 3-.4 4.3-1M9.9 9.9a3 3 0 0 0 4.2 4.2",
  chevron: "m9 6 6 6-6 6",
  x: "M6 6l12 12M18 6 6 18",
  check: "m5 12 5 5 9-10",
  book: "M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h10",
  mail: "M3 6h18v12H3zM3 7l9 6 9-6",
  scale: "M12 3v18M6 21h12M5 7h14M5 7l-3 7a3.5 3.5 0 0 0 6 0zM19 7l-3 7a3.5 3.5 0 0 0 6 0z",
  doc: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
  lock: "M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3",
  menu: "M4 7h16M4 12h16M4 17h16",
};

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name] ?? PATHS.help} />
    </svg>
  );
}

export function Brand() {
  return (
    <div className="ad-authbrand">
      <svg width="34" height="25" viewBox="0 0 28 22" aria-hidden="true"><path d="M0 6 28 0 14 22 11.5 13 16 7 7.5 11Z" fill="#f30c2c" /></svg>
      <span><i>FastBet</i> <em>Admin</em></span>
    </div>
  );
}

// ---- people ----------------------------------------------------------------------------------------------------------------
const TONES = ["#f4a6b1", "#9ed8c6", "#f5cf7a", "#a8b8f0", "#c9a8e8", "#f2b48c"];
export function Avatar({ name, size = 40 }: { name: string; size?: number }) {
  const label = name.replace(/^@/, "").trim() || "?";
  const tone = TONES[[...label].reduce((a, c) => a + c.charCodeAt(0), 0) % TONES.length];
  return (
    <span className="ad-avatar" style={{ width: size, height: size, background: tone, fontSize: size * 0.38 }} aria-hidden="true">
      {label.slice(0, 2).toUpperCase()}
    </span>
  );
}

export function Person({ name, handle }: { name: string; handle: string }) {
  return (
    <span className="ad-person">
      <Avatar name={name || handle} />
      <span><strong>{name || handle}</strong><small>@{handle}</small></span>
    </span>
  );
}

// ---- layout pieces ---------------------------------------------------------------------------------------------------------------
export function PageHead({ title, sub, right, tabs }: { title: string; sub?: string; right?: React.ReactNode; tabs?: React.ReactNode }) {
  return (
    <header className="ad-head">
      <div><h1>{title}</h1>{sub && <p>{sub}</p>}</div>
      {right && <div className="ad-head-right">{right}</div>}
      {tabs}
    </header>
  );
}

export function Tabs<T extends string>({ items, value, onChange }: { items: { id: T; label: string; badge?: number }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="ad-tabs" role="tablist">
      {items.map((t) => (
        <button key={t.id} type="button" role="tab" aria-selected={value === t.id} className={value === t.id ? "on" : ""} onClick={() => onChange(t.id)}>
          {t.label}{t.badge ? <b>{t.badge}</b> : null}
        </button>
      ))}
    </div>
  );
}

const PILL: Record<string, string> = {
  approved: "ok", verified: "ok", connected: "ok", live: "ok", paid: "ok", succeeded: "ok", resolved: "ok", active: "ok", won: "ok", matched: "ok",
  pending: "warn", "under review": "warn", submitted: "warn", processing: "warn", open: "warn", escalated: "warn", disconnected: "warn",
  rejected: "bad", failed: "bad", suspended: "bad", lost: "bad", closed: "bad", mismatch: "bad",
  void: "mute", ended: "mute", none: "mute",
};
export function Pill({ children }: { children: string }) {
  return <span className={`ad-pill ${PILL[children.toLowerCase()] ?? "mute"}`}>{children}</span>;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="ad-empty">{children}</p>;
}
export function ErrorLine({ error }: { error: string | null }) {
  return error ? <p className="ad-error" role="alert">{error}</p> : null;
}

export function Toggle({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return <button type="button" role="switch" aria-checked={on} aria-label={label} className={`ad-switch ${on ? "on" : ""}`} onClick={() => onChange(!on)}><i /></button>;
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); prev?.focus(); };
  }, [onClose]);
  return (
    <div className="ad-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`ad-modal ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
        <header><h2>{title}</h2><button type="button" className="ad-x" onClick={onClose} aria-label="Close"><Icon name="x" size={16} /></button></header>
        {children}
      </div>
    </div>
  );
}

// ---- toast -------------------------------------------------------------------------------------------------------------------------
const ToastCtx = createContext<(msg: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastHost({ children }: { children: React.ReactNode }) {
  const [t, setT] = useState<{ msg: string; bad: boolean } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const show = useCallback((msg: string, bad = false) => {
    setT({ msg, bad });
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setT(null), 4000);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {t && <div className={`ad-toast ${t.bad ? "bad" : ""}`} role="status">{t.msg}</div>}
    </ToastCtx.Provider>
  );
}

// ---- data --------------------------------------------------------------------------------------------------------------------------
/** GET a path (null = wait); reloads when the path changes. `reload()` fetches again. */
export function useAdminData<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setLoading(true);
    aapi<T>(path)
      .then((d) => { if (live) { setData(d); setError(null); } })
      .catch((e: Error) => { if (live) setError(e.message); })
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [path, tick]);
  return { data, error, loading, reload: () => setTick((n) => n + 1) };
}

/** Runs an action, shows its error as a toast and reloads on success. */
export function useAct(reload: () => void) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    try {
      await fn();
      if (done) toast(done);
      reload();
      return true;
    } catch (e) {
      toast((e as Error).message, true);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { act, busy };
}
