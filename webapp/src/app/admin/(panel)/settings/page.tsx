"use client";
import { useEffect, useState } from "react";
import { aapi, ago, dateTimeOf } from "@/lib/adminApi";
import { Avatar, ErrorLine, PageHead, Tabs, Toggle, useAdminData, useToast } from "@/components/admin/ui";
import { useMe } from "@/components/admin/Shell";

type Tab = "profile" | "security" | "notifications";
type Sess = { two_factor: boolean; items: { id: string; agent: string; ip: string; created: number; last_seen: number; this_device: boolean }[] };

export default function Settings() {
  const [tab, setTab] = useState<Tab>("profile");
  return (
    <>
      <PageHead title="Settings" sub="Your profile, security and alerts." tabs={<Tabs value={tab} onChange={setTab} items={[{ id: "profile", label: "Profile" }, { id: "security", label: "Security" }, { id: "notifications", label: "Notifications" }]} />} />
      {tab === "profile" && <Profile />}{tab === "security" && <Security />}{tab === "notifications" && <Notifications />}
    </>
  );
}

function Profile() {
  const { me, refresh } = useMe();
  const toast = useToast();
  const [name, setName] = useState(me.name);
  const [busy, setBusy] = useState(false);
  return (
    <form className="ad-form" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true);
      try { await aapi("/api/admin/me", { method: "PUT", body: { name } }); refresh(); toast("Profile saved"); } catch (er) { toast((er as Error).message, true); } finally { setBusy(false); }
    }}>
      <div className="ad-bigavatar"><Avatar name={me.name} size={96} /></div>
      <label>Full Name<input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} /></label>
      <label>Email<input value={me.email} readOnly aria-readonly="true" /></label>
      <label>Role<input value={me.role[0].toUpperCase() + me.role.slice(1)} readOnly aria-readonly="true" /></label>
      <p className="fine">Your email and role are set by a super admin.</p>
      <button type="submit" className="ad-btn red" disabled={busy || !name.trim()}>Save Changes</button>
    </form>
  );
}

function Security() {
  const toast = useToast();
  const { data, error, reload } = useAdminData<Sess>("/api/admin/me/sessions");
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [show, setShow] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const mismatch = again.length > 0 && again !== next;
  const run = async (fn: () => Promise<unknown>, done: string) => { try { await fn(); toast(done); reload(); } catch (e) { toast((e as Error).message, true); } };
  return (
    <div className="ad-stack">
      <form className="ad-form" onSubmit={async (e) => {
        e.preventDefault(); setMsg(null); setBusy(true);
        try { await aapi("/api/admin/me/password", { method: "POST", body: { current: cur, new: next } }); setCur(""); setNext(""); setAgain(""); toast("Password changed. Your other sessions were signed out."); reload(); }
        catch (er) { setMsg((er as Error).message); } finally { setBusy(false); }
      }}>
        <h2>Change Password</h2>
        <label>Current password<input type={show ? "text" : "password"} value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></label>
        <label>New password<input type={show ? "text" : "password"} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" minLength={12} /></label>
        <label>Confirm new password<input type={show ? "text" : "password"} value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" aria-invalid={mismatch} /></label>
        <label className="check"><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} /> Show passwords</label>
        <p className="fine">At least 12 characters. Changing it signs out every other session.</p>
        <ErrorLine error={mismatch ? "The two passwords do not match." : msg} />
        <button type="submit" className="ad-btn red" disabled={busy || !cur || next.length < 12 || mismatch || !again}>Update Password</button>
      </form>
      <section className="ad-form">
        <h2>Two-Factor Authentication</h2>
        <div className="ad-rowline"><div><strong>Required for all Admins</strong><small>A 6-digit code from your authenticator app, every time you sign in.</small></div><Toggle on={data?.two_factor ?? true} onChange={() => toast("Two-factor sign-in is required for every admin and cannot be switched off.", true)} label="Two-factor authentication" /></div>
      </section>
      <section className="ad-form">
        <h2>Active Sessions</h2>
        <ErrorLine error={error} />
        {data?.items.map((s) => (
          <div className="ad-rowline" key={s.id}>
            <div><strong>{s.this_device ? "This Device" : "Another device"}</strong><small>{s.agent.slice(0, 70) || "Unknown browser"} · {s.ip} · active {ago(s.last_seen)} · signed in {dateTimeOf(s.created)}</small></div>
            {!s.this_device && <button type="button" className="ad-link red" onClick={() => run(() => aapi(`/api/admin/me/sessions/${s.id}/revoke`, { method: "POST" }), "Session signed out")}>Logout</button>}
          </div>
        ))}
        <button type="button" className="ad-btn outline" onClick={() => run(() => aapi("/api/admin/me/sessions/revoke-others", { method: "POST" }), "Other sessions signed out")}>Logout of All Other Sessions</button>
      </section>
    </div>
  );
}

const ALERTS: [string, string][] = [["withdrawals", "New Withdrawal Requests"], ["flagged", "Flagged Accounts"], ["support", "New Support Tickets"], ["kyc", "KYC Submissions"], ["disputes", "Settlement Disputes"], ["devices", "Device Disconnections"]];

function Notifications() {
  const { me, refresh } = useMe();
  const toast = useToast();
  const [prefs, setPrefs] = useState<Record<string, boolean>>({});
  useEffect(() => setPrefs(me.notif_prefs), [me.notif_prefs]);
  const on = (k: string) => prefs[k] ?? (k !== "email");
  const set = async (k: string, v: boolean) => {
    setPrefs((p) => ({ ...p, [k]: v }));
    try { await aapi("/api/admin/me/notifications", { method: "PUT", body: { [k]: v } }); refresh(); } catch (e) { setPrefs((p) => ({ ...p, [k]: !v })); toast((e as Error).message, true); }
  };
  return (
    <div className="ad-stack">
      <section className="ad-form">
        <h2>Alerts</h2>
        {ALERTS.map(([k, label]) => <div className="ad-rowline" key={k}><div><strong>{label}</strong></div><Toggle on={on(k)} onChange={(v) => set(k, v)} label={label} /></div>)}
      </section>
      <section className="ad-form">
        <h2>Delivery</h2>
        <div className="ad-rowline"><div><strong>In-app</strong><small>Shown on the bell and the menu badges.</small></div><Toggle on={on("in_app")} onChange={(v) => set("in_app", v)} label="In-app" /></div>
        <div className="ad-rowline"><div><strong>Email</strong><small>Your choice is saved. Emailing these alerts is not switched on yet, so only in-app alerts arrive.</small></div><Toggle on={on("email")} onChange={(v) => set("email", v)} label="Email" /></div>
      </section>
    </div>
  );
}
