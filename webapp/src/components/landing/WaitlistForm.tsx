"use client";

import { useState } from "react";

/** "Leave your email" on the phone page. Posts to the API's public /api/waitlist; no account is created. */
export function WaitlistForm() {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [msg, setMsg] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setState("busy"); setMsg("");
    try {
      const r = await fetch("/api/waitlist", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email, source: "landing-mobile" }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.detail || "Something went wrong. Try again.");
      setState("done"); setMsg("You're on the list. We'll email you when FastBet opens.");
    } catch (err) {
      setState("error"); setMsg(err instanceof Error ? err.message : "Something went wrong. Try again.");
    }
  }
  return (
    <form className="mp-waitlist" onSubmit={submit} noValidate>
      <input type="email" inputMode="email" autoComplete="email" placeholder="you@example.com" aria-label="Email address" value={email} onChange={(e) => setEmail(e.target.value)} required />
      <button type="submit" className="mp-btn mp-btn-red" disabled={state === "busy"}>{state === "busy" ? "Sending…" : "Get Early Access"}</button>
      {msg && <p role="status" className={state === "error" ? "mp-form-err" : "mp-form-ok"}>{msg}</p>}
    </form>
  );
}
