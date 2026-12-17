"use client";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { aapi, ago, dateOf, dateTimeOf, naira } from "@/lib/adminApi";
import { Empty, ErrorLine, Modal, PageHead, Person, Pill, Tabs, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";

type Tab = "flags" | "limits" | "kyc" | "audit";
type Flag = { id: string; user_id: string; name: string; handle: string; reason: string; source: string; status: string; created: number; resolution: string };
type Lim = { user_id: string; name: string; handle: string; pending: Record<string, number>; effective: number; current: { daily_deposit_kobo: number; weekly_deposit_kobo: number; daily_stake_kobo: number | null } };
type Kyc = { user_id: string; name: string; handle: string; full_name: string; id_type: string; id_last4: string; dob: string | null; status: string; submitted: number; note: string };
type Audit = { total: number; chain: { ok: boolean; rows: number; broken_at: number | null } | null; items: { seq: number; id: string; ts: number; admin_email: string; action: string; target_type: string; target_id: string; detail: Record<string, unknown>; ip: string }[] };

function Inner() {
  const router = useRouter();
  const params = useSearchParams();
  const { me } = useMe();
  const t = params.get("tab");
  const tab = (["flags", "limits", "kyc", "audit"].includes(t ?? "") ? t : "flags") as Tab;
  return (
    <>
      <PageHead title="Compliance & RG" sub="Flagged accounts, limit requests, ID checks and the audit log."
        tabs={<Tabs<Tab> value={tab} onChange={(v) => router.replace(`/admin/compliance?tab=${v}`)} items={[
          { id: "flags", label: "Flagged Accounts", badge: me.badges.flags }, { id: "limits", label: "Limit Requests" }, { id: "kyc", label: "KYC Queue", badge: me.badges.kyc }, { id: "audit", label: "Audit Log" }]} />} />
      {tab === "flags" && <Flags />}{tab === "limits" && <Limits />}{tab === "kyc" && <KycQueue />}{tab === "audit" && <AuditLog />}
    </>
  );
}

function Flags() {
  const { data, error, reload } = useAdminData<{ items: Flag[] }>("/api/admin/compliance/flags?status=all");
  const [open, setOpen] = useState<Flag | null>(null);
  const { me } = useMe();
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>User</th><th>Reason</th><th>Flagged</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((f) => (
          <tr key={f.id}><td><Person name={f.name} handle={f.handle} /></td><td className="wrap">{f.reason}</td><td>{ago(f.created)}</td><td><Pill>{f.status}</Pill></td>
            <td>{f.status === "pending" ? (can(me.role, "compliance") ? <button type="button" className="ad-link dark" onClick={() => setOpen(f)}>Review</button> : <span className="muted">Compliance only</span>) : <span className="muted">{f.resolution.split(":")[0]}</span>}</td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No flagged accounts.</Empty>}</div>
      {open && <FlagModal f={open} onClose={() => setOpen(null)} done={reload} />}
    </>
  );
}

function FlagModal({ f, onClose, done }: { f: Flag; onClose: () => void; done: () => void }) {
  const [action, setAction] = useState("");
  const [note, setNote] = useState("");
  const { act, busy } = useAct(done);
  return (
    <Modal title="Review Flagged Account" onClose={onClose}>
      <p className="lead"><strong>@{f.handle}</strong>: {f.reason}</p>
      <div className="ad-radios" role="radiogroup" aria-label="Decision">
        <label><input type="radio" name="d" checked={action === "dismiss"} onChange={() => setAction("dismiss")} /><i /> Dismiss, nothing wrong</label>
        <label><input type="radio" name="d" checked={action === "limit"} onChange={() => setAction("limit")} /><i /> Lower their daily deposit limit to ₦10,000</label>
        <label><input type="radio" name="d" checked={action === "suspend"} onChange={() => setAction("suspend")} /><i /> Suspend the account</label>
      </div>
      <div className="ad-areawrap"><textarea className="ad-area" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Note for the audit trail" aria-label="Note" /><span>{note.length}/200</span></div>
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={!action || !note.trim() || busy} onClick={async () => { if (await act(() => aapi(`/api/admin/compliance/flags/${f.id}/resolve`, { method: "POST", body: { action, note, daily_deposit_kobo: 1_000_000 } }), "Decision saved")) onClose(); }}>Submit</button></footer>
    </Modal>
  );
}

function Limits() {
  const { data, error, reload } = useAdminData<{ items: Lim[] }>("/api/admin/compliance/limits");
  const { act, busy } = useAct(reload);
  const { me } = useMe();
  return (
    <>
      <ErrorLine error={error} />
      <p className="ad-foot top">Lowering a limit is instant. A request to raise one waits 24 hours; compliance can approve it sooner or refuse it.</p>
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>User</th><th>Now</th><th>Asked for</th><th>Applies</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((l) => (
          <tr key={l.user_id}><td><Person name={l.name} handle={l.handle} /></td><td>{naira(l.current.daily_deposit_kobo)} / day</td>
            <td>{Object.entries(l.pending).map(([k, v]) => `${k.replace(/_kobo|_/g, " ").trim()} ${naira(v)}`).join(", ")}</td><td>{dateTimeOf(l.effective)}</td>
            <td className="acts">{can(me.role, "compliance") ? <>
              <button type="button" className="ad-link dark" disabled={busy} onClick={() => act(() => aapi(`/api/admin/compliance/limits/${l.user_id}/decide`, { method: "POST", body: { action: "approve" } }), "Limit raised")}>Approve</button>
              <button type="button" className="ad-link red" disabled={busy} onClick={() => act(() => aapi(`/api/admin/compliance/limits/${l.user_id}/decide`, { method: "POST", body: { action: "deny" } }), "Request refused")}>Refuse</button></> : <span className="muted">Compliance only</span>}</td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No limit requests waiting.</Empty>}</div>
    </>
  );
}

function KycQueue() {
  const { data, error, reload } = useAdminData<{ items: Kyc[] }>("/api/admin/compliance/kyc?status=all");
  const [open, setOpen] = useState<Kyc | null>(null);
  const { me } = useMe();
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>User</th><th>Name on ID</th><th>ID</th><th>Born</th><th>Submitted</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((k) => (
          <tr key={k.user_id}><td><Person name={k.name} handle={k.handle} /></td><td>{k.full_name}</td><td>{k.id_type.toUpperCase()} ····{k.id_last4}</td><td>{k.dob ?? "–"}</td><td>{dateOf(k.submitted)}</td><td><Pill>{k.status}</Pill></td>
            <td>{k.status === "submitted" ? (can(me.role, "compliance") ? <button type="button" className="ad-link dark" onClick={() => setOpen(k)}>Review</button> : <span className="muted">Compliance only</span>) : <span className="muted">{k.note}</span>}</td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>Nobody has submitted ID yet.</Empty>}</div>
      <p className="ad-foot">This panel records who checked what. It does not verify IDs against NIN or BVN by itself: that needs a verification provider.</p>
      {open && <KycModal k={open} onClose={() => setOpen(null)} done={reload} />}
    </>
  );
}

function KycModal({ k, onClose, done }: { k: Kyc; onClose: () => void; done: () => void }) {
  const [note, setNote] = useState("");
  const { act, busy } = useAct(done);
  const send = async (action: string) => { if (await act(() => aapi(`/api/admin/compliance/kyc/${k.user_id}/decide`, { method: "POST", body: { action, note } }), action === "approve" ? "ID verified" : "ID rejected")) onClose(); };
  return (
    <Modal title="Review ID Check" onClose={onClose}>
      <dl className="ad-dl"><dt>Name on ID</dt><dd>{k.full_name}</dd><dt>Account</dt><dd>@{k.handle}</dd><dt>ID</dt><dd>{k.id_type.toUpperCase()} ending {k.id_last4}</dd><dt>Date of birth</dt><dd>{k.dob ?? "–"}</dd></dl>
      <div className="ad-areawrap"><textarea className="ad-area" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Note (required to reject; the user sees it)" aria-label="Note" /><span>{note.length}/200</span></div>
      <footer><button type="button" className="ad-btn outline" disabled={busy || !note.trim()} onClick={() => send("reject")}>Reject</button><button type="button" className="ad-btn red" disabled={busy} onClick={() => send("approve")}>Approve</button></footer>
    </Modal>
  );
}

function AuditLog() {
  const { data, error } = useAdminData<Audit>("/api/admin/audit?limit=100");
  return (
    <>
      <ErrorLine error={error} />
      {data?.chain && <p className={`ad-strip ${data.chain.ok ? "ok" : "bad"}`} role="status">{data.chain.ok ? `Audit chain intact (${data.chain.rows} entries).` : `Audit chain broken at entry ${data.chain.broken_at}. Someone changed or removed a row.`}</p>}
      <div className="ad-tablewrap"><table className="ad-table small">
        <thead><tr><th>#</th><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
        <tbody>{data?.items.map((a) => (
          <tr key={a.id}><td>{a.seq}</td><td>{dateTimeOf(a.ts)}</td><td>{a.admin_email || "system"}</td><td>{a.action.replace(/_/g, " ")}</td><td className="mono">{a.target_type} {a.target_id.slice(0, 12)}</td><td className="wrap mono">{JSON.stringify(a.detail)}</td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>Nothing logged yet.</Empty>}</div>
    </>
  );
}

export default function CompliancePage() {
  return <Suspense fallback={<p className="ad-empty">Loading…</p>}><Inner /></Suspense>;
}
