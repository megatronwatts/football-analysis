"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useMoney } from "@/lib/money";
import { Icon } from "./Icon";
import { ShareLink } from "./ShareLink";

interface Referral { code: string; joined: number; earned: number; reward: number }

export function InviteFriends() {
  const { naira } = useMoney();
  const [r, setR] = useState<Referral | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { api<Referral>("/api/me/referral").then(setR).catch((e) => setError((e as Error).message)); }, []);
  const copy = async () => { try { await navigator.clipboard.writeText(r!.code); setCopied(true); setTimeout(() => setCopied(false), 2500); } catch { /* it can still be selected */ } };
  return (
    <section className="card">
      <h2>Invite Friends</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {r && <>
        <p className="muted small-text">{naira ? "Share your code with friends who are 18 or older." : `Share your code with friends who are 18 or older. When a friend places a first bet, you both get ${r.reward.toLocaleString("en-US")} play coins.`}</p>
        <div className="share-link"><b>Your Referral Code</b>
          <div className="copy-row"><span className="code">{r.code}</span><button type="button" onClick={copy} aria-label="Copy code"><Icon name={copied ? "check" : "copy"} /></button></div>
          <span className="sr-only" role="status">{copied ? "Copied" : ""}</span></div>
        <ShareLink url={`${window.location.origin}/signup?ref=${r.code}`} text="Join me on FastBet" label="Your Invite Link" />
        <p className="muted small-text">{r.joined === 0 ? "Nobody has joined with your code yet." : `${r.joined} ${r.joined === 1 ? "friend has" : "friends have"} joined with your code.`}
          {!naira && r.earned > 0 && ` You earned ${r.earned.toLocaleString("en-US")} play coins.`}</p>
      </>}
    </section>
  );
}
