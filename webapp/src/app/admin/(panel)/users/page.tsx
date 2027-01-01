"use client";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { aapi, amountOf, dateOf, naira } from "@/lib/adminApi";
import { Empty, ErrorLine, Modal, PageHead, Person, Pill, Tabs, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";

type Totals = { wagered: number; won: number; lost: number; bets: number };
type Row = { id: string; name: string; username: string; email: string; role: string; status: string; joined: number; totals: { PLAY: Totals; NGN: Totals } };
type Detail = {
  id: string; email: string; name: string; username: string | null; created: number; status: string; has_photo?: boolean; deactivated: boolean; dob: string | null;
  totals: { PLAY: Totals; NGN: Totals }; balance_kobo: number; play_balance: number;
  kyc: { status: string; full_name: string; id_type: string; id_last4: string; note: string };
  limits: { daily_deposit_kobo: number; weekly_deposit_kobo: number; daily_stake_kobo: number | null }; excluded_until: number | null;
  devices: { id: string; name: string; last_seen: number }[]; flags: { id: string; reason: string; status: string; created: number }[];
  bets: { id: string; market: string; pick: string; odds: number; stake: number; status: string; payout: number; currency: string; placed_at: number }[];
  withdrawals: { id: string; amount_kobo: number; status: string; created: number }[];
};

function Inner() {
  const params = useSearchParams();
  const [tab, setTab] = useState<"all" | "bettor" | "streamer">("all");
  const fromUrl = params.get("q") ?? "";
  const [q, setQ] = useState(fromUrl);
  const [term, setTerm] = useState(q);
  const [view, setView] = useState<string | null>(null);
  useEffect(() => { const t = setTimeout(() => setTerm(q), 250); return () => clearTimeout(t); }, [q]);
  useEffect(() => { setQ(fromUrl); }, [fromUrl]);
  const { data, error, reload } = useAdminData<{ total: number; items: Row[] }>(`/api/admin/users?role=${tab}&q=${encodeURIComponent(term)}&limit=100`);
  const cash = (t: { PLAY: Totals; NGN: Totals }) => (t.NGN.bets > 0 ? { c: "NGN", ...t.NGN } : { c: "PLAY", ...t.PLAY });
  return (
    <>
      <PageHead title="Users" sub="Manage bettors and streamers." tabs={<Tabs value={tab} onChange={setTab} items={[{ id: "all", label: "All" }, { id: "bettor", label: "Bettors" }, { id: "streamer", label: "Streamers" }]} />} />
      <div className="ad-filter"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, handle or email" aria-label="Search users" maxLength={60} /></div>
      <ErrorLine error={error} />
      <div className="ad-tablewrap">
        <table className="ad-table">
          <thead><tr><th>User</th><th>Role</th><th>Status</th><th>Joined</th><th>Wagered</th><th>Won</th><th>Lost</th><th>Bets Placed</th><th>Actions</th></tr></thead>
          <tbody>
            {data?.items.map((u) => { const t = cash(u.totals); return (
              <tr key={u.id}>
                <td><Person name={u.name} handle={u.username} /></td><td>{u.role}</td><td><Pill>{u.status}</Pill></td><td>{dateOf(u.joined)}</td>
                <td>{amountOf(t.wagered, t.c)}</td><td className="okc">{amountOf(t.won, t.c)}</td><td className="badc">{amountOf(t.lost, t.c)}</td><td>{t.bets}</td>
                <td><button type="button" className="ad-link" onClick={() => setView(u.id)}>View</button></td>
              </tr>); })}
          </tbody>
        </table>
        {data && data.items.length === 0 && <Empty>No users match.</Empty>}
        {!data && !error && <Empty>Loading…</Empty>}
      </div>
      {data && <p className="ad-foot">{data.items.length} of {data.total}</p>}
      {view && <UserModal id={view} onClose={() => setView(null)} changed={reload} />}
    </>
  );
}

function UserModal({ id, onClose, changed }: { id: string; onClose: () => void; changed: () => void }) {
  const { me } = useMe();
  const { data, error, reload } = useAdminData<Detail>(`/api/admin/users/${id}`);
  const [reason, setReason] = useState("");
  const [suspending, setSuspending] = useState(false);
  const { act, busy } = useAct(() => { reload(); changed(); });
  const mayAct = can(me.role, "compliance", "support");
  return (
    <Modal title={data ? `@${data.username ?? data.email.split("@")[0]}` : "User"} onClose={onClose} wide>
      <ErrorLine error={error} />
      {!data && !error && <Empty>Loading…</Empty>}
      {data && (
        <div className="ad-detail">
          <dl>
            <dt>Email</dt><dd>{data.email}</dd><dt>Joined</dt><dd>{dateOf(data.created)}</dd><dt>Date of birth</dt><dd>{data.dob ?? "Not given"}</dd>
            <dt>Status</dt><dd><Pill>{data.deactivated ? "Closed" : data.status === "suspended" ? "Suspended" : "Active"}</Pill></dd>
            <dt>Cash balance</dt><dd>{naira(data.balance_kobo)}</dd><dt>Play coins</dt><dd>{data.play_balance.toLocaleString()}</dd>
            <dt>ID check</dt><dd><Pill>{data.kyc.status}</Pill>{data.kyc.id_last4 && <> {data.kyc.id_type.toUpperCase()} ····{data.kyc.id_last4}</>}</dd>
            <dt>Deposit limits</dt><dd>{naira(data.limits.daily_deposit_kobo)} a day · {naira(data.limits.weekly_deposit_kobo)} a week</dd>
            {data.excluded_until && <><dt>On a break until</dt><dd>{dateOf(data.excluded_until)}</dd></>}
            {data.devices.length > 0 && <><dt>FastBox</dt><dd>{data.devices.map((d) => d.name || d.id).join(", ")}</dd></>}
          </dl>
          <h3>Latest bets</h3>
          {data.bets.length === 0 ? <Empty>No bets yet.</Empty> : (
            <table className="ad-table small"><tbody>{data.bets.slice(0, 5).map((b) => (
              <tr key={b.id}><td>{b.market.replace(/_/g, " ")} · {b.pick}</td><td>{amountOf(b.stake, b.currency)}</td><td>{b.odds.toFixed(2)}</td><td><Pill>{b.status}</Pill></td><td>{dateOf(b.placed_at)}</td></tr>
            ))}</tbody></table>
          )}
          {data.flags.length > 0 && <><h3>Flags</h3><ul className="ad-list">{data.flags.map((f) => <li key={f.id}>{f.reason} <Pill>{f.status}</Pill></li>)}</ul></>}
          {mayAct && (suspending ? (
            <div className="ad-inline">
              <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (kept in the audit log)" maxLength={200} aria-label="Reason" />
              <button type="button" className="ad-btn red" disabled={busy || !reason.trim()} onClick={async () => { if (await act(() => aapi(`/api/admin/users/${id}/status`, { method: "POST", body: { status: "suspended", reason } }), "Account suspended")) setSuspending(false); }}>Suspend</button>
              <button type="button" className="ad-btn outline" onClick={() => setSuspending(false)}>Cancel</button>
            </div>
          ) : (
            <footer>
              {data.has_photo && <button type="button" className="ad-btn outline" disabled={busy} onClick={() => act(() => aapi(`/api/admin/users/${id}/avatar`, { method: "DELETE" }), "Photo removed")}>Remove photo</button>}
              {data.status === "suspended"
                ? <button type="button" className="ad-btn outline" disabled={busy} onClick={() => act(() => aapi(`/api/admin/users/${id}/status`, { method: "POST", body: { status: "active" } }), "Account restored")}>Restore account</button>
                : <button type="button" className="ad-btn red" onClick={() => setSuspending(true)}>Suspend account</button>}
            </footer>
          ))}
        </div>
      )}
    </Modal>
  );
}

export default function UsersPage() {
  return <Suspense fallback={<p className="ad-empty">Loading…</p>}><Inner /></Suspense>;
}
