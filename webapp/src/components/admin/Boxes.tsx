"use client";
// Making FastBoxes: the codes are created here, printed as labels, and stuck on any blank box.
import qrcode from "qrcode-generator";
import { useCallback, useState } from "react";
import { aapi } from "@/lib/adminApi";
import { ErrorLine, Modal, Tabs } from "./ui";

export type BoxLabel = { id: string; secret: string };

export function AddBoxes({ onClose, onMade }: { onClose: () => void; onMade: (b: BoxLabel[]) => void }) {
  const [mode, setMode] = useState<"random" | "own">("random");
  const [count, setCount] = useState("3");
  const [rows, setRows] = useState<BoxLabel[]>([{ id: "", secret: "" }]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (i: number, part: Partial<BoxLabel>) => setRows((r) => r.map((x, n) => (n === i ? { ...x, ...part } : x)));
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const body = mode === "random" ? { count: Number(count) } : { boxes: rows.filter((r) => r.id.trim() || r.secret.trim()) };
      onMade((await aapi<{ boxes: BoxLabel[] }>("/api/admin/boxes", { method: "POST", body })).boxes);
    } catch (err) { setError((err as Error).message); setBusy(false); }
  };
  return (
    <Modal title="Add Boxes" onClose={onClose}>
      <form onSubmit={save} className="ad-boxes">
        <Tabs value={mode} onChange={setMode} items={[{ id: "random", label: "Make random codes" }, { id: "own", label: "Type my own" }]} />
        {mode === "random" ? (
          <label>How many boxes?<input type="number" min={1} max={50} required value={count} onChange={(e) => setCount(e.target.value)} /></label>
        ) : (
          <>
            {rows.map((r, i) => (
              <div className="ad-boxrow" key={i}>
                <label>Box ID<input value={r.id} maxLength={40} required={mode === "own"} placeholder="100234" autoComplete="off" spellCheck={false} onChange={(e) => set(i, { id: e.target.value })} /></label>
                <label>Secret<input value={r.secret} maxLength={40} placeholder="empty = random" autoComplete="off" spellCheck={false} onChange={(e) => set(i, { secret: e.target.value })} /></label>
              </div>
            ))}
            {rows.length < 50 && <button type="button" className="ad-link dark" onClick={() => setRows((r) => [...r, { id: "", secret: "" }])}>+ Another box</button>}
            <p className="fine">Letters, numbers, - and _. A secret needs at least 8 characters: anyone who guesses it can register the box.</p>
          </>
        )}
        <ErrorLine error={error} />
        <footer><button type="button" className="ad-btn outline" onClick={onClose}>Cancel</button>
          <button className="ad-btn red" disabled={busy}>{busy ? "Adding…" : "Add and Show Labels"}</button></footer>
      </form>
    </Modal>
  );
}

function Qr({ text }: { text: string }) {
  const q = qrcode(0, "M");
  q.addData(text);
  q.make();
  const n = q.getModuleCount();
  let d = "";
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) d += `M${x + 2} ${y + 2}h1v1h-1z`;
  return <svg viewBox={`0 0 ${n + 4} ${n + 4}`} role="img" aria-label="QR code" shapeRendering="crispEdges"><path fill="#fff" d={`M0 0h${n + 4}v${n + 4}H0z`} /><path fill="#000" d={d} /></svg>;
}

export function Labels({ boxes, onClose }: { boxes: BoxLabel[]; onClose: () => void }) {
  const [saved, setSaved] = useState(false);
  const close = useCallback(() => {
    if (saved || window.confirm("Close without printing or saving? The secrets cannot be shown again.")) onClose();
  }, [saved, onClose]);
  const csv = () => {
    const url = URL.createObjectURL(new Blob(["box_id,secret\r\n" + boxes.map((b) => `${b.id},${b.secret}\r\n`).join("")], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `fastbox-labels-${new Date().toISOString().slice(0, 10)}.csv` });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setSaved(true);
  };
  return (
    <Modal title={boxes.length === 1 ? "Box Label" : `${boxes.length} Box Labels`} onClose={close} wide>
      <p className="lead">Print these now and stick one on each box, any box. For safety the secrets are not stored in a readable form, so <strong>they are shown only this once</strong>.</p>
      <div className="ad-labels">
        {boxes.map((b) => (
          <div className="ad-label" key={b.id}>
            <Qr text={`${window.location.origin}/setup#${new URLSearchParams({ id: b.id, code: b.secret })}`} />
            <div><b>FastBox</b><small>Box ID</small><code>{b.id}</code><small>Secret</small><code>{b.secret}</code></div>
          </div>
        ))}
      </div>
      <footer><button type="button" className="ad-btn outline" onClick={csv}>Download CSV</button>
        <button type="button" className="ad-btn red" onClick={() => { window.print(); setSaved(true); }}>Print Labels</button></footer>
    </Modal>
  );
}
