"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { BOX } from "@/components/Logo";
import { BoxError, type BoxLink, type Network, pickBox } from "@/lib/boxBle";

const OTHER = "\0other", CABLE = "\0cable";
type Stage = "start" | "scanning" | "failed" | "none" | "networks" | "password" | "joining";
/** Which dash of the five in the side panel is lit. */
const DASH: Record<Stage, number> = { start: 2, scanning: 3, failed: 3, none: 3, networks: 4, password: 5, joining: 5 };

const ICONS = {
  bluetooth: "M7 7l10 10-5 5V2l5 5L7 17",
  wifi: "M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.5 16a5 5 0 0 1 7 0M12 19.5v.01",
  check: "m5 12 5 5 9-10",
  lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
  back: "m15 5-7 7 7 7",
  plus: "M12 5v14M5 12h14",
  cable: "M8 3h8v6H8zM12 9v6M6 21v-3a3 3 0 0 1 3-3h6a3 3 0 0 1 3 3v3",
  eye: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12ZM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  eyeoff: "M3 3l18 18M10.6 5.1A9.6 9.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3 3.9M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7c1.6 0 3-.4 4.3-1",
};
export function SetupIcon({ name, size = 20 }: { name: keyof typeof ICONS; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  );
}
export function Halo({ icon, tone }: { icon: keyof typeof ICONS; tone: "busy" | "bad" | "ok" | "idle" }) {
  return <div className={`halo ${tone}`} aria-hidden="true"><span><SetupIcon name={icon} size={tone === "idle" ? 22 : 18} /></span></div>;
}
function Back({ onClick }: { onClick: () => void }) {
  return <button type="button" className="setup-back" onClick={onClick} aria-label="Back"><SetupIcon name="back" size={22} /></button>;
}
const strength = (n: number) => (n >= 67 ? "strong signal" : n >= 34 ? "good signal" : "weak signal");

/**
 * Finds the box over Bluetooth, gives it its label and the home Wi-Fi, and calls onDone once the box is online.
 * Screens follow web/ui "Connect bluetooth and wifi". The design's own list of nearby boxes is the browser's dialog here:
 * a website is never told which devices are around until the person picks one.
 */
