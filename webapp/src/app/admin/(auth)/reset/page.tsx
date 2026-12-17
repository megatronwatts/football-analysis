"use client";
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { aapi } from "@/lib/adminApi";
import { Brand } from "@/components/admin/ui";

function Inner() {
  const token = useSearchParams().get("token") ?? "";
  const [pw, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const mismatch = again.length > 0 && again !== pw;
  return (
    <main className="ad-authcard">
      <Brand />
      {done ? (
        <div><h1>Password Saved</h1><p className="sub">Your password is changed and every old session was signed out.</p><Link href="/admin/login" className="ad-btn red block">Log in</Link></div>
      ) : (
        <form onSubmit={async (e) => { e.preventDefault(); setBusy(true); setErr(null); try { await aapi("/api/admin/auth/reset", { method: "POST", body: { token, password: pw } }); setDone(true); } catch (er) { setErr((er as Error).message); } finally { setBusy(false); } }}>
          <h1>Create New Password</h1><p className="sub">At least 12 characters.</p>
          <label>New password<input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" minLength={12} required autoFocus /></label>
          <label>Confirm password<input type="password" value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" required aria-invalid={mismatch} /></label>
          {(mismatch || err) && <p className="ad-error" role="alert">{mismatch ? "The two passwords do not match." : err}</p>}
          <button type="submit" className="ad-btn red block" disabled={busy || pw.length < 12 || mismatch || !again || !token}>Save Password</button>
          {!token && <p className="ad-error" role="alert">This link is missing its token. Use the link from the email.</p>}
        </form>
      )}
    </main>
  );
}

export default function ResetPage() {
  return <Suspense fallback={null}><Inner /></Suspense>;
}
