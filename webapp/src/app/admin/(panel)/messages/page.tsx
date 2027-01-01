"use client";
import { aapi, ago } from "@/lib/adminApi";
import { Empty, ErrorLine, PageHead, Pill, useAct, useAdminData } from "@/components/admin/ui";
import { can, useMe } from "@/components/admin/Shell";

type Msg = { id: string; topic: string; body: string; status: string; created: number; username: string; email: string };

export default function Messages() {
  const { data, error, reload } = useAdminData<{ items: Msg[] }>("/api/admin/messages");
  const { me } = useMe();
  const { act, busy } = useAct(reload);
  return (
    <>
      <PageHead title="Messages From Users" sub="Sent from Help, Contact Support. Reply by email, then close the message." />
      <ErrorLine error={error} />
      <div className="ad-tablewrap"><table className="ad-table">
        <thead><tr><th>From</th><th>Topic</th><th>Message</th><th>Sent</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{data?.items.map((m) => (
          <tr key={m.id}><td>{m.username ? `@${m.username}` : "Deleted user"}<br /><small className="muted">{m.email}</small></td><td>{m.topic}</td><td style={{ whiteSpace: "pre-wrap", minWidth: 260, overflowWrap: "anywhere" }}>{m.body}</td><td>{ago(m.created)}</td>
            <td><Pill>{m.status === "open" ? "Open" : "Closed"}</Pill></td>
            <td>{m.status === "open" && can(me.role, "support") ? <button type="button" className="ad-link dark" disabled={busy} onClick={() => act(() => aapi(`/api/admin/messages/${m.id}/close`, { method: "POST" }), "Message closed")}>Close</button> : "–"}</td></tr>))}</tbody>
      </table>{data && data.items.length === 0 && <Empty>No messages yet.</Empty>}</div>
    </>
  );
}
