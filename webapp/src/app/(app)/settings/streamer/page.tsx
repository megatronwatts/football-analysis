"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BoxSoftware } from "@/components/BoxSoftware";
import { GameTags, WhoCanWatch } from "@/components/Choice";
import { Modal } from "@/components/Modal";
import { BOX } from "@/components/Logo";
import { ShareLink } from "@/components/ShareLink";
import { Switch } from "@/components/Switch";
import { api } from "@/lib/api";
import type { Device, StreamStats } from "@/lib/types";
import { useBoxes } from "@/lib/useBoxes";
import { usePrefs } from "@/lib/usePrefs";

function ManageDialog({ box: first, onClose, onGone }: { box: Device; onClose: () => void; onGone: () => void }) {
  const [box, setBox] = useState(first);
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
      <BoxSoftware box={box} onChange={setBox} />
      {!confirm ? (
        <div className="row">
          <Link className="btn block" href="/setup">Change Wi-Fi or Add a Box</Link>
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
    </Modal>
  );
}

export default function StreamerSettings() {
  const { boxes, error: boxError, reload } = useBoxes(false);
  const { prefs: p, set, error } = usePrefs();
  const [managing, setManaging] = useState<Device | null>(null);
  const [invite, setInvite] = useState("");
  const [reset, setReset] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => { api<StreamStats>("/api/me/streaming").then((s) => setInvite(s.invite)).catch((e) => setProblem((e as Error).message)); }, []);
  const renew = async () => {
    try { setInvite((await api<{ invite: string }>("/api/me/invite/reset", { method: "POST" })).invite); setProblem(""); } catch (e) { setProblem((e as Error).message); }
    setReset(false);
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
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {p && <>
        <section className="card"><h2>Games You Play</h2>
          <p className="muted small-text">Bettors see these as filter tags on your channel. Select at least one. The first one is what bets on your stream are filed under, unless you pick another when you go live.</p>
          <GameTags value={p.interests} min={1} onChange={(interests) => set({ interests })} /></section>
        <section className="card"><h2>Who Can Watch</h2><WhoCanWatch value={p.visibility} onChange={(visibility) => set({ visibility })} />
          {p.visibility === "invite" && invite && boxes?.map((b) => <ShareLink key={b.id} url={`${window.location.origin}/games/${encodeURIComponent(b.id)}?invite=${invite}`} text="Watch my game live on FastBet" label={`Invite Link${boxes.length > 1 ? ` for ${b.name || b.id}` : ""}`} />)}
          {p.visibility === "invite" && invite && <button type="button" className="link" onClick={() => setReset(true)}>Make a new link</button>}</section>
        <section className="card"><h2>Stream Preferences</h2>
          <Switch label="Auto-start" hint={`Start streaming by itself when ${BOX} connects.`} checked={p.auto_start} onChange={(auto_start) => set({ auto_start })} />
          <Switch label="Live Reactions" hint="Show reactions from bettors over your stream." checked={p.reactions} onChange={(reactions) => set({ reactions })} /></section>
      </>}
      {reset && <Modal title="Make a New Link" onClose={() => setReset(false)}><p className="muted">The old link stops working, and everybody who used it has to be invited again.</p>
        <div className="row"><button className="btn block" onClick={() => setReset(false)}>Cancel</button><button className="btn primary block" onClick={renew}>Yes, Make a New Link</button></div></Modal>}
      {managing && <ManageDialog box={managing} onClose={() => setManaging(null)} onGone={() => { setManaging(null); reload(); }} />}
    </>
  );
}
