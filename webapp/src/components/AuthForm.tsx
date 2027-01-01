"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken, saveSession } from "@/lib/api";
import { hasLabel } from "@/lib/boxLabel";
import type { Me } from "@/lib/types";
import { Choice, GameTags } from "./Choice";
import { CodeForm } from "./CodeStep";
import { Icon, Seal } from "./Icon";
import { BRAND } from "./Logo";
import { PhotoPicker } from "./PhotoPicker";
import { SplitShell } from "./SplitShell";

interface Signed { token: string; email: string }
interface Ticket { ticket: string; masked: string }
type Role = "bettor" | "streamer";
type Step = "type" | "info" | "password" | "verify" | "profile" | "done";
const STEPS: [Step, string][] = [["type", "Account Type"], ["info", "Personal Info"], ["password", "Set Password"], ["verify", "Verify Email"], ["profile", "Set Up Profile"]];

/** ?next=/games/… after an invite link. Only paths on this site are followed. */
function nextPath(): string {
  const n = new URLSearchParams(window.location.search).get("next") ?? "";
  try { const u = new URL(n, window.location.origin); return n.startsWith("/") && u.origin === window.location.origin ? u.pathname + u.search : ""; } catch { return ""; }
}
/** A scanned FastBox label always wins: the person is in the middle of setting up their box. */
const goTo = (role?: Role) => hasLabel() ? "/setup" : nextPath() || (role === "streamer" ? "/setup" : "/dashboard");

const Shell = ({ children }: { children: React.ReactNode }) => (
  <SplitShell title={<>The Game Decides.<br />You Just Bet.</>} blurb="FastBet is a real-time console betting platform. Plug in the FastBox, watch any live game, and place your bet in one tap.">{children}</SplitShell>
);

function PasswordField({ id, label, value, onChange, fresh, children }: { id: string; label: string; value: string; onChange: (v: string) => void; fresh?: boolean; children?: React.ReactNode }) {
  const [show, setShow] = useState(false);
  return (
    <><div className="row between"><label htmlFor={id}>{label}</label>{children}</div>
      <div className="with-action"><input id={id} type={show ? "text" : "password"} required placeholder="Password" autoComplete={fresh ? "new-password" : "current-password"} value={value} onChange={(e) => onChange(e.target.value)} />
        <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}><Icon name={show ? "eyeoff" : "eye"} /></button></div></>
  );
}

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [expired, setExpired] = useState(false);
  const [query, setQuery] = useState("");
  useEffect(() => {
    if (getToken()) return router.replace(goTo());
    setExpired(window.location.search.includes("expired"));
    const n = nextPath();
    setQuery(n ? `?next=${encodeURIComponent(n)}` : "");
    setReady(true);
  }, [router]);
  if (!ready) return <div className="spinner page" aria-label="Loading" />;
  return <Shell>{mode === "login" ? <Login expired={expired} query={query} /> : <Signup query={query} />}</Shell>;
}

