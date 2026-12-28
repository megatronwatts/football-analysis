"use client";
import { useState } from "react";
import { aapi, ago, dateOf } from "@/lib/adminApi";
import { Empty, ErrorLine, Icon, Modal, PageHead, Person, Pill, Tabs, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";
import { AddBoxes, type BoxLabel, Labels } from "@/components/admin/Boxes";

type Dev = { id: string; serial: string; name: string; handle: string; claimed: boolean; last_seen: number; online: boolean; signal: boolean; pod_id: string | null };
type Streamer = { id: string; name: string; handle: string; email: string; kyc: string; joined: number };

export default function Devices() {
  const [tab, setTab] = useState<"devices" | "verify">("devices");
  return (
    <>
      <PageHead title="Streamers & Devices" sub="FastBox devices and streamer verification." tabs={<Tabs value={tab} onChange={setTab} items={[{ id: "devices", label: "Devices" }, { id: "verify", label: "Streamer Verification" }]} />} />
      {tab === "devices" ? <DeviceList /> : <Verification />}
    </>
  );
}

function DeviceList() {
  const [q, setQ] = useState("");
  const { data, error, reload } = useAdminData<{ items: Dev[] }>(`/api/admin/devices?q=${encodeURIComponent(q)}`);
  const { me } = useMe();
  const [unpair, setUnpair] = useState<Dev | null>(null);
  const [adding, setAdding] = useState(false);
  const [labels, setLabels] = useState<BoxLabel[] | null>(null);
  const { act, busy } = useAct(reload);
  const write = can(me.role, "support");
  const newSecret = (d: Dev) => {
    if (!window.confirm(`Make a new secret for ${d.serial}? Its old label stops working.`)) return;
    act(async () => setLabels((await aapi<{ boxes: BoxLabel[] }>(`/api/admin/boxes/${encodeURIComponent(d.id)}/secret`, { method: "POST" })).boxes));
  };
  const remove = (d: Dev) => {
    if (window.confirm(`Delete ${d.serial}? Its label stops working. This cannot be undone.`))
      act(() => aapi(`/api/admin/boxes/${encodeURIComponent(d.id)}`, { method: "DELETE" }), "Box deleted");
  };
  return (
    <>
      <div className="ad-filter"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search owner or serial" aria-label="Search devices" maxLength={60} />
        {write && <button type="button" className="ad-btn red" style={{ height: 46 }} onClick={() => setAdding(true)}><Icon name="plus" size={18} /> Add Boxes</button>}</div>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Owner</th><th>Serial</th><th>Last Seen</th><th>Picture</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((d) => (
          <tr key={d.id}>
            <td>{d.claimed ? <Person name={d.name} handle={d.handle} /> : <span className="muted">Not registered</span>}</td><td className="mono">{d.serial}</td><td>{ago(d.last_seen)}</td>
            <td>{d.online ? (d.signal ? "Video signal" : "No signal") : "–"}</td><td><Pill>{d.online ? "Connected" : "Disconnected"}</Pill></td>
            <td>{!write ? <span className="muted">view</span> : d.claimed ? <button type="button" className="ad-link red" onClick={() => setUnpair(d)}>Unpair</button>
              : <><button type="button" className="ad-link dark" disabled={busy} onClick={() => newSecret(d)}>New label</button>
                {!d.last_seen && <button type="button" className="ad-link red" disabled={busy} onClick={() => remove(d)}>Delete</button>}</>}</td>
          </tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No devices yet.</Empty>}</div>
      {adding && <AddBoxes onClose={() => setAdding(false)} onMade={(b) => { setAdding(false); setLabels(b); reload(); }} />}
      {labels && <Labels boxes={labels} onClose={() => setLabels(null)} />}
      {unpair && <UnpairModal d={unpair} onClose={() => setUnpair(null)} done={reload} />}
    </>
  );
}

function UnpairModal({ d, onClose, done }: { d: Dev; onClose: () => void; done: () => void }) {
  const [reason, setReason] = useState("");
  const { act, busy } = useAct(done);
  return (
    <Modal title="Unpair Device" onClose={onClose}>
      <p className="lead">Take <strong>{d.serial}</strong> away from @{d.handle}? Their stream stops and they would have to register the box again.</p>
      <div className="ad-areawrap"><textarea className="ad-area" value={reason} maxLength={100} onChange={(e) => setReason(e.target.value)} placeholder="Reason" aria-label="Reason" /><span>{reason.length}/100</span></div>
      <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
        <button type="button" className="ad-btn red" disabled={busy || !reason.trim()} onClick={async () => { if (await act(() => aapi(`/api/admin/devices/${d.id}/unpair`, { method: "POST", body: { reason } }), "Device unpaired")) onClose(); }}>Yes, Unpair</button></footer>
    </Modal>
  );
}

function Verification() {
  const { data, error } = useAdminData<{ items: Streamer[] }>("/api/admin/streamers");
  return (
    <>
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>Streamer</th><th>Email</th><th>Joined</th><th>ID check</th></tr></thead>
        <tbody>{data?.items.map((s) => (<tr key={s.id}><td><Person name={s.name} handle={s.handle} /></td><td>{s.email}</td><td>{dateOf(s.joined)}</td><td><Pill>{s.kyc === "none" ? "None" : s.kyc}</Pill></td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No streamers yet.</Empty>}</div>
      <p className="ad-foot">ID checks are decided under Compliance &amp; RG, in the KYC Queue.</p>
    </>
  );
}
