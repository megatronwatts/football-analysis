"use client";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { aapi, ago, naira } from "@/lib/adminApi";
import { Empty, ErrorLine, Modal, PageHead, Person, Pill, Tabs, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";

type Tab = "withdrawals" | "deposits" | "disputes";
type W = { id: string; user_id: string; name: string; handle: string; amount_kobo: number; bank_name: string; account_last4: string; account_name: string; created: number; status: string; reason: string; kyc: string };
type D = { id: string; reference: string; provider: string; name: string; handle: string; amount_kobo: number; status: string; created: number };
type Disp = { id: string; kind: string; ref_type: string; name: string; handle: string; claim: string; amount_kobo: number; status: string; resolution: string; created: number };
type Health = { ok: boolean; problems: string[]; house_kobo: number; escrow_kobo: number; withdrawal_hold_kobo: number; audit: { ok: boolean; rows: number } };
const REASONS = ["Suspicious betting activity", "Failed verification", "Invalid bank details", "Policy violation", "Other"];

function Inner() {
  const router = useRouter();
  const params = useSearchParams();
  const tab = (["withdrawals", "deposits", "disputes"].includes(params.get("tab") ?? "") ? params.get("tab") : "withdrawals") as Tab;
  const { me } = useMe();
  const moneyRole = can(me.role, "finance", "compliance");
  return (
    <>
      <PageHead title="Financial Operations" sub="Withdrawals, deposit reconciliation, and disputes"
        tabs={<Tabs<Tab> value={tab} onChange={(t) => router.replace(`/admin/financial?tab=${t}`)} items={[
          { id: "withdrawals", label: "Withdrawals", badge: me.badges.withdrawals }, { id: "deposits", label: "Deposits" }, { id: "disputes", label: "Disputes", badge: me.badges.disputes }]} />} />
      {moneyRole && <LedgerHealth />}
      {tab === "withdrawals" && (moneyRole ? <Withdrawals /> : <Empty>Your role cannot see withdrawals.</Empty>)}
      {tab === "deposits" && (moneyRole ? <Deposits /> : <Empty>Your role cannot see deposits.</Empty>)}
      {tab === "disputes" && <Disputes />}
    </>
  );
}

function LedgerHealth() {
  const { data } = useAdminData<Health>("/api/admin/ledger/health");
  if (!data) return null;
  return (
    <p className={`ad-strip ${data.ok && data.audit.ok ? "ok" : "bad"}`} role="status">
      {data.ok && data.audit.ok ? "Books balance and the audit log is intact." : `Check the books: ${[...data.problems, data.audit.ok ? "" : "audit log chain is broken"].filter(Boolean).join("; ")}`}
      {" "}<span>In escrow {naira(data.escrow_kobo)} · held for withdrawals {naira(data.withdrawal_hold_kobo)}</span>
    </p>
  );
}

function Withdrawals() {
  const { data, error, reload } = useAdminData<{ items: W[] }>("/api/admin/withdrawals");
  const status = useAdminData<{ sandbox: boolean }>("/api/cash/status");
  const { me } = useMe();
  const [rejecting, setRejecting] = useState<W | null>(null);
  const [approving, setApproving] = useState<W | null>(null);
  const { act, busy } = useAct(reload);
  const mayWrite = can(me.role, "finance");
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Bettor</th><th>Amount</th><th>Bank Account</th><th>Requested</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>{data?.items.map((w) => (
          <tr key={w.id}>
            <td><Person name={w.name} handle={w.handle} /></td><td>{naira(w.amount_kobo)}</td><td>{w.bank_name} · {w.account_last4}</td><td>{ago(w.created)}</td>
            <td><Pill>{w.status}</Pill>{w.status === "rejected" && w.reason && <small className="reason">{w.reason}</small>}</td>
            <td className="acts">
              {w.status === "pending" && mayWrite && <><button type="button" className="ad-link dark" onClick={() => setApproving(w)}>Approve</button><button type="button" className="ad-link red" onClick={() => setRejecting(w)}>Reject</button></>}
              {w.status === "processing" && status.data?.sandbox && mayWrite && <>
                <button type="button" className="ad-link dark" disabled={busy} onClick={() => act(() => aapi(`/api/admin/sandbox/withdrawals/${w.id}/complete`, { method: "POST", body: {} }), "Sandbox bank paid it")}>Sandbox: paid</button>
                <button type="button" className="ad-link red" disabled={busy} onClick={() => act(() => aapi(`/api/admin/sandbox/withdrawals/${w.id}/complete`, { method: "POST", body: { fail: true } }), "Sandbox bank failed it: refunded")}>Fail</button></>}
              {w.status === "pending" && !mayWrite && <span className="muted">Finance only</span>}
            </td>
          </tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No withdrawals yet.</Empty>}</div>
      {approving && (
        <Modal title="Approve Withdrawal" onClose={() => setApproving(null)}>
          <p className="lead">Pay <strong>{naira(approving.amount_kobo)}</strong> to <strong>{approving.account_name}</strong>, {approving.bank_name} ····{approving.account_last4}?</p>
          <p className="fine">This asks the payment provider to send the money. It cannot be taken back from here. ID check: {approving.kyc}.</p>
          <footer><button type="button" className="ad-btn outline" onClick={() => setApproving(null)}>Cancel</button>
            <button type="button" className="ad-btn red" disabled={busy} onClick={async () => { if (await act(() => aapi(`/api/admin/withdrawals/${approving.id}/approve`, { method: "POST" }), "Approved: payout started")) setApproving(null); }}>Yes, Approve</button></footer>
        </Modal>)}
      {rejecting && <RejectModal w={rejecting} onClose={() => setRejecting(null)} done={reload} />}
    </>
  );
}

function RejectModal({ w, onClose, done }: { w: W; onClose: () => void; done: () => void }) {
  const [reason, setReason] = useState("");
  const [other, setOther] = useState("");
  const { act, busy } = useAct(done);
  const ready = reason && (reason !== "Other" || other.trim().length > 2);
  return (
    <Modal title="Reject Withdrawal" onClose={onClose}>
      <p className="lead"><strong>Please let us know why you are rejecting this request.</strong></p>
      <div className="ad-radios" role="radiogroup" aria-label="Reason">
        {REASONS.map((r) => (
          <label key={r}><input type="radio" name="reason" checked={reason === r} onChange={() => setReason(r)} /><i /> {r}</label>
        ))}
      </div>
      <div className="ad-areawrap"><textarea className="ad-area" value={other} maxLength={100} disabled={reason !== "Other"} onChange={(e) => setOther(e.target.value)} placeholder="Enter reason…" aria-label="Other reason" /><span>{other.length}/100</span></div>
      <p className="fine">Once you select &ldquo;Yes&rdquo;, the request is rejected and {naira(w.amount_kobo)} goes back to the user&rsquo;s wallet. They are told the reason.</p>
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={!ready || busy} onClick={async () => { if (await act(() => aapi(`/api/admin/withdrawals/${w.id}/reject`, { method: "POST", body: { reason, other } }), "Withdrawal rejected")) onClose(); }}>Yes, Reject</button></footer>
    </Modal>
  );
}

function Deposits() {
  const { data, error, reload } = useAdminData<{ items: D[] }>("/api/admin/deposits");
  const { me } = useMe();
  const { act, busy } = useAct(reload);
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Reference</th><th>Bettor</th><th>Amount Claimed</th><th>Transfer Detected</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((d) => (
          <tr key={d.id}>
            <td className="mono">{d.reference.slice(0, 18)}</td><td><Person name={d.name} handle={d.handle} /></td><td>{naira(d.amount_kobo)}</td>
            <td>{d.status === "succeeded" ? naira(d.amount_kobo) : "–"}</td><td><Pill>{d.status}</Pill></td>
            <td>{can(me.role, "finance") && d.status !== "succeeded" ? <button type="button" className="ad-link red" disabled={busy} onClick={() => act(() => aapi(`/api/admin/deposits/${d.id}/flag`, { method: "POST" }), "Account flagged for compliance")}>Flag</button> : <span className="muted">{d.status === "succeeded" ? "Matched" : ""}</span>}</td>
          </tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No deposits yet.</Empty>}</div>
    </>
  );
}

function Disputes() {
  const { data, error, reload } = useAdminData<{ items: Disp[] }>("/api/admin/disputes");
  const [open, setOpen] = useState<Disp | null>(null);
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>User</th><th>Type</th><th>Amount</th><th>Status</th><th>Raised</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((d) => (
          <tr key={d.id}>
            <td><Person name={d.name} handle={d.handle} /></td><td>{d.kind === "bet_settlement" ? "Bet settlement" : "Payment"}</td><td>{d.amount_kobo ? naira(d.amount_kobo) : "–"}</td>
            <td><Pill>{d.status}</Pill></td><td>{ago(d.created)}</td>
            <td>{d.status === "pending" ? <button type="button" className="ad-link dark" onClick={() => setOpen(d)}>Resolve</button> : <span className="muted">{d.resolution}</span>}</td>
          </tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No disputes. They appear here when a bettor questions a payment or a settlement.</Empty>}</div>
      {open && <ResolveModal d={open} onClose={() => setOpen(null)} done={reload} />}
    </>
  );
}

function ResolveModal({ d, onClose, done }: { d: Disp; onClose: () => void; done: () => void }) {
  const { me } = useMe();
  const [action, setAction] = useState("");
  const [note, setNote] = useState("");
  const { act, busy } = useAct(done);
  const canRefund = can(me.role, "finance");
  return (
    <Modal title="Resolve Dispute" onClose={onClose}>
      <p className="lead">{d.claim || "No details were given."}</p>
      <div className="ad-radios" role="radiogroup" aria-label="Resolution">
        <label><input type="radio" name="res" checked={action === "uphold"} onChange={() => setAction("uphold")} /><i /> {d.kind === "bet_settlement" ? "Uphold the settlement, no change" : "Confirm payment was sent, no refund"}</label>
        <label className={canRefund && d.amount_kobo > 0 ? "" : "off"}><input type="radio" name="res" disabled={!canRefund || d.amount_kobo <= 0} checked={action === "refund"} onChange={() => setAction("refund")} /><i /> Refund {d.amount_kobo ? naira(d.amount_kobo) : ""} to their wallet{!canRefund ? " (finance only)" : ""}</label>
        <label><input type="radio" name="res" checked={action === "escalate"} onChange={() => setAction("escalate")} /><i /> Escalate to compliance</label>
      </div>
      <div className="ad-areawrap"><textarea className="ad-area" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Add a note for the audit trail…" aria-label="Note" /><span>{note.length}/200</span></div>
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={!action || busy || (action === "refund" && !note.trim())} onClick={async () => { if (await act(() => aapi(`/api/admin/disputes/${d.id}/resolve`, { method: "POST", body: { action, note } }), "Dispute resolved")) onClose(); }}>Submit Resolution</button></footer>
    </Modal>
  );
}

export default function FinancialPage() {
  return <Suspense fallback={<p className="ad-empty">Loading…</p>}><Inner /></Suspense>;
}
