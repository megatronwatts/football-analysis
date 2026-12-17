"use client";
import Link from "next/link";
import { useState } from "react";
import { aapi, ago, coinsShort, nairaShort } from "@/lib/adminApi";
import { Avatar, ErrorLine, Icon, Modal, PageHead, useAct, useAdminData } from "@/components/admin/ui";
import { useMe } from "@/components/admin/Shell";

type Dash = {
  total_users: number; users_change_pct: number | null; new_users_30d: number;
  wagered_today: { NGN: number; PLAY: number }; wagered_change_pct: number | null; unit: "NGN" | "PLAY";
  pending_withdrawals: number; oldest_withdrawal: number | null; flagged_accounts: number;
  activity: { label: string; value: number }[];
  disputes: { id: string; bettor: string; ref: string; kind: string }[];
  needs_review: { withdrawals: number; flagged: number; kyc: number; support: number };
  recent: { id: string; admin: string; action: string; target: string; ts: number }[];
  tickets: { resolved: number; total: number; pct: number };
  live_now: { streams: number; bettors: number };
};

const ACTION_LABEL: Record<string, string> = {
  withdrawal_approved: "Approved", withdrawal_rejected: "Rejected", bet_voided: "Voided", dispute_refund: "Refunded", dispute_uphold: "Upheld",
  dispute_escalate: "Escalated", kyc_verified: "Verified", kyc_rejected: "Rejected", user_suspended: "Suspended", user_restored: "Restored",
  flag_dismiss: "Dismissed", flag_suspend: "Suspended", flag_limit: "Limited", password_changed: "Updated", device_unpaired: "Unpaired",
};
const ACTION_TEXT: Record<string, string> = {
  withdrawal_approved: "Approved a withdrawal", withdrawal_rejected: "Rejected a withdrawal", bet_voided: "Voided a bet", dispute_refund: "Refunded a dispute",
  dispute_uphold: "Upheld a dispute", dispute_escalate: "Escalated a dispute", kyc_verified: "Verified an ID", kyc_rejected: "Rejected an ID",
  user_suspended: "Suspended an account", user_restored: "Restored an account",
};

