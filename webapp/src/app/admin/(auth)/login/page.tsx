"use client";
import Link from "next/link";
import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { aapi, saveAdminToken } from "@/lib/adminApi";
import { Brand, Icon } from "@/components/admin/ui";

type Step = "login" | "totp" | "enroll" | "backup" | "forgot" | "sent" | "codes";
type LoginRes = { step: "totp" | "enroll"; challenge: string; secret?: string; otpauth_uri?: string };
type VerifyRes = { token: string; backup_codes: string[] | null };

function CodeBoxes({ value, onChange, onDone, bad }: { value: string; onChange: (v: string) => void; onDone: (v: string) => void; bad: boolean }) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  useEffect(() => { refs.current[0]?.focus(); }, []);
  const set = (digits: string, at: number) => {
    const next = (value.slice(0, at) + digits).slice(0, 6);
    onChange(next);
    refs.current[Math.min(next.length, 5)]?.focus();
    if (next.length === 6) onDone(next);
  };
  return (
    <div className={`ad-code ${bad ? "bad" : ""}`} role="group" aria-label="6-digit code">
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <input key={i} ref={(el) => { refs.current[i] = el; }} inputMode="numeric" autoComplete={i === 0 ? "one-time-code" : "off"} maxLength={6} aria-label={`Digit ${i + 1}`}
          value={value[i] ?? ""} onChange={(e) => { const d = e.target.value.replace(/\D/g, ""); if (d) set(d, i); else onChange(value.slice(0, i) + value.slice(i + 1)); }}
          onKeyDown={(e) => { if (e.key === "Backspace" && !value[i] && i > 0) { onChange(value.slice(0, i - 1)); refs.current[i - 1]?.focus(); } }}
          onPaste={(e) => { e.preventDefault(); set(e.clipboardData.getData("text").replace(/\D/g, ""), 0); }} />
      ))}
    </div>
  );
}