function Login({ expired, query }: { expired: boolean; query: string }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [error, setError] = useState(expired ? "Please sign in again." : "");
  const [busy, setBusy] = useState(false);
  const enter = (r: Signed) => { saveSession(r.token, r.email, remember); router.replace(goTo()); };
  const login = async () => {
    const r = await api<Signed & Ticket & { needs_code?: boolean }>("/api/login", { method: "POST", body: { email: email.trim(), password } });
    if (r.needs_code) setTicket(r); else enter(r);
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(""); setBusy(true);
    try { await login(); } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  if (ticket) return (
    <><h2>Enter your sign-in code</h2>
      <CodeForm masked={ticket.masked} action="Verify Code" onResend={login} onSubmit={async (code) => enter(await api<Signed>("/api/login/code", { method: "POST", body: { ticket: ticket.ticket, code } }))} />
      <p className="switch"><button className="link" onClick={() => setTicket(null)}>Back to log in</button></p></>
  );
  return (
    <>
      <h2>Log in to {BRAND}</h2>
      <p className="muted">Enter your details to continue.</p>
      <form onSubmit={submit}>
        <label htmlFor="email">Email address</label>
        <input id="email" type="email" required autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <PasswordField id="password" label="Password" value={password} onChange={setPassword}><Link className="link small-text" href="/forgot">Forgot password?</Link></PasswordField>
        <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />Remember me on this device</label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>{busy ? "Please wait…" : "Login"}</button>
      </form>
      <p className="switch">Don’t have an account? <Link href={`/signup${query}`}>Sign Up</Link></p>
    </>
  );
}

function Signup({ query }: { query: string }) {
  const router = useRouter();
  const [step, setStep] = useState<Step>("type");
  const [role, setRole] = useState<Role>(hasLabel() ? "streamer" : "bettor");
  const [f, setF] = useState({ first: "", last: "", email: "", password: "", confirm: "", username: "", bio: "", ref: "" });
  const [games, setGames] = useState<string[]>([]);
  const [ticket, setTicket] = useState<Ticket>({ ticket: "", masked: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [referrer, setReferrer] = useState("");
  const [account, setAccount] = useState("");           // the username the new account got, for the photo
  useEffect(() => { const ref = new URLSearchParams(window.location.search).get("ref") ?? ""; if (/^[0-9a-z]{8}$/i.test(ref)) setF((x) => ({ ...x, ref: ref.toUpperCase() })); }, []);
  const put = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const at = STEPS.findIndex((s) => s[0] === step);
  const run = async (job: () => Promise<void>) => { setError(""); setBusy(true); try { await job(); } catch (e) { setError((e as Error).message); } setBusy(false); };
  const sendCode = async () => setTicket(await api<Ticket>("/api/me/verify/start", { method: "POST" }));

  const info = () => run(async () => {
    const ref = f.ref.replace(/[\s-]/g, "");
    setReferrer(ref ? (await api<{ by: string }>(`/api/referral/${encodeURIComponent(ref)}`)).by : "");
    setStep("password");
  });
  const create = () => run(async () => {
    if (f.password.length < 8 || !/\d/.test(f.password) || !/[A-Za-z]/.test(f.password)) throw new Error("Use at least 8 characters, with numbers and letters.");
    if (f.password !== f.confirm) throw new Error("The two passwords do not match.");
    const r = await api<Signed>("/api/signup", { method: "POST", body: { email: f.email.trim(), password: f.password, name: `${f.first.trim()} ${f.last.trim()}`.trim(), role, ref: f.ref.trim() || undefined } });
    saveSession(r.token, r.email, true);
    // The account exists from here on, so nothing below may send the person back to this step.
    const me = await api<Me>("/api/me").catch(() => null);
    setAccount(me?.username ?? "");
    setF((x) => ({ ...x, username: me?.username ?? "", password: "", confirm: "" }));
    if (me?.mail_ready) try { await sendCode(); setStep("verify"); return; } catch { /* the address can be confirmed later in Settings */ }
    setStep("profile");
  });
  const profile = () => run(async () => {
    await api("/api/me", { method: "PUT", body: { bio: f.bio.trim(), ...(f.username.trim() ? { username: f.username.trim() } : {}) } });
    if (games.length) await api("/api/me/prefs", { method: "PUT", body: { [role === "streamer" ? "interests" : "watch"]: games } });
    setStep("done");
  });
  const form = (go: () => void) => (e: React.FormEvent) => { e.preventDefault(); go(); };

  if (step === "done") return (
    <div className="center"><Seal tone="ok" /><h2>Congratulations</h2><p className="muted">You’re all set. {role === "streamer" || hasLabel() ? "Next, connect your FastBox." : "Click the button below to go to your FastBet dashboard."}</p>
      <button className="btn primary block" onClick={() => router.replace(goTo(role))}>{goTo(role) === "/setup" ? "Set Up FastBox" : "Go To Dashboard"}</button>
      {goTo(role) === "/setup" && <button className="link" onClick={() => router.replace("/dashboard")}>I’ll do it later</button>}</div>
  );
  return (
    <>
      <ol className="sign-steps" aria-label="Sign-up steps">{STEPS.map(([k, label], i) => <li key={k} className={i < at ? "done" : i === at ? "now" : ""} aria-current={i === at ? "step" : undefined}><i>{i < at ? "✓" : i + 1}</i><span>{label}</span></li>)}</ol>
      {step === "type" && <form onSubmit={form(() => setStep("info"))}><h2>How will you use FastBet?</h2><p className="muted">Choose your account type to get started.</p>
        <Choice name="Account type" value={role} onChange={setRole} options={[{ value: "bettor", title: "Bettor", hint: "Watch live games and place bets in one tap" }, { value: "streamer", title: "Streamer", hint: "Host games and let your audience bet live" }]} />
        <button className="btn primary block">Continue as {role === "bettor" ? "Bettor" : "Streamer"}</button></form>}
      {step === "info" && <form onSubmit={form(info)}><h2>Create your account</h2><p className="muted">Fill in your details to get started.</p>
        <div className="two-fields"><div><label htmlFor="first">First Name</label><input id="first" required maxLength={29} autoComplete="given-name" value={f.first} onChange={put("first")} /></div>
          <div><label htmlFor="last">Last Name</label><input id="last" required maxLength={29} autoComplete="family-name" value={f.last} onChange={put("last")} /></div></div>
        <label htmlFor="email">Email Address</label><input id="email" type="email" required autoComplete="email" placeholder="you@example.com" value={f.email} onChange={put("email")} />
        <label htmlFor="ref">Referral Code (Optional)</label><input id="ref" maxLength={12} autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="Enter referral code" value={f.ref} onChange={put("ref")} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>Continue</button><p className="switch"><button type="button" className="link" onClick={() => { setError(""); setStep("type"); }}>Back</button></p></form>}
      {step === "password" && <form onSubmit={form(create)}><h2>Set password</h2><p className="muted">Password must be 8+ characters, and must contain numbers and letters.</p>
        {referrer && <p className="notice small-text">You were invited by @{referrer}.</p>}
        <PasswordField id="password" label="Enter Password" fresh value={f.password} onChange={(password) => setF({ ...f, password })} />
        <PasswordField id="confirm" label="Confirm Password" fresh value={f.confirm} onChange={(confirm) => setF({ ...f, confirm })} />
        <p className="muted small-text agree">By creating an account you agree to the <Link className="link" href="/legal/terms" target="_blank">Terms of Service</Link> and <Link className="link" href="/legal/privacy" target="_blank">Privacy Policy</Link>.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>{busy ? "Please wait…" : "Create Account"}</button><p className="switch"><button type="button" className="link" disabled={busy} onClick={() => { setError(""); setStep("info"); }}>Back</button></p></form>}
      {step === "verify" && <><h2>Verify your email</h2><CodeForm masked={ticket.masked} action="Verify Email" onResend={sendCode} onSubmit={async (code) => { await api("/api/me/verify/confirm", { method: "POST", body: { ticket: ticket.ticket, code } }); setStep("profile"); }} />
        <p className="switch"><button className="link" onClick={() => setStep("profile")}>Do this later</button></p></>}
      {step === "profile" && <form onSubmit={form(profile)}><h2>Set up your profile</h2><p className="muted">All fields are optional. You can always update this later.</p>
        {account && <PhotoPicker username={account} />}
        <label htmlFor="username">Username</label><input id="username" maxLength={20} autoCapitalize="none" value={f.username} onChange={put("username")} />
        {role === "streamer" && <><label htmlFor="bio">Bio / Tagline (Optional)</label><textarea id="bio" rows={3} maxLength={240} value={f.bio} onChange={put("bio")} /></>}
        <p className="field-name">{role === "streamer" ? "Games You Stream" : "Interests"} (Optional)</p><GameTags value={games} onChange={setGames} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>Complete Profile</button><p className="switch"><button type="button" className="link" disabled={busy} onClick={() => setStep("done")}>Skip for now</button></p></form>}
      {(step === "type" || step === "info") && <p className="switch">Already have an account? <Link href={`/login${query}`}>Log In</Link></p>}
    </>
  );
}