export default function Dashboard() {
  const { data, error, reload } = useAdminData<Dash>("/api/admin/dashboard");
  const { me } = useMe();
  const [note, setNote] = useState(false);
  if (!data) return <><PageHead title="Dashboard" sub="Plan, prioritize and accomplish your tasks with ease." /><ErrorLine error={error} />{!error && <p className="ad-empty">Loading…</p>}</>;
  const money = (v: number) => (data.unit === "NGN" ? nairaShort(v) : `${coinsShort(v)} coins`);
  const max = Math.max(1, ...data.activity.map((a) => a.value));
  const peak = data.activity.reduce((a, b) => (b.value > a.value ? b : a), data.activity[0]);
  const pct = (n: number | null, what: string) => n === null ? <span className="muted">No earlier figure</span> : <span className={n >= 0 ? "up" : "down"}>{n >= 0 ? "↑" : "↓"} {Math.abs(n)}% {what}</span>;
  const circ = 2 * Math.PI * 52;

  return (
    <>
      <PageHead title="Dashboard" sub="Plan, prioritize and accomplish your tasks with ease."
        right={<><button type="button" className="ad-btn red" onClick={() => setNote(true)}><Icon name="plus" size={18} /> New Admin Note</button>
          <button type="button" className="ad-btn outline" onClick={() => exportReport(data)}>Export Report</button></>} />
      <section className="ad-cards">
        <Link href="/admin/users" className="ad-card pink"><h3>Total Users<i><Icon name="up" size={14} /></i></h3><strong>{data.total_users.toLocaleString()}</strong>{pct(data.users_change_pct, "from last month")}</Link>
        <Link href="/admin/bets" className="ad-card"><h3>Wagered Today<i><Icon name="up" size={14} /></i></h3><strong>{money(data.wagered_today[data.unit])}</strong>{pct(data.wagered_change_pct, "from yesterday")}</Link>
        <Link href="/admin/financial" className="ad-card"><h3>Pending Withdrawals<i><Icon name="up" size={14} /></i></h3><strong>{data.pending_withdrawals}</strong>
          <span className="amber">{data.oldest_withdrawal ? `Oldest ${ago(data.oldest_withdrawal)}` : "None waiting"}</span></Link>
        <Link href="/admin/compliance" className="ad-card"><h3>Flagged Accounts<i><Icon name="up" size={14} /></i></h3><strong>{data.flagged_accounts}</strong><span className="amber">{data.flagged_accounts ? "Needs review" : "All clear"}</span></Link>
      </section>

      <section className="ad-grid3">
        <div className="ad-panel">
          <h2>Platform Activity</h2>
          <p className="sub">7-day wagering volume chart ({data.unit === "NGN" ? "Naira" : "play coins"})</p>
          <div className="ad-chart" role="img" aria-label={`Wagering volume over 7 days, highest on ${peak.label}`}>
            {data.activity.map((a) => (
              <div key={a.label} className={`bar ${a === peak && a.value > 0 ? "peak" : ""}`}>
                <span className="tip">{money(a.value)}</span>
                <i style={{ height: `${Math.max(4, (a.value / max) * 100)}%` }} />
                <em>{a.label}</em>
              </div>
            ))}
          </div>
        </div>
        <div className="ad-panel">
          <h2>Settlement Disputes</h2>
          <p className="sub">Urgent callout for open disputes</p>
          {data.disputes.length === 0 ? <p className="ad-empty">No open disputes.</p> : (
            <table className="ad-mini"><thead><tr><th>Bettor</th><th>Ref</th><th>Action</th></tr></thead><tbody>
              {data.disputes.map((d) => <tr key={d.id}><td><Avatar name={d.bettor} size={22} /> @{d.bettor}</td><td>{d.ref}</td><td><Link href="/admin/financial?tab=disputes" className="green">Review</Link></td></tr>)}
            </tbody></table>
          )}
          <Link href="/admin/financial?tab=disputes" className="ad-btn red block">Review Disputes</Link>
        </div>
        <div className="ad-panel">
          <h2>Needs Review</h2>
          <p className="sub">Plan, prioritize and accomplish your tasks with ease.</p>
          <ul className="ad-review">
            <li><Link href="/admin/financial"><span className="dot pink"><Icon name="money" size={16} /></span><div><strong>Withdrawals</strong><small>Awaiting approval</small></div><b>{data.needs_review.withdrawals}</b></Link></li>
            <li><Link href="/admin/compliance"><span className="dot teal"><Icon name="shield" size={16} /></span><div><strong>Flagged accounts</strong><small>Unusual activity</small></div><b>{data.needs_review.flagged}</b></Link></li>
            <li><Link href="/admin/compliance?tab=kyc"><span className="dot gold"><Icon name="check" size={16} /></span><div><strong>KYC verification</strong><small>Documents submitted</small></div><b>{data.needs_review.kyc}</b></Link></li>
            <li><Link href="/admin/help/contact"><span className="dot green"><Icon name="support" size={16} /></span><div><strong>Support tickets</strong><small>Open and unassigned</small></div><b>{data.needs_review.support}</b></Link></li>
          </ul>
        </div>
      </section>

      <section className="ad-grid3 low">
        <div className="ad-panel span2-left">
          <div className="row"><h2>Recent Admin Actions</h2>{me.role === "super" && <Link href="/admin/compliance?tab=audit" className="pinklink">See all →</Link>}</div>
          {data.recent.length === 0 ? <p className="ad-empty">Nothing yet.</p> : (
            <ul className="ad-actions">
              {data.recent.map((r) => (
                <li key={r.id}><Avatar name={r.admin} size={38} /><div><strong>{r.admin}</strong><small>{ACTION_TEXT[r.action] ?? r.action.replace(/_/g, " ")} · {r.target}</small></div>
                  <span><b className={/reject|suspend|void/.test(r.action) ? "bad" : "ok"}>{ACTION_LABEL[r.action] ?? "Done"}</b><small>{ago(r.ts)}</small></span></li>
              ))}
            </ul>
          )}
        </div>
        <div className="ad-panel">
          <h2>Ticket Resolution</h2>
          <div className="ad-donut" role="img" aria-label={`${data.tickets.pct} percent resolved`}>
            <svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="52" className="track" /><circle cx="60" cy="60" r="52" className="fill" strokeDasharray={`${(circ * data.tickets.pct) / 100} ${circ}`} transform="rotate(-90 60 60)" /></svg>
            <div><strong>{data.tickets.pct}%</strong><small>Resolved</small></div>
          </div>
          <p className="legend"><span className="p">Resolved</span><span className="g">Open</span></p>
        </div>
        <div className="ad-panel live">
          <h3>Live Right Now</h3>
          <strong>{data.live_now.streams.toLocaleString()}</strong>
          <p>{data.live_now.streams === 1 ? "Stream" : "Streams"} live · {data.live_now.bettors.toLocaleString()} bettor{data.live_now.bettors === 1 ? "" : "s"} with open bets</p>
        </div>
      </section>
      {note && <NoteModal onClose={() => setNote(false)} done={reload} />}
    </>
  );
}

function exportReport(d: Dash) {
  const rows = [["Metric", "Value"], ["Total users", d.total_users], ["New users (30 days)", d.new_users_30d], [`Wagered today (${d.unit})`, d.wagered_today[d.unit]],
    ["Pending withdrawals", d.pending_withdrawals], ["Flagged accounts", d.flagged_accounts], ["Live streams", d.live_now.streams],
    ...d.activity.map((a) => [`Wagered ${a.label} (${d.unit})`, a.value])];
  const csv = rows.map((r) => r.join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = `fastbet-report-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function NoteModal({ onClose, done }: { onClose: () => void; done: () => void }) {
  const [text, setText] = useState("");
  const { act, busy } = useAct(() => { done(); onClose(); });
  return (
    <Modal title="New Admin Note" onClose={onClose}>
      <p className="lead">Notes go into the audit log, next to who wrote them.</p>
      <textarea className="ad-area" value={text} maxLength={500} onChange={(e) => setText(e.target.value)} placeholder="Write a note…" aria-label="Note" />
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={busy || text.trim().length < 3} onClick={() => act(() => aapi("/api/admin/notes", { method: "POST", body: { note: text } }), "Note saved")}>Save note</button></footer>
    </Modal>
  );
}
