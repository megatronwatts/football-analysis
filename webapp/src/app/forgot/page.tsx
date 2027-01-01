"use client";

import Link from "next/link";
import { useState } from "react";
import { SplitShell } from "@/components/SplitShell";
import { api } from "@/lib/api";

export default function Forgot() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/password/forgot", { method: "POST", body: { email: email.trim() } });
      setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <SplitShell title={<>The Game Decides.<br />You Just Bet.</>} blurb="Forgot your password? We will email you a link to choose a new one.">
      {sent ? (
        <div className="center">
          <div className="badge-round ok" aria-hidden="true">✓</div>
          <h2>Check your email</h2>
          <p className="muted" role="status">
            If an account exists for <b>{email.trim()}</b>, a reset link is on its way. It works once and
            expires in an hour.
          </p>
          <Link className="btn primary block" href="/login">Back to log in</Link>
        </div>
      ) : (
        <>
          <h2>Forgot your password?</h2>
          <p className="muted">Enter the email you signed up with.</p>
          <form onSubmit={submit}>
            <label htmlFor="email">Email address</label>
            <input id="email" type="email" required autoComplete="email" placeholder="you@example.com"
              value={email} onChange={(e) => setEmail(e.target.value)} />
            {error && <p className="error" role="alert">{error}</p>}
            <button className="btn primary block" disabled={busy}>{busy ? "Please wait…" : "Send reset link"}</button>
          </form>
          <p className="switch">Remembered it? <Link href="/login">Back to log in</Link></p>
        </>
      )}
    </SplitShell>
  );
}
