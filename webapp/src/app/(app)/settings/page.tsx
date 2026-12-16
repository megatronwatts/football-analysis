"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/bits";
import { Modal } from "@/components/Modal";
import { PasswordDialog } from "@/components/PasswordDialog";
import { api, ApiError, clearSession, getEmail, saveEmail } from "@/lib/api";
import type { Me } from "@/lib/types";

type Dialog = "" | "email" | "password" | "deactivate" | "delete";

function CodeBoxes({ value, onChange }: { value: string; onChange: (v: string) => void }) {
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
        <input key={i} ref={(el) => { refs.current[i] = el; }} inputMode="numeric" maxLength={1} value={d.trim()} aria-label={`Digit ${i + 1}`}
          onChange={(e) => set(i, e.target.value.replace(/\D/g, "").slice(-1))}
          onKeyDown={(e) => { if (e.key === "Backspace" && !digits[i].trim() && i > 0) refs.current[i - 1]?.focus(); }}
          onPaste={(e) => { const t = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6); if (t) { e.preventDefault(); onChange(t); } }} />
      ))}
    </div>
  );
}

function EmailDialog({ onClose, onDone }: { onClose: () => void; onDone: (email: string) => void }) {
  const [step, setStep] = useState<"enter" | "code" | "done">("enter");
  const [email, setEmail] = useState("");
  const [ticket, setTicket] = useState("");
  const [masked, setMasked] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const start = async (e: React.FormEvent) => {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const r = await api<{ ticket: string; masked: string }>("/api/me/email/start", { method: "POST", body: { email } });
      setTicket(r.ticket); setMasked(r.masked); setCode(""); setStep("code");
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  const confirm = async (e: React.FormEvent) => {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const r = await api<{ email: string }>("/api/me/email/confirm", { method: "POST", body: { ticket, code } });
      onDone(r.email); setStep("done");
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };

  return (
    <Modal title={step === "done" ? "Successful" : "Change Email Address"} onClose={onClose}>
      {step === "enter" && (
        <form onSubmit={start}>
          <label htmlFor="new-email">Email Address</label>
          <input id="new-email" type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <p className="muted small-text">Enter an email address different from your current one. We send a code to it.</p>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block" disabled={busy}>Continue</button>
        </form>
      )}
      {step === "code" && (
        <form onSubmit={confirm}>
          <h3>Confirm Email Address</h3>
          <p className="muted small-text">Please enter the code we sent to {masked} below. It works for 10 minutes.</p>
          <CodeBoxes value={code} onChange={setCode} />
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block" disabled={busy || code.length < 6}>Verify Email Address</button>
          <button type="button" className="link" onClick={() => { setStep("enter"); setError(""); }}>Use a different address</button>
        </form>
      )}
      {step === "done" && (
        <>
          <div className="badge-round ok" aria-hidden="true">✓</div>
          <h3 className="center">Email Confirmed</h3>
          <p className="muted center">Your email address has been verified and changed successfully.</p>
          <button className="btn primary block" onClick={onClose}>Done</button>
        </>
      )}
    </Modal>
  );
}

function DangerDialog({ kind, onClose, onDone }: { kind: "deactivate" | "delete"; onClose: () => void; onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const del = kind === "delete";
  const go = async (e: React.FormEvent) => {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      await api(del ? "/api/me" : "/api/me/deactivate", { method: del ? "DELETE" : "POST", body: { password: pw } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
      setBusy(false);
    }
  };
  return (
    <Modal title={del ? "Delete Account" : "Deactivate Account"} onClose={onClose}>
      <form onSubmit={go}>
        <p className="muted">
          {del ? "This permanently deletes your account, bets, wallet and saved matches. Your boxes are released. It can't be undone."
            : "This hides you from the leaderboard and signs you out everywhere. To reactivate, just log back in with your usual email and password."}
        </p>
        <label htmlFor="danger-pw">Your password</label>
        <input id="danger-pw" type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button type="button" className="btn block" onClick={onClose}>Cancel</button>
          <button className="btn primary block" disabled={busy}>{del ? "Yes, Delete" : "Yes, Deactivate"}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function Account() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [bio, setBio] = useState("");
  const [msg, setMsg] = useState("");
  const [dialog, setDialog] = useState<Dialog>("");
  const [email, setEmail] = useState(getEmail());

  useEffect(() => {
    api<Me>("/api/me").then((m) => { setMe(m); setName(m.name ?? ""); setUsername(m.username ?? ""); setBio(m.bio ?? ""); setEmail(m.email); }).catch(() => {});
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setMsg("");
    try {
      await api("/api/me", { method: "PUT", body: { name: name.trim(), username: username.trim(), bio: bio.trim() } });
      setMsg("Saved");
    } catch (err) { setMsg((err as Error).message); }
  };
  const leave = () => { clearSession(); router.replace("/login"); };

  return (
    <>
      <h1>Account Settings</h1>
      <section className="card">
        <div className="row"><Avatar name={username || email} size={72} /><div><b>@{username || "…"}</b><small className="muted block-line">{email}</small></div></div>
        <form onSubmit={save}>
          <label htmlFor="display-name">Display Name</label>
          <input id="display-name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
          <label htmlFor="username">Username</label>
          <input id="username" value={username} maxLength={20} autoCapitalize="none" onChange={(e) => setUsername(e.target.value)} />
          <small className="muted">3 to 20 letters, numbers or underscores. This is the name on the leaderboard.</small>
          <label htmlFor="bio">Bio</label>
          <textarea id="bio" rows={3} maxLength={240} value={bio} onChange={(e) => setBio(e.target.value)} placeholder="Football fanatic. Weekend baller." />
          <div className="row"><button className="btn small" disabled={!me}>Save Changes</button>{msg && <span className="muted" role="status">{msg}</span>}</div>
        </form>
      </section>

      <section className="card">
        <h2>Login Details</h2>
        <div className="detail-row"><span><b>Email Address</b><small className="muted block-line">{email}</small></span>
          <button className="btn small" onClick={() => setDialog("email")}>Change</button></div>
        <div className="detail-row"><span><b>Password</b><small className="muted block-line">Choose a new one any time</small></span>
          <button className="btn small" onClick={() => setDialog("password")}>Change</button></div>
        <p className="muted small-text">A phone number isn&apos;t used yet: sign-in codes by text message are not available.</p>
      </section>

      <section className="card">
        <h2>Danger Zone</h2>
        <div className="detail-row"><span><b>Deactivate Account</b><small className="muted block-line">Temporarily hide your profile and pause betting</small></span>
          <button className="btn small danger" onClick={() => setDialog("deactivate")}>Deactivate</button></div>
        <div className="detail-row"><span><b>Delete Account</b><small className="muted block-line">Permanently delete your FastBet account</small></span>
          <button className="btn small danger" onClick={() => setDialog("delete")}>Delete</button></div>
        <button className="btn small" onClick={leave}>Log out</button>
      </section>

      {dialog === "email" && <EmailDialog onClose={() => setDialog("")} onDone={(e) => { setEmail(e); saveEmail(e); }} />}
      {dialog === "password" && <PasswordDialog onClose={() => setDialog("")} />}
      {(dialog === "deactivate" || dialog === "delete") && <DangerDialog kind={dialog} onClose={() => setDialog("")} onDone={leave} />}
    </>
  );
}
