"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { BOX } from "@/components/Logo";
import { SplitShell } from "@/components/SplitShell";
import { api, getToken } from "@/lib/api";
import type { Session } from "@/lib/types";

/** Pairing: claim the box by the code on its label, give it Wi-Fi from its own page, wait for it. */
export default function Setup() {
  const router = useRouter();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [id, setId] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [online, setOnline] = useState(false);

  useEffect(() => { if (!getToken()) router.replace("/login"); }, [router]);

  const claim = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/devices/claim", {
        method: "POST",
        body: { device_id: id.trim(), secret: code.trim(), name: name.trim() },
      });
      setStep(2);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  // The box only asks for its analysis server once it is online and sees a picture.
  useEffect(() => {
    if (step !== 3 || online) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const check = async () => {
      try {
        const s = await api<Session>(`/api/devices/${encodeURIComponent(id.trim())}/session`);
        if (stopped) return;
        if (s.status === "starting" || s.status === "ready") return setOnline(true);
      } catch { /* keep trying */ }
      if (!stopped) timer = setTimeout(check, 5000);
    };
    check();
    return () => { stopped = true; clearTimeout(timer); };
  }, [step, online, id]);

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
          <p className="muted">Type the two codes printed on the label under your box.</p>
          <form onSubmit={claim}>
            <label htmlFor="box-id">Box ID</label>
            <input id="box-id" required value={id} onChange={(e) => setId(e.target.value)}
              placeholder="mb-1a2b3c4d" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
            <label htmlFor="box-code">Pairing code</label>
            <input id="box-code" required value={code} onChange={(e) => setCode(e.target.value)}
              autoCapitalize="none" autoCorrect="off" spellCheck={false} />
            <label htmlFor="box-name">Name (optional)</label>
            <input id="box-name" value={name} onChange={(e) => setName(e.target.value)}
              placeholder="Living room" maxLength={60} />
            {error && <p className="error" role="alert">{error}</p>}
            <button className="btn primary block" disabled={busy}>{busy ? "Checking…" : "Claim box"}</button>
          </form>
          <p className="switch"><Link href="/">Back to dashboard</Link></p>
        </>
      )}

      {step === 2 && (
        <>
          <h2>Connect your {BOX} to Wi-Fi</h2>
          <p className="muted">No app needed. The box makes its own Wi-Fi network for this.</p>
          <ol className="steps">
            <li>Plug the box into power and wait about a minute.</li>
            <li>On your phone or laptop, open Wi-Fi settings and join the box’s network.</li>
            <li>The box’s setup page opens. Choose your home Wi-Fi and enter its password.</li>
            <li>Come back to this page once your phone is on your normal Wi-Fi again.</li>
          </ol>
          <button className="btn primary block" onClick={() => setStep(3)}>I’ve connected it</button>
        </>
      )}

      {step === 3 && (
        <div className="center">
          <div className={online ? "badge-round ok" : "spinner"} aria-hidden="true">{online ? "✓" : ""}</div>
          <h2>{online ? `Your ${BOX} is online` : `Waiting for your ${BOX}…`}</h2>
          <p className="muted">
            {online ? "The analysis server is starting. It takes one to three minutes."
              : "Plug your console into the box and switch it on. It reports in once it sees a picture."}
          </p>
          {online
            ? <Link className="btn primary block" href={`/live/${encodeURIComponent(id.trim())}`}>Open live view</Link>
            : (
              <>
                <Link className="btn block" href="/">Do this later</Link>
                <button className="link" onClick={() => setStep(2)}>Back to Wi-Fi steps</button>
              </>
            )}
        </div>
      )}
    </SplitShell>
  );
}