export function BoxBluetooth({ id, code, name, onDone, onDash, onHotspot, onBack }: {
  id: string; code: string; name: string;
  onDone: () => void; onDash: (n: number) => void; onHotspot: () => void; onBack: () => void;
}) {
  const link = useRef<BoxLink | null>(null);
  const run = useRef(0);                       // a cancelled attempt must not change the screen later
  const [stage, setStage] = useState<Stage>("start");
  const [secret, setSecret] = useState(code);
  const [networks, setNetworks] = useState<Network[]>([]);
  const [ssid, setSsid] = useState("");
  const [other, setOther] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [checking, setChecking] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<{ code: string; text: string } | null>(null);

  useEffect(() => onDash(DASH[stage]), [stage, onDash]);
  const drop = useCallback(() => { run.current++; link.current?.close(); link.current = null; }, []);
  useEffect(() => drop, [drop]);

  const fail = (e: unknown) => {
    const err = e instanceof BoxError ? e : new BoxError("failed");
    setError({ code: err.code, text: err.message });
    return err.code;
  };
  const load = async (l: BoxLink) => {
    const list = await l.scan();
    setNetworks(list);
    setSsid((s) => (s === OTHER || s === CABLE || list.some((n) => n.ssid === s) ? s : ""));
  };

  const connect = async () => {
    drop();
    const mine = run.current;
    setError(null);
    setStage("scanning");
    try {
      const l = await pickBox();
      if (mine !== run.current) return void l?.close();
      if (!l) return setStage("none");
      link.current = l;
      if (l.info.claimed && l.info.tail.toLowerCase() !== id.slice(-4).toLowerCase())
        throw new BoxError("other_box", `That box was set up with another label (its ID ends in ${l.info.tail}). Pick the one you are setting up.`);
      await l.open(secret.trim());
      await load(l);
      if (mine === run.current) setStage("networks");
    } catch (e) {
      if (mine !== run.current) return;
      drop();
      fail(e);
      setStage("failed");
    }
  };

  const rescan = async () => {
    const mine = run.current;
    if (!link.current) return;
    setRefreshing(true);
    try { await load(link.current); }
    catch (e) { if (mine === run.current) { drop(); fail(e); setStage("failed"); } }
    finally { setRefreshing(false); }
  };

  const chosen = networks.find((n) => n.ssid === ssid);
  const title = ssid === OTHER ? other.trim() : ssid;

  const send = async () => {
    const mine = run.current;
    if (!link.current) return;
    setError(null);
    setChecking(false);
    setStage("joining");
    const wifi = ssid === CABLE ? {} : { ssid: title, password: ssid === OTHER || chosen?.secure ? password : "", hidden: ssid === OTHER };
    try {
      await link.current.setup({ id, secret: secret.trim(), ...wifi }, (s) => { if (mine === run.current && s === "checking") setChecking(true); });
      if (mine !== run.current) return;
      setPassword("");
      drop();
      onDone();
    } catch (e) {
      if (mine !== run.current) return;
      const why = fail(e);
      if (["wifi_password", "bad_wifi"].includes(why) && ssid !== CABLE) return setStage("password");
      if (["wifi_password", "bad_wifi", "wifi_not_found", "wifi_failed", "no_internet"].includes(why)) return setStage("networks");
      drop();
      setStage("failed");
    }
  };
  const pick = () => (ssid === OTHER || chosen?.secure ? (setPassword(""), setError(null), setStage("password")) : send());
  const cancel = () => { drop(); setStage("start"); };

  if (stage === "start") return (
    <>
      <Halo icon="bluetooth" tone="idle" />
      <h2>Turn on Bluetooth</h2>
      <p className="muted">
        FastBet needs Bluetooth to find <b>{name || `${BOX}™ ${id}`}</b> nearby. Plug the box into power, turn on Bluetooth
        on this device, then pick the name starting with <b>FastBox-</b>.
      </p>
      {!code && (
        <><label htmlFor="ble-secret">Secret (on the label)</label>
          <input id="ble-secret" value={secret} onChange={(e) => setSecret(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="off" /></>
      )}
      <div className="setup-actions">
        <button type="button" className="btn primary" onClick={connect} disabled={!secret.trim()}>Find My {BOX}</button>
        <button type="button" className="btn" onClick={onHotspot}>Set Up Without Bluetooth</button>
      </div>
      <p className="switch"><button type="button" className="link" onClick={onBack}>Claim a different box</button></p>
    </>
  );

  if (stage === "scanning") return (
    <>
      <Back onClick={cancel} />
      <Halo icon="bluetooth" tone="busy" />
      <h2 role="status">Scanning Nearby…</h2>
      <p className="muted">Make sure your {BOX}™ is plugged in and powered on. Choose it in the list your browser shows. This usually takes a few seconds.</p>
      <div className="setup-actions"><button type="button" className="btn primary" onClick={cancel}>Cancel</button></div>
    </>
  );

  if (stage === "none") return (
    <>
      <Halo icon="bluetooth" tone="bad" />
      <h2>No Device Chosen</h2>
      <p className="muted">The list was closed without picking a {BOX}™. If yours was not in it, check these.</p>
      <div className="notice" role="status"><b>Check Your Setup</b><ul>
        <li>{BOX}™ is plugged in and has been on for a minute</li>
        <li>You are within 10 metres of it</li>
        <li>If it was set up before and is online, unplug it and plug it in again</li>
      </ul></div>
      <div className="setup-actions">
        <button type="button" className="btn primary" onClick={connect}>Scan Again</button>
        <button type="button" className="btn" onClick={onHotspot}>Set Up Without Bluetooth</button>
      </div>
    </>
  );

  if (stage === "failed") {
    const label = ["bad_secret", "bad_label", "need_label"].includes(error?.code ?? "");
    return (
      <>
        <Halo icon="bluetooth" tone="bad" />
        <h2>{label ? "That Label Does Not Match" : error?.code === "off" ? "Bluetooth Is Off" : "Bluetooth Connection Failed"}</h2>
        <p className="muted" role="alert">{error?.text}</p>
        {!label && <div className="notice"><b>Try This</b><ul>
          <li>Make sure the {BOX}™ is powered on</li>
          <li>Move closer to the device and try again</li>
          <li>Turn Bluetooth off and on again on your device</li>
        </ul></div>}
        <div className="setup-actions">
          <button type="button" className="btn primary" onClick={label ? onBack : connect}>{label ? "Check the Label" : "Try Again"}</button>
          <button type="button" className="btn" onClick={label ? connect : onHotspot}>{label ? "Pick Another Box" : "Set Up Without Bluetooth"}</button>
        </div>
      </>
    );
  }

  if (stage === "networks") return (
    <>
      <Back onClick={cancel} />
      <h2>Connect {BOX}™ to Wi-Fi</h2>
      <p className="muted">Select the Wi-Fi network your {BOX}™ should connect to. This gives it internet access.</p>
      {error && <p className="error" role="alert">{error.text}</p>}
      <div className="net-list" role="radiogroup" aria-label="Wi-Fi networks" aria-busy={refreshing}>
        {networks.map((n) => (
          <button key={n.ssid} type="button" role="radio" aria-checked={ssid === n.ssid} className={`net ${ssid === n.ssid ? "on" : ""}`} onClick={() => setSsid(n.ssid)}>
            {ssid === n.ssid && <SetupIcon name="check" size={18} />}<b>{n.ssid}</b>
            <span className="sr-only">{n.secure ? "password needed, " : "open, "}{strength(n.signal)}</span>
            {n.secure && <SetupIcon name="lock" size={16} />}
            <span className={n.signal < 34 ? "weak" : ""}><SetupIcon name="wifi" size={18} /></span>
          </button>
        ))}
        {networks.length === 0 && <p className="muted">The box sees no Wi-Fi networks. Move it closer to your router, then look again.</p>}
        {[{ v: OTHER, t: "Hidden or other network", i: "plus" as const }, { v: CABLE, t: "My box uses a network cable", i: "cable" as const }].map((o) => (
          <button key={o.v} type="button" role="radio" aria-checked={ssid === o.v} className={`net quiet ${ssid === o.v ? "on" : ""}`} onClick={() => setSsid(o.v)}>
            {ssid === o.v && <SetupIcon name="check" size={18} />}<b>{o.t}</b><SetupIcon name={o.i} size={18} />
          </button>
        ))}
      </div>
      <button type="button" className="link" onClick={rescan} disabled={refreshing}>{refreshing ? "Looking…" : "Look again"}</button>
      <div className="setup-actions">
        <button type="button" className="btn primary" disabled={!ssid || refreshing} onClick={pick}>
          {!ssid ? "Connect with Wi-Fi" : ssid === OTHER || ssid === CABLE ? "Continue" : `Continue with ${ssid}`}
        </button>
      </div>
    </>
  );

  if (stage === "password") {
    const wrong = error?.code === "wifi_password";
    return (
      <form onSubmit={(e) => { e.preventDefault(); send(); }}>
        <Back onClick={() => { setError(null); setStage("networks"); }} />
        <h2>{wrong ? "Wrong Wi-Fi Password" : "Enter Wi-Fi Password"}</h2>
        <p className="muted">Your {BOX}™ will use this to connect to {ssid === OTHER ? "the internet" : <b>{ssid}</b>}. It goes straight to the box, encrypted. FastBet never sees it.</p>
        {ssid === OTHER && (
          <><label htmlFor="ssid-other">Network name</label>
            <input id="ssid-other" required maxLength={32} value={other} onChange={(e) => setOther(e.target.value)} autoCapitalize="none" autoCorrect="off" spellCheck={false} /></>
        )}
        <label htmlFor="wifi-pw">Password</label>
        <div className={`with-action ${error ? "bad" : ""}`}>
          <input id="wifi-pw" autoFocus={ssid !== OTHER} type={show ? "text" : "password"} required={ssid !== OTHER} minLength={8} maxLength={63} value={password}
            placeholder={ssid === OTHER ? "Leave empty for an open network" : "Password"} aria-invalid={!!error} aria-describedby={error ? "wifi-err" : undefined}
            onChange={(e) => setPassword(e.target.value)} autoComplete="off" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}><SetupIcon name={show ? "eye" : "eyeoff"} /></button>
        </div>
        {error && <p className="error small-text" id="wifi-err" role="alert">{wrong ? "Incorrect password. Please check and try again." : error.text}</p>}
        {wrong && <div className="notice bad"><b>Common Reasons</b><ul>
          <li>Check for typos: passwords are case sensitive</li>
          <li>Try a different network if available</li>
        </ul></div>}
        <div className="setup-actions">
          <button className="btn primary">{wrong ? "Try Again" : "Connect Device"}</button>
          {wrong && <button type="button" className="btn" onClick={() => { setError(null); setSsid(""); setStage("networks"); }}>Select a Different Network</button>}
        </div>
      </form>
    );
  }

  return (
    <>
      <Halo icon="wifi" tone="busy" />
      <h2 role="status">{checking || ssid === CABLE ? "Activating Your Device…" : "Joining Wi-Fi Network…"}</h2>
      <p className="muted">{checking || ssid === CABLE ? "The box is checking in with FastBet." : "Verifying the Wi-Fi password and activating your device."} This may take a moment.</p>
      <div className="setup-actions"><button type="button" className="btn primary" onClick={cancel}>Cancel</button></div>
    </>
  );
}
