"use client";

import { useState } from "react";
import { PasswordDialog } from "@/components/PasswordDialog";
import { api, replaceToken } from "@/lib/api";

export default function Security() {
  const [dialog, setDialog] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const others = async () => {
    setBusy(true); setMsg("");
    try {
      const r = await api<{ token: string }>("/api/me/logout-others", { method: "POST" });
      replaceToken(r.token);                 // this device stays signed in with the new token
      setMsg("Every other device has been signed out.");
    } catch (e) { setMsg((e as Error).message); }
    setBusy(false);
  };

  return (
    <>
      <h1>Security</h1>
      <section className="card">
        <h2>Password</h2>
        <p className="muted">Changing your password signs out your other devices.</p>
        <button className="btn small" onClick={() => setDialog(true)}>Change password</button>
      </section>
      <section className="card">
        <h2>Active Sessions</h2>
        <p className="muted">If you used FastBet on a shared or lost device, sign it out from here. This device stays signed in.</p>
        <button className="btn primary" onClick={others} disabled={busy}>Logout of All Other Sessions</button>
        {msg && <p role="status" className="muted">{msg}</p>}
        <p className="muted small-text">A list of each signed-in device is not available yet.</p>
      </section>
      <section className="card">
        <h2>Two-Factor Authentication</h2>
        <p className="muted">Sign-in codes by text message or email are not available yet. Until they are, use a long, unique password.</p>
      </section>
      {dialog && <PasswordDialog onClose={() => setDialog(false)} />}
    </>
  );
}
