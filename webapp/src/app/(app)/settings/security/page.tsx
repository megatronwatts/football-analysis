"use client";

import { useEffect, useState } from "react";
import { CodeForm } from "@/components/CodeStep";
import { Icon } from "@/components/Icon";
import { Modal } from "@/components/Modal";
import { PasswordDialog } from "@/components/PasswordDialog";
import { Switch } from "@/components/Switch";
import { api, replaceToken } from "@/lib/api";
import { ago } from "@/lib/format";
import type { Me, Prefs } from "@/lib/types";

interface Row { id: string; agent: string; last_seen: number; current: boolean }

export default function Security() {
  const [dialog, setDialog] = useState<"" | "password" | "code">("");
  const [me, setMe] = useState<Me | null>(null);
  const [on, setOn] = useState(false);
  const [ticket, setTicket] = useState({ ticket: "", masked: "" });
  const [rows, setRows] = useState<Row[] | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const fail = (e: unknown) => setMsg((e as Error).message);
  const load = () => api<{ items: Row[] }>("/api/me/sessions").then((r) => setRows(r.items)).catch(fail);
  useEffect(() => {
    api<Me>("/api/me").then(setMe).catch(fail);
    api<Prefs>("/api/me/prefs").then((p) => setOn(p.email_2fa)).catch(fail);
    load();
  }, []);

  const turn = async (v: boolean) => { await api("/api/me/two-factor", { method: "PUT", body: { on: v } }); setOn(v); setMsg(v ? "Email codes are on." : "Email codes are off."); };
  const sendCode = async () => setTicket(await api("/api/me/verify/start", { method: "POST" }));
  const flip = async (v: boolean) => {
    setMsg("");
    try { if (v && !me?.email_verified) { await sendCode(); setDialog("code"); } else await turn(v); } catch (e) { fail(e); }
  };
  const others = async () => {
    setBusy(true); setMsg("");
    try {
      const r = await api<{ token: string }>("/api/me/logout-others", { method: "POST" });
      replaceToken(r.token);                 // this device stays signed in with the new token
      setMsg("Every other device has been signed out."); load();
    } catch (e) { fail(e); }
    setBusy(false);
  };
  const end = async (id: string) => { try { await api(`/api/me/sessions/${id}`, { method: "DELETE" }); load(); } catch (e) { fail(e); } };

  return (
    <>
      <h1>Security</h1>
      {msg && <p role="status" className="muted">{msg}</p>}
      <section className="card">
        <h2>Two-Factor Authentication</h2>
        <Switch label="Email Verification" hint={me && !me.mail_ready ? "Not available: this server cannot send email yet." : "Get a code by email each time you sign in."} checked={on} disabled={!me || (!me.mail_ready && !on)} onChange={flip} />
      </section>
      <section className="card">
        <div className="detail-row"><span><b>Password</b><small className="muted block-line">Changing it signs out your other devices.</small></span><button className="btn small" onClick={() => setDialog("password")}>Change</button></div>
      </section>
      <section className="card">
        <h2>Active Sessions</h2>
        {rows === null ? <div className="spinner" aria-label="Loading" /> : rows.map((r) => (
          <div key={r.id} className="detail-row"><span className="row"><Icon name="device" /><span><b>{r.agent}</b><small className="muted block-line">{r.current ? "Active now" : `Last active ${ago(r.last_seen)}`}</small></span></span>
            {r.current ? <span className="pill ok">This Device</span> : <button className="btn small" onClick={() => end(r.id)}>Log out</button>}</div>
        ))}
        {rows?.length === 0 && <p className="muted">Devices are listed from their next sign-in.</p>}
        <button className="btn block" onClick={others} disabled={busy}>Logout of All Other Sessions</button>
      </section>
      {dialog === "password" && <PasswordDialog onClose={() => setDialog("")} />}
      {dialog === "code" && <Modal title="Confirm Email Address" onClose={() => setDialog("")}><CodeForm masked={ticket.masked} action="Verify Email Address" onResend={sendCode}
        onSubmit={async (code) => { await api("/api/me/verify/confirm", { method: "POST", body: { ticket: ticket.ticket, code } }); setMe((m) => m && { ...m, email_verified: true }); await turn(true); setDialog(""); }} /></Modal>}
    </>
  );
}
