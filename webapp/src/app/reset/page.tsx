"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { SplitShell } from "@/components/SplitShell";
import { api, saveSession } from "@/lib/api";

/** Opened from the emailed link: /reset?token=... The token is cleared from the address bar on load. */
export default function Reset() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const read = useRef(false);   // React runs effects twice in development; the token can only be read once

  useEffect(() => {
    if (read.current) return;
    read.current = true;
    setToken(new URLSearchParams(window.location.search).get("token") ?? "");
    window.history.replaceState(null, "", "/reset");
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password.length < 8) return setError("Use at least 8 characters for your password.");
    if (password !== confirm) return setError("The two passwords do not match.");
    setBusy(true);
    try {
      const r = await api<{ token: string; email: string }>("/api/password/reset", {
        method: "POST", body: { token, password },
      });
      saveSession(r.token, r.email, true);
      setDone(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (token === null) return <div className="spinner page" aria-label="Loading" />;

  return (
    <SplitShell title={<>The Game Decides.<br />You Just Bet.</>} blurb="Choose a new password for your account.">
      {done ? (
        <div className="center">
          <div className="badge-round ok" aria-hidden="true">✓</div>
          <h2>Password reset</h2>
          <p className="muted" role="status">Your password was changed and you are signed in.</p>
          <button className="btn primary block" onClick={() => router.replace("/dashboard")}>Go to dashboard</button>
        </div>
      ) : !token ? (
        <div className="center">
          <h2>This link is not valid</h2>
          <p className="muted">Open the link from your email again, or ask for a new one.</p>
          <Link className="btn primary block" href="/forgot">Ask for a new link</Link>
        </div>
      ) : (
        <>
          <h2>Set a new password</h2>
          <p className="muted">At least 8 characters.</p>
          <form onSubmit={submit}>
            <label htmlFor="password">New password</label>
            <div className="with-action">
              <input id="password" type={show ? "text" : "password"} required autoComplete="new-password"
                value={password} onChange={(e) => setPassword(e.target.value)} />
              <button type="button" onClick={() => setShow((s) => !s)}>{show ? "Hide" : "Show"}</button>
            </div>
            <label htmlFor="confirm">Confirm new password</label>
            <input id="confirm" type={show ? "text" : "password"} required autoComplete="new-password"
              value={confirm} onChange={(e) => setConfirm(e.target.value)} />
            {error && (
              <p className="error" role="alert">
                {error} {/expired|already used/.test(error) && <Link href="/forgot">Ask for a new link</Link>}
              </p>
            )}
            <button className="btn primary block" disabled={busy}>{busy ? "Please wait…" : "Reset password"}</button>
          </form>
        </>
      )}
    </SplitShell>
  );
}
