"use client";

import { useEffect, useRef, useState } from "react";

export function CodeBoxes({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const digits = value.padEnd(6).split("");
  const set = (i: number, ch: string) => {
    const next = digits.slice(); next[i] = ch || " ";
    onChange(next.join("").replace(/\s+$/, ""));
    if (ch && i < 5) refs.current[i + 1]?.focus();
  };
  return (
    <div className="code-boxes" role="group" aria-label="Verification code">
      {digits.map((d, i) => (
        <input key={i} ref={(el) => { refs.current[i] = el; }} inputMode="numeric" autoComplete={i ? "off" : "one-time-code"} maxLength={1} value={d.trim()} aria-label={`Digit ${i + 1}`}
          onChange={(e) => set(i, e.target.value.replace(/\D/g, "").slice(-1))}
          onKeyDown={(e) => { if (e.key === "Backspace" && !digits[i].trim() && i > 0) refs.current[i - 1]?.focus(); }}
          onPaste={(e) => { const t = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6); if (t) { e.preventDefault(); onChange(t); } }} />
      ))}
    </div>
  );
}

/** The "enter the code we sent" form, with a resend link that waits 32 seconds as in the designs. */
export function CodeForm({ masked, action, onSubmit, onResend }: { masked: string; action: string; onSubmit: (code: string) => Promise<void>; onResend?: () => Promise<void> }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [wait, setWait] = useState(32);
  useEffect(() => { if (wait <= 0) return; const t = setTimeout(() => setWait(wait - 1), 1000); return () => clearTimeout(t); }, [wait]);
  const run = async (f: () => Promise<void>) => {
    setBusy(true); setError("");
    try { await f(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); run(() => onSubmit(code)); }}>
      <p className="muted">Please enter the code we sent to {masked} below. It works for 10 minutes.</p>
      <CodeBoxes value={code} onChange={setCode} />
      {error && <p className="error" role="alert">{error}</p>}
      <button className="btn primary block" disabled={busy || code.replace(/\s/g, "").length < 6}>{action}</button>
      {onResend && <p className="switch">Didn’t get a code? {wait > 0 ? `Resend in ${wait}s` : <button type="button" className="link" disabled={busy} onClick={() => run(async () => { await onResend(); setCode(""); setWait(32); })}>Resend</button>}</p>}
    </form>
  );
}
