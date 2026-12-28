"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { BoxBluetooth } from "@/components/BoxBluetooth";
import { BOX } from "@/components/Logo";
import { SplitShell } from "@/components/SplitShell";
import { api, getToken } from "@/lib/api";
import { canUseBluetooth } from "@/lib/boxBle";
import { keepLabel, takeLabel } from "@/lib/boxLabel";
import type { Me } from "@/lib/types";

const SAVED = "fb_setup";
/** After this long without the box reporting in, show the "no box found" help from the designs. */
const HELP_AFTER_S = 90;

type Step = 1 | 2 | 3;
interface Saved { id: string; name: string; step: Step }

/**
 * Set-up: claim the box by the codes on its label, then hand it that label and the home Wi-Fi over Bluetooth. A new box is
 * blank until this happens. Doing it again on your own box changes its Wi-Fi.
 *
 * Without Web Bluetooth (iPhones) the user joins the box's own Wi-Fi instead, which has no internet, so the page may reload
 * when they come back. The step and box id are kept in localStorage so they land where they left off.
 * The label's QR code opens /setup#id=<box id>&code=<secret>; after the # it never reaches a server log.
 */
export default function Setup() {
  const router = useRouter();
  const [step, setStep] = useState<Step>(1);
  const [id, setId] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [online, setOnline] = useState(false);
  const [signal, setSignal] = useState(false);
  const [waited, setWaited] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [restored, setRestored] = useState(false);
  const [bluetooth, setBluetooth] = useState(false);
  const [way, setWay] = useState<"bluetooth" | "hotspot">("hotspot");
  const started = useRef(false);   // effects run twice in development; the URL codes can only be read once

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const ble = canUseBluetooth();
    setBluetooth(ble);
    setWay(ble ? "bluetooth" : "hotspot");
    const q = new URLSearchParams(window.location.hash.slice(1) || window.location.search);
    if (q.has("id") || q.has("code")) {
      keepLabel({ id: q.get("id") ?? "", code: q.get("code") ?? "" });
      window.history.replaceState(null, "", "/setup"); // keep the secret out of history
    }
    if (!getToken()) return void router.replace("/login"); // the scanned label waits in this tab until they are signed in
    const label = takeLabel();
    if (label) {
      setId(label.id);
      setCode(label.code);
    } else {
      try {
        const s = JSON.parse(localStorage.getItem(SAVED) ?? "null") as Saved | null;
        if (s?.id) { setId(s.id); setName(s.name); setStep(s.step); }
      } catch { /* ignore a corrupt value */ }
    }
    setRestored(true);
  }, [router]);

  useEffect(() => {
    if (!restored) return;
    if (step === 1) localStorage.removeItem(SAVED);
    else localStorage.setItem(SAVED, JSON.stringify({ id: id.trim(), name, step } satisfies Saved));
  }, [restored, step, id, name]);

  const claim = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const r = await api<{ device_id?: string }>("/api/devices/claim", {
        method: "POST",
        body: { device_id: id.trim(), secret: code.trim(), name: name.trim() },
      });
      if (r.device_id) setId(r.device_id); // as printed, whatever capitals were typed
      setStep(2);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const toWaiting = () => { setCode(""); setOnline(false); setAttempt((n) => n + 1); setStep(3); };
  const finish = () => { localStorage.removeItem(SAVED); };

  // The box reports in ("heartbeat") as soon as it is on your Wi-Fi, whether or not the console is on.
  useEffect(() => {
    if (step !== 3 || online) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const check = async () => {
      try {
        const me = await api<Me>("/api/me");
        if (stopped) return;
        const box = me.devices.find((d) => d.id === id.trim());
        if (box?.online) { setSignal(box.signal); return setOnline(true); }
      } catch { /* keep trying */ }
      if (!stopped) timer = setTimeout(check, 5000);
    };
    check();
    return () => { stopped = true; clearTimeout(timer); };
  }, [step, online, id, attempt]);

  useEffect(() => {
    if (step !== 3 || online) return;
    setWaited(0);
    const t = setInterval(() => setWaited((w) => w + 1), 1000);
    return () => clearInterval(t);
  }, [step, online, attempt]);

  const needsHelp = step === 3 && !online && waited >= HELP_AFTER_S;

  if (!restored) return <div className="spinner page" aria-label="Loading" />;

  return (
    <SplitShell
      title={<>Set up your<br />{BOX}</>}
      blurb="A one-time setup. Connect your box to start streaming your matches."
      step={step}
      steps={3}
    >
      {step === 1 && (
        <>
          <h2>Claim your {BOX}</h2>
          <p className="muted">Type the two codes printed on the label under your box, or scan the QR code on it.</p>
          <form onSubmit={claim}>
            <label htmlFor="box-id">Box ID</label>
            <input id="box-id" required value={id} onChange={(e) => setId(e.target.value)}
              placeholder="FB-7K2M9Q" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
            <label htmlFor="box-code">Secret</label>
            <input id="box-code" required value={code} onChange={(e) => setCode(e.target.value)}
              autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="off" />
            <label htmlFor="box-name">Name (optional)</label>
            <input id="box-name" value={name} onChange={(e) => setName(e.target.value)}
              placeholder="Living room" maxLength={60} />
            {error && <p className="error" role="alert">{error}</p>}
            <button className="btn primary block" disabled={busy}>{busy ? "Checking…" : "Claim box"}</button>
          </form>
          <p className="switch"><Link href="/dashboard">Back to dashboard</Link></p>
        </>
      )}

      {step === 2 && (
        <>
          <h2>Connect your {BOX} to Wi-Fi</h2>
          <p className="muted">
            {BOX} <b>{name || id}</b> is on your account. Now give it your home Wi-Fi.
          </p>
          {way === "bluetooth" ? (
            <>
              <BoxBluetooth id={id.trim()} code={code.trim()} onDone={toWaiting} />
              <p className="switch"><button className="link" onClick={() => setWay("hotspot")}>Bluetooth not working? Use the box’s own Wi-Fi</button></p>
            </>
          ) : (
            <>
              {!bluetooth && (
                <div className="notice" role="status">
                  This browser cannot use Bluetooth (no iPhone browser can). Use the steps below, or open this page in Chrome on
                  an Android phone or a computer.
                </div>
              )}
              <ol className="steps">
                <li>Plug the box into power and wait about two minutes.</li>
                <li>
                  In your phone’s Wi-Fi settings, join the network whose name starts with <b>FastBox-</b>. For a new box the password
                  is <b>fastbox-setup</b>. If the box was set up before, it is the secret on the label.
                </li>
                <li>The box’s setup page opens by itself (or go to <b>http://10.42.0.1</b>). Enter the label’s codes if it asks, then choose your home Wi-Fi.</li>
                <li>Rejoin your normal Wi-Fi, then come back to this page. It remembers where you were.</li>
              </ol>
              <button className="btn primary block" onClick={toWaiting}>I’ve connected it</button>
              {bluetooth && <p className="switch"><button className="link" onClick={() => setWay("bluetooth")}>Use Bluetooth instead</button></p>}
            </>
          )}
          <p className="switch"><button className="link" onClick={() => setStep(1)}>Claim a different box</button></p>
        </>
      )}

      {step === 3 && !needsHelp && (
        <div className="center">
          <div className={online ? "badge-round ok" : "spinner"} aria-hidden="true">{online ? "✓" : ""}</div>
          <h2>{online ? `Your ${BOX} is online` : `Waiting for your ${BOX}…`}</h2>
          <p className="muted" role="status">
            {online ? (signal ? "It sees your console’s picture. Press Go live on the dashboard to start a match."
              : "Switch your console on and plug it into the box. Then press Go live on the dashboard.")
              : "Keep the box plugged in. It reports in as soon as it is on your Wi-Fi."}
          </p>
          {online
            ? <Link className="btn primary block" href="/dashboard" onClick={finish}>Go to dashboard</Link>
            : (
              <>
                <Link className="btn block" href="/dashboard" onClick={finish}>Do this later</Link>
                <button className="link" onClick={() => setStep(2)}>Back to Wi-Fi steps</button>
              </>
            )}
        </div>
      )}

      {needsHelp && (
        <div>
          <div className="badge-round warn" aria-hidden="true">!</div>
          <h2 className="center">No {BOX} found yet</h2>
          <p className="muted center">It has not reported in for {Math.floor(waited / 60)} min. Check these, then try again.</p>
          <div className="notice" role="status">
            <ul>
              <li>The box has power and its light is on. Give it a full minute after plugging in.</li>
              <li>The Wi-Fi password was typed right. A wrong password is the usual cause; redo the Wi-Fi steps to check.</li>
              <li>That Wi-Fi has internet.</li>
              <li>Your router is 2.4 GHz capable. Some boxes cannot join 5 GHz-only networks.</li>
            </ul>
          </div>
          <button className="btn primary block" onClick={() => { setOnline(false); setAttempt((n) => n + 1); }}>Try again</button>
          <p className="switch">
            <button className="link" onClick={() => setStep(2)}>Redo the Wi-Fi steps</button>
            {" · "}<Link href="/dashboard" onClick={finish}>Do this later</Link>
          </p>
        </div>
      )}
    </SplitShell>
  );
}
