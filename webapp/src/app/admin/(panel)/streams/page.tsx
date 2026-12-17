"use client";
import { useState } from "react";
import { ago, amountOf } from "@/lib/adminApi";
import { Empty, ErrorLine, PageHead, Person, Tabs, useAdminData } from "@/components/admin/ui";

type Row = { stream_id: string; device_id: string; name: string; handle: string; game: string; viewers: number | null; started: number; wagered?: number; score?: string };

export default function Streams() {
  const [tab, setTab] = useState<"live" | "ended">("live");
  const [q, setQ] = useState("");
  const { data, error } = useAdminData<{ items: Row[] }>(`/api/admin/streams?state=${tab}&q=${encodeURIComponent(q)}`);
  return (
    <>
      <PageHead title="Streams" sub="Live and ended game streams." tabs={<Tabs value={tab} onChange={setTab} items={[{ id: "live", label: "Live" }, { id: "ended", label: "Ended" }]} />} />
      <div className="ad-filter"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search streamer, game or stream ID" aria-label="Search streams" maxLength={60} /></div>
      <ErrorLine error={error} />
      <div className="ad-tablewrap">
        <table className="ad-table">
          <thead><tr><th>Streamer</th><th>Stream ID</th><th>Game</th><th>{tab === "live" ? "Viewers" : "Final score"}</th><th>{tab === "live" ? "Wagered (play coins)" : "Wagered"}</th><th>Started</th></tr></thead>
          <tbody>
            {data?.items.map((s) => (
              <tr key={s.stream_id + s.started}>
                <td><Person name={s.name} handle={s.handle} /></td><td>{s.stream_id}</td><td>{s.game}</td>
                <td>{tab === "live" ? (s.viewers ?? "–") : (s.score ?? "–")}</td><td>{s.wagered === undefined ? "–" : amountOf(s.wagered, "PLAY")}</td><td>{ago(s.started)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.items.length === 0 && <Empty>{tab === "live" ? "Nobody is streaming right now." : "No finished streams yet."}</Empty>}
      </div>
    </>
  );
}