function Inner() {
  const router = useRouter();
  const expired = useSearchParams().get("expired");
  const [step, setStep] = useState<Step>("login");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [eye, setEye] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<LoginRes | null>(null);
  const [code, setCode] = useState("");
  const [backup, setBackup] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [token, setToken] = useState("");

  const go = async <T,>(fn: () => Promise<T>, ok: (v: T) => void) => {
    setBusy(true); setErr(null);
    try { ok(await fn()); } catch (e) { setErr((e as Error).message); setCode(""); } finally { setBusy(false); }
  };
  const finish = (t: string) => { saveAdminToken(t); router.replace("/admin"); };
  const verify = (c: string, b = "") => go(() => aapi<VerifyRes>("/api/admin/auth/verify", { method: "POST", body: { challenge: res?.challenge, code: c, backup_code: b } }), (v) => {
    if (v.backup_codes) { setCodes(v.backup_codes); setToken(v.token); setStep("codes"); } else finish(v.token);
  });

  return (
    <main className="ad-authcard">
      <Brand />
      {step === "login" && (
        <form onSubmit={(e) => { e.preventDefault(); go(() => aapi<LoginRes>("/api/admin/auth/login", { method: "POST", body: { email, password: pw } }), (r) => { setRes(r); setPw(""); setStep(r.step); }); }}>
          <h1>Log in</h1><p className="sub">Admins only. Sign in with your work account.</p>
          {expired && <p className="ad-strip warn" role="status">You were signed out. Please sign in again.</p>}
          <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required autoFocus placeholder="you@company.com" /></label>
          <label>Password<span className="ad-pw"><input type={eye ? "text" : "password"} value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" required placeholder="Enter your password" />
            <button type="button" className="ad-iconbtn" onClick={() => setEye((v) => !v)} aria-label={eye ? "Hide password" : "Show password"}><Icon name={eye ? "eyeoff" : "eye"} size={18} /></button></span></label>
          <button type="button" className="ad-textbtn" onClick={() => { setErr(null); setStep("forgot"); }}>Forgot password?</button>
          {err && <p className="ad-error" role="alert">{err}</p>}
          <button type="submit" className="ad-btn red block" disabled={busy || !email || !pw}>{busy ? <><i className="ad-spin" /> Signing you in…</> : "Log In"}</button>
        </form>
      )}
      {(step === "totp" || step === "enroll") && res && (
        <form onSubmit={(e) => { e.preventDefault(); if (code.length === 6) verify(code); }}>
          <h1>{step === "enroll" ? "Set Up Your Authenticator" : "Verify It Is You"}</h1>
          {step === "enroll" ? (
            <>
              <p className="sub">Add FastBet Admin to an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password…). Choose &ldquo;enter a setup key&rdquo; and type this key:</p>
              <p className="ad-secret" aria-label="Setup key">{res.secret?.replace(/(.{4})/g, "$1 ").trim()}</p>
              <p className="fine"><a href={res.otpauth_uri}>Open in an authenticator app on this device</a>. Then type the 6-digit code it shows.</p>
            </>
          ) : <p className="sub">Enter the 6-digit code from your authenticator app.</p>}
          <CodeBoxes value={code} onChange={setCode} onDone={(c) => verify(c)} bad={!!err} />
          {err && <p className="ad-error" role="alert">{err}</p>}
          <button type="submit" className="ad-btn red block" disabled={busy || code.length !== 6}>{busy ? <><i className="ad-spin" /> Checking…</> : "Verify"}</button>
          {step === "totp" && <button type="button" className="ad-textbtn center" onClick={() => { setErr(null); setStep("backup"); }}>Use a Backup Code</button>}
          <button type="button" className="ad-textbtn center" onClick={() => { setErr(null); setCode(""); setStep("login"); }}>Back to log in</button>
        </form>
      )}
      {step === "backup" && (
        <form onSubmit={(e) => { e.preventDefault(); verify("", backup); }}>
          <h1>Use a Backup Code</h1><p className="sub">Enter one of the 8 backup codes you saved. Each works once.</p>
          <label>Backup code<input value={backup} onChange={(e) => setBackup(e.target.value)} placeholder="xxxx-xxxx" autoComplete="off" autoFocus /></label>
          {err && <p className="ad-error" role="alert">{err}</p>}
          <button type="submit" className="ad-btn red block" disabled={busy || backup.trim().length < 8}>Verify</button>
          <button type="button" className="ad-textbtn center" onClick={() => { setErr(null); setStep("totp"); }}>Use my authenticator instead</button>
        </form>
      )}
      {step === "codes" && (
        <div>
          <h1>Save Your Backup Codes</h1><p className="sub">If you lose your phone, each of these signs you in once. They are shown only now. Store them somewhere safe, not in this browser.</p>
          <ul className="ad-codes">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
          <button type="button" className="ad-btn red block" onClick={() => finish(token)}>I have saved them, continue</button>
        </div>
      )}
      {step === "forgot" && (
        <form onSubmit={(e) => { e.preventDefault(); go(() => aapi("/api/admin/auth/forgot", { method: "POST", body: { email } }), () => setStep("sent")); }}>
          <h1>Reset Your Password</h1><p className="sub">Enter your work email and we will send you a reset link.</p>
          <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus placeholder="you@company.com" /></label>
          {err && <p className="ad-error" role="alert">{err}</p>}
          <button type="submit" className="ad-btn red block" disabled={busy || !email}>Send Reset Link</button>
          <button type="button" className="ad-textbtn center" onClick={() => { setErr(null); setStep("login"); }}>Back to log in</button>
        </form>
      )}
      {step === "sent" && (
        <div>
          <h1>Check Your Email</h1><p className="sub">If <strong>{email}</strong> is an admin account, a reset link is on its way. It works once and expires in one hour.</p>
          <button type="button" className="ad-btn outline block" onClick={() => setStep("login")}>Back to log in</button>
        </div>
      )}
      <p className="ad-authfoot"><Link href="/">fastbet</Link> · staff only. Everything you do here is logged.</p>
    </main>
  );
}

export default function LoginPage() {
  return <Suspense fallback={null}><Inner /></Suspense>;
}
