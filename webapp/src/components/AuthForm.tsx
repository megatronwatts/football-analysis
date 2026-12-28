"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken, saveSession } from "@/lib/api";
import { hasLabel } from "@/lib/boxLabel";
import { BRAND, BOX } from "./Logo";
import { SplitShell } from "./SplitShell";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const signup = mode === "signup";
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (getToken()) router.replace(hasLabel() ? "/setup" : "/dashboard");
    else if (window.location.search.includes("expired")) setError("Please sign in again.");
  }, [router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (signup && password.length < 8) return setError("Use at least 8 characters for your password.");
    if (signup && password !== confirm) return setError("The two passwords do not match.");
    setBusy(true);
    try {
      const r = await api<{ token: string; email: string }>(signup ? "/api/signup" : "/api/login", {
        method: "POST",
        body: { email: email.trim(), password, ...(signup && name.trim() ? { name: name.trim() } : {}) },
      });
      saveSession(r.token, r.email, remember);
      router.replace(signup || hasLabel() ? "/setup" : "/dashboard");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <SplitShell
      title={<>Your game.<br />Live and analysed.</>}
      blurb={`Plug in the ${BOX} and follow your console match live: score, possession, momentum and more.`}
    >
      <h2>{signup ? "Create your account" : `Log in to ${BRAND}`}</h2>
      <p className="muted">{signup ? "Fill in your details to get started." : "Enter your details to continue."}</p>

      <form onSubmit={submit} noValidate={false}>
        {signup && (
          <>
            <label htmlFor="name">Your name (optional)</label>
            <input id="name" autoComplete="name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
          </>
        )}
        <label htmlFor="email">Email address</label>
        <input id="email" type="email" required autoComplete="email" placeholder="you@example.com"
          value={email} onChange={(e) => setEmail(e.target.value)} />

        <div className="row between">
          <label htmlFor="password">Password</label>
          {!signup && <Link className="link small-text" href="/forgot">Forgot password?</Link>}
        </div>
        <div className="with-action">
          <input id="password" type={show ? "text" : "password"} required placeholder="Password"
            autoComplete={signup ? "new-password" : "current-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <button type="button" onClick={() => setShow((s) => !s)}>{show ? "Hide" : "Show"}</button>
        </div>

        {signup && (
          <>
            <label htmlFor="confirm">Confirm password</label>
            <input id="confirm" type={show ? "text" : "password"} required autoComplete="new-password"
              placeholder="Type it again" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </>
        )}

        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Remember me on this device
        </label>

        {error && <p className="error" role="alert">{error}</p>}

        <button className="btn primary block" disabled={busy}>
          {busy ? "Please wait…" : signup ? "Create account" : "Log in"}
        </button>
      </form>

      <p className="switch">
        {signup ? <>Already have an account? <Link href="/login">Log In</Link></>
          : <>Don’t have an account? <Link href="/signup">Sign Up</Link></>}
      </p>
    </SplitShell>
  );
}
