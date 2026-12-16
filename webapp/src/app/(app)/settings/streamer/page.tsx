"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Modal } from "@/components/Modal";
import { BOX } from "@/components/Logo";
import { api } from "@/lib/api";
import { GAME_NAMES, type Device, type Prefs } from "@/lib/types";
import { useBoxes } from "@/lib/useBoxes";

function ManageDialog({ box, onClose, onGone }: { box: Device; onClose: () => void; onGone: () => void }) {
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const unpair = async () => {
    setBusy(true); setError("");
    try { await api(`/api/devices/${encodeURIComponent(box.id)}`, { method: "DELETE" }); onGone(); }
    catch (e) { setError((e as Error).message); setBusy(false); }
  };
  return (
    <Modal title="Manage Device" onClose={onClose}>
      <div className={`slip-msg ${box.online ? "" : "bad"}`}>
        <b>{box.online ? "Connected" : "Not Connected"}</b>
        <p className="muted small-text">{box.online ? (box.signal ? "Online and seeing your console." : "Online, no picture right now.") : "We cannot reach your FastBox."}</p>
      </div>
      {!box.online && (
        <ul className="small-text muted">
          <li>The power cable is plugged in</li><li>{BOX} is connected to Wi-Fi</li><li>It is within range of your router</li>
        </ul>
      )}
      <dl className="facts">
        <div><dt>Name</dt><dd>{box.name || "–"}</dd></div>
        <div><dt>Serial number</dt><dd>{box.id}</dd></div>
        <div><dt>Streaming</dt><dd>{box.live ? "Live now" : "Not live"}</dd></div>
      </dl>
      {!confirm ? (
        <div className="row">
          <Link className="btn block" href="/setup">Connect a Different Device</Link>
          <button className="btn danger block" onClick={() => setConfirm(true)}>Unpair Device</button>
        </div>
      ) : (
        <>
          <p className="muted">Stops streaming until you pair {BOX} again. Any live stream ends immediately.</p>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="row">
            <button className="btn block" onClick={() => setConfirm(false)}>Cancel</button>
            <button className="btn primary block" onClick={unpair} disabled={busy}>Yes, Unpair Device</button>
          </div>
        </>
      )}
      <p className="muted small-text">Restart and firmware updates are not available from here yet.</p>
    </Modal>
  );
}

export default function StreamerSettings() {
  const { boxes, error: boxError, reload } = useBoxes(false);
  const [p, setP] = useState<Prefs | null>(null);
  const [error, setError] = useState("");
  const [managing, setManaging] = useState<Device | null>(null);
  useEffect(() => { api<Prefs>("/api/me/prefs").then(setP).catch((e) => setError((e as Error).message)); }, []);

  const toggle = async (g: string) => {
    if (!p) return;
    const has = p.interests.includes(g);
    const next = has ? p.interests.filter((x) => x !== g) : [...p.interests, g];
    if (next.length === 0) return setError("Select at least one game.");
    setError(""); setP({ ...p, interests: next });
    try { setP(await api<Prefs>("/api/me/prefs", { method: "PUT", body: { interests: next } })); }
    catch (e) { setP(p); setError((e as Error).message); }
  };

  return (
    <>
      <h1>Streamer Settings</h1>
      <section className="card">
        <h2>Device</h2>
        {boxError && <p className="error" role="alert">{boxError}</p>}
        {boxes === null ? <div className="spinner" aria-label="Loading" /> : boxes.length === 0 ? (
          <>
            <p className="muted">No {BOX} paired yet. Pair your {BOX} to start streaming games from your console.</p>
            <Link className="btn primary" href="/setup">Set Up {BOX}</Link>
          </>
        ) : boxes.map((b) => (
          <div key={b.id} className="detail-row">
            <span>
              <b>{b.name || BOX}</b> <span className={`pill ${b.online ? "ok" : ""}`}>{b.online ? "Connected" : "Not Connected"}</span>
              <small className="muted block-line">Serial {b.id}</small>
            </span>
            <button className="btn small" onClick={() => setManaging(b)}>Manage Device</button>
          </div>
        ))}
        {boxes && boxes.length > 0 && <Link className="link" href="/devices">All my {BOX}es</Link>}
      </section>
      <section className="card">
        <h2>Interests</h2>
        <h3>Games You Play</h3>
        <p className="muted small-text">Bettors see this as the game tag on your channel and on the leaderboard filter. Select at least one.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="chips wrap" role="group" aria-label="Games you play">
          {GAME_NAMES.map((g) => (
            <button key={g} className={`chip ${p?.interests.includes(g) ? "on" : ""}`} aria-pressed={!!p?.interests.includes(g)} disabled={!p} onClick={() => toggle(g)}>{g}</button>
          ))}
        </div>
        <p className="muted small-text">The first game you select is the one bets on your stream are filed under. Auto-start and live reactions are not available yet.</p>
      </section>
      {managing && <ManageDialog box={managing} onClose={() => setManaging(null)} onGone={() => { setManaging(null); reload(); }} />}
    </>
  );
}
