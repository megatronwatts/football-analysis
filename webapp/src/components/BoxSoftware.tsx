"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Device } from "@/lib/types";
import { BOX } from "./Logo";

/** Restart and update from the designs' Manage Device dialog. The box carries a request out at its next report (about 20 s). */
export function BoxSoftware({ box, onChange }: { box: Device; onChange: (d: Device) => void }) {
  const [ask, setAsk] = useState<"" | "restart" | "update">("");
  const [sent, setSent] = useState<{ what: "restart" | "update"; from: string | null } | null>(null);
  const [looked, setLooked] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const changed = useRef(onChange);
  useEffect(() => { changed.current = onChange; });

  const refresh = async () => {
    const d = (await api<{ devices: Device[] }>("/api/me")).devices.find((x) => x.id === box.id);
    if (d) changed.current(d);
    return d;
  };
  const id = box.id;
  useEffect(() => {                                     // follow what the box does with the request, for at most five minutes
    if (!sent) return;
    const until = Date.now() + 300_000;
    const t = setInterval(() => {
      if (Date.now() > until) return setSent(null);
      api<{ devices: Device[] }>("/api/me").then((m) => { const d = m.devices.find((x) => x.id === id); if (d) changed.current(d); }).catch(() => {});
    }, 5000);
    return () => clearInterval(t);
  }, [sent, id]);

  const send = async (what: "restart" | "update") => {
    setBusy(true); setError("");
    try {
      const from = box.version ?? null;
      onChange(await api<Device>(`/api/devices/${encodeURIComponent(box.id)}/${what}`, { method: "POST" }));
      setSent({ what, from }); setAsk("");
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  const look = async () => { setBusy(true); setError(""); try { await refresh(); setLooked(true); } catch (e) { setError((e as Error).message); } setBusy(false); };

  if (!box.can_restart) return <p className="muted small-text">{box.online ? `This ${BOX} runs older software. Restart and updates from here work once it has the newer one.` : `Restart and updates work while your ${BOX} is online.`}</p>;
  const updated = sent?.what === "update" && box.version !== sent.from;
  const waiting = !!box.command;
  return (
    <div className="box-software">
      <div className="detail-row"><span><b>Restart Device</b><small className="muted block-line">Briefly interrupts your stream.</small></span>
        <button type="button" className="btn small" disabled={busy || !box.online || waiting} onClick={() => { setAsk("restart"); setError(""); }}>Restart</button></div>
      <div className="detail-row"><span><b>Firmware</b><small className="muted block-line">Version {box.version}. {box.update_available ? `Version ${box.latest} is ready to install.` : looked || updated ? "You are on the latest version." : ""}</small></span>
        {box.update_available
          ? <button type="button" className="btn small" disabled={busy || !box.online || waiting || box.live || !box.can_update} onClick={() => { setAsk("update"); setError(""); }}>Install Update</button>
          : <button type="button" className="btn small" disabled={busy} onClick={look}>Check For Updates</button>}</div>
      {box.update_available && box.live && <p className="muted small-text">End your live stream to install the update.</p>}
      {box.update_available && !box.can_update && <p className="muted small-text">This {BOX} cannot take updates from here.</p>}
      {ask && <div className="slip-msg warn"><b>{ask === "restart" ? `Restart ${BOX}?` : `Install version ${box.latest}?`}</b>
        <p className="muted small-text">{ask === "restart" ? "It is back in about a minute. A live stream stops and continues after that." : "Keep it plugged in. It takes about a minute, and the old version comes back by itself if the new one does not work."}</p>
        <div className="row"><button type="button" className="btn block" onClick={() => setAsk("")}>Cancel</button><button type="button" className="btn primary block" disabled={busy} onClick={() => send(ask)}>{ask === "restart" ? "Yes, Restart" : "Yes, Install"}</button></div></div>}
      {sent && !ask && <p className="notice" role="status">{waiting ? `Waiting for your ${BOX} to pick this up…` : updated ? `Your ${BOX} now runs version ${box.version}.`
        : sent.what === "restart" ? `Your ${BOX} is restarting. It is back in about a minute.` : box.note ? "The update was not installed." : "Installing the update…"}</p>}
      {box.note && <p className="error small-text" role="alert">{box.note}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
