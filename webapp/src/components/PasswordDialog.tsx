"use client";

import { useState } from "react";
import { api, replaceToken } from "@/lib/api";
import { Seal } from "./Icon";
import { Modal } from "./Modal";

export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const [cur, setCur] = useState("");
  const [pw, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const rules: [string, boolean, boolean][] = [
    ["8+ characters", pw.length >= 8, true], ["Number", /\d/.test(pw), false], ["Letter", /[A-Za-z]/.test(pw), false], ["Special character", /[^A-Za-z0-9]/.test(pw), false],
  ];
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError("");
    if (pw !== again) return setError("The two new passwords are not the same.");
    setBusy(true);
    try {
      const r = await api<{ token: string }>("/api/me/password", { method: "POST", body: { current: cur, password: pw } });
      replaceToken(r.token);
      setDone(true);
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  return (
    <Modal title={done ? "Successful" : "Change Password"} onClose={onClose}>
      {done ? (
        <>
          <div className="center"><Seal tone="ok" /></div>
          <h3 className="center">Password Changed</h3>
          <p className="muted center">Your new password has been changed successfully. Your other devices were signed out.</p>
          <button className="btn primary block" onClick={onClose}>Done</button>
        </>
      ) : (
        <form onSubmit={submit}>
          <label htmlFor="cur-pw">Current Password</label>
          <input id="cur-pw" type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required />
          <label htmlFor="new-pw">New Password</label>
          <input id="new-pw" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
          <ul className="rules" aria-label="Password hints">
            {rules.map(([t, ok, req]) => <li key={t} className={ok ? "ok" : ""}>{ok ? "✓" : "○"} {t}{!req && <small> (recommended)</small>}</li>)}
          </ul>
          <label htmlFor="again-pw">Confirm New Password</label>
          <input id="again-pw" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required />
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block" disabled={busy}>Change Password</button>
        </form>
      )}
    </Modal>
  );
}
