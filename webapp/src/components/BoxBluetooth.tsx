"use client";

import { useEffect, useRef, useState } from "react";
import { BOX } from "@/components/Logo";
import { BoxError, type BoxLink, type Network, pickBox } from "@/lib/boxBle";

const OTHER = "\0other", CABLE = "\0cable";
const bars = (n: number) => (n >= 67 ? "strong" : n >= 34 ? "good" : "weak");

/** Finds the box over Bluetooth, gives it its label and the home Wi-Fi, and calls onDone once the box is online. */
export function BoxBluetooth({ id, code, onDone }: { id: string; code: string; onDone: () => void }) {
  const link = useRef<BoxLink | null>(null);
  const [secret, setSecret] = useState(code);
  const [networks, setNetworks] = useState<Network[] | null>(null);
  const [ssid, setSsid] = useState("");
  const [other, setOther] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  useEffect(() => () => link.current?.close(), []);

  const drop = () => { link.current?.close(); link.current = null; setNetworks(null); };
  const showError = (e: unknown) => {
    const err = e instanceof BoxError ? e : new BoxError("failed");
    setError(err.message);
    if (["lost", "timeout", "no_session", "busy", "locked", "bad_secret", "failed", "bad_message"].includes(err.code)) drop();
  };
  const load = async (l: BoxLink) => {
    const list = await l.scan();
    setNetworks(list);
    setSsid((s) => (s && (s === OTHER || s === CABLE || list.some((n) => n.ssid === s)) ? s : list[0]?.ssid ?? OTHER));
  };

  const connect = async () => {
    setError("");
    setBusy("Looking for your box…");
    try {
      drop();
      const l = await pickBox();
      if (!l) return;
      link.current = l;
      if (l.info.claimed && l.info.tail.toLowerCase() !== id.slice(-4).toLowerCase()) {
        drop();
        return setError(`That box is already set up with another label (its ID ends in ${l.info.tail}). Choose the one you are setting up.`);
      }
      setBusy("Connecting…");
      await l.open(secret.trim());
      setBusy("Looking for Wi-Fi networks…");
      await load(l);
    } catch (e) { showError(e); } finally { setBusy(""); }
  };

  const rescan = async () => {
    if (!link.current) return;
    setError(""); setBusy("Looking for Wi-Fi networks…");
    try { await load(link.current); } catch (e) { showError(e); } finally { setBusy(""); }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!link.current) return;
    setError("");
    setBusy("Sending to the box…");
    const wifi = ssid === CABLE ? {} : { ssid: ssid === OTHER ? other.trim() : ssid, password: needsPassword ? password : "", hidden: ssid === OTHER };
    try {
      await link.current.setup({ id, secret: secret.trim(), ...wifi }, (s) => {
        if (s === "joining") setBusy("The box is joining your Wi-Fi…");
        if (s === "checking") setBusy("Joined. Checking in with the website…");
      });
      setPassword("");
      drop();
      onDone();
    } catch (err) { showError(err); } finally { setBusy(""); }
  };

  const chosen = networks?.find((n) => n.ssid === ssid);
  const needsPassword = ssid !== CABLE && (ssid === OTHER || !!chosen?.secure);

  if (busy) return <div className="center"><div className="spinner" aria-hidden="true" /><p role="status">{busy}</p></div>;

  if (!networks) return (
    <>
      <ol className="steps">
        <li>Plug the {BOX} into power and wait about a minute.</li>
        <li>Switch on Bluetooth on this device and stay near the box.</li>
        <li>Press the button, then choose the name starting with <b>FastBox-</b>.</li>
      </ol>
      {!code && (
        <><label htmlFor="ble-secret">Secret (on the label)</label>
          <input id="ble-secret" value={secret} onChange={(e) => setSecret(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="off" /></>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <button type="button" className="btn primary block" style={{ marginTop: 16 }} onClick={connect} disabled={!secret.trim()}>Connect by Bluetooth</button>
    </>
  );

  return (
    <form onSubmit={submit}>
      <label htmlFor="ssid">Wi-Fi network</label>
      <select id="ssid" value={ssid} onChange={(e) => { setSsid(e.target.value); setPassword(""); setError(""); }}>
        {networks.map((n) => <option key={n.ssid} value={n.ssid}>{n.ssid} ({bars(n.signal)}{n.secure ? "" : ", open"})</option>)}
        <option value={OTHER}>Other / hidden network…</option>
        <option value={CABLE}>No Wi-Fi: the box uses a network cable</option>
      </select>
      <button type="button" className="link" onClick={rescan}>Look again</button>
      {ssid === OTHER && (
        <><label htmlFor="ssid-other">Network name</label>
          <input id="ssid-other" required maxLength={32} value={other} onChange={(e) => setOther(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} /></>
      )}
      {needsPassword && (
        <><label htmlFor="wifi-pw">Wi-Fi password</label>
          <div className="with-action">
            <input id="wifi-pw" type={show ? "text" : "password"} required={ssid !== OTHER} minLength={8} maxLength={63} value={password}
              onChange={(e) => setPassword(e.target.value)} autoComplete="off" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
            <button type="button" onClick={() => setShow((s) => !s)}>{show ? "Hide" : "Show"}</button>
          </div></>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <button className="btn primary block">Connect the box</button>
      <p className="muted small-text">The password goes straight to your box, encrypted. The website never sees it.</p>
    </form>
  );
}
