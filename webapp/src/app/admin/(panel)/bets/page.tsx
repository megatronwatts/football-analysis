"use client";
import Link from "next/link";
import { useState } from "react";
import { aapi, ago, amountOf } from "@/lib/adminApi";
import { Empty, ErrorLine, Modal, PageHead, Pill, Tabs, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";

type Bet = { id: string; bettor: string; game: string; stream_id: string; market: string; pick: string; stake: number; odds: number; currency: string; status: string; payout: number; placed_at: number };
type Disp = { id: string; kind: string; name: string; handle: string; claim: string; amount_kobo: number; status: string; created: number; ref_id: string };

export default function Bets() {
  const [tab, setTab] = useState<"live" | "disputes">("live");
  return (
    <>
      <PageHead title="Bets & Settlement" sub="Live bets and settlement disputes." tabs={<Tabs value={tab} onChange={setTab} items={[{ id: "live", label: "Live Bets" }, { id: "disputes", label: "Dispute Settlement" }]} />} />
      {tab === "live" ? <Live /> : <Disputes />}
    </>
  );
}

function Live() {
  const [q, setQ] = useState("");
  const [state, setState] = useState("live");
  const { data, error, reload } = useAdminData<{ items: Bet[] }>(`/api/admin/bets?state=${state}&q=${encodeURIComponent(q)}`);
  const { me } = useMe();
  const [voiding, setVoiding] = useState<Bet | null>(null);
  return (
    <>
      <div className="ad-filter">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search bettor, bet ID or stream" aria-label="Search bets" maxLength={60} />
        <select value={state} onChange={(e) => setState(e.target.value)} aria-label="Which bets"><option value="live">Live</option><option value="settled">Settled</option><option value="all">All</option></select>
      </div>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Bettor</th><th>Game</th><th>Market</th><th>Stake</th><th>Odds</th><th>Placed</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((b) => (
          <tr key={b.id}>
            <td>@{b.bettor}</td><td>{b.game}<small className="sub2">{b.stream_id}</small></td><td>{b.market.replace(/_/g, " ")} · {b.pick}</td>
            <td>{amountOf(b.stake, b.currency)}</td><td>{b.odds.toFixed(2)}</td><td>{ago(b.placed_at)}</td><td><Pill>{b.status === "open" ? "Live" : b.status}</Pill></td>
            <td>{b.status === "open" && can(me.role, "finance") ? <button type="button" className="ad-link red" onClick={() => setVoiding(b)}>Void</button> : <span className="muted">view</span>}</td>
          </tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No bets here.</Empty>}</div>
      {voiding && <VoidModal b={voiding} onClose={() => setVoiding(null)} done={reload} />}
    </>
  );
}

function VoidModal({ b, onClose, done }: { b: Bet; onClose: () => void; done: () => void }) {
  const [reason, setReason] = useState("");
  const { act, busy } = useAct(done);
  return (
    <Modal title="Void Bet" onClose={onClose}>
      <p className="lead">Refund <strong>{amountOf(b.stake, b.currency)}</strong> to @{b.bettor} and close this bet?</p>
      <div className="ad-areawrap"><textarea className="ad-area" value={reason} maxLength={100} onChange={(e) => setReason(e.target.value)} placeholder="Reason (the bettor is told)" aria-label="Reason" /><span>{reason.length}/100</span></div>
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={busy || !reason.trim()} onClick={async () => { if (await act(() => aapi(`/api/admin/bets/${b.id}/void`, { method: "POST", body: { reason } }), "Bet voided and refunded")) onClose(); }}>Yes, Void</button></footer>
    </Modal>
  );
}

function Disputes() {
  const { data, error } = useAdminData<{ items: Disp[] }>("/api/admin/disputes?kind=bet");
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Bettor</th><th>Bet</th><th>Claim</th><th>Status</th><th>Raised</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((d) => (
          <tr key={d.id}><td>@{d.handle}</td><td className="mono">{d.ref_id.slice(0, 10)}</td><td>{d.claim}</td><td><Pill>{d.status}</Pill></td><td>{ago(d.created)}</td>
            <td><Link className="ad-link dark" href="/admin/financial?tab=disputes">Resolve</Link></td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No settlement disputes.</Empty>}</div>
    </>
  );
}
