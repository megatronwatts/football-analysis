"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AgeModal, AmountField } from "@/components/CashParts";
import { Icon, Seal } from "@/components/Icon";
import { Modal } from "@/components/Modal";
import { api, ApiError } from "@/lib/api";
import { money, newKey, useMoney } from "@/lib/money";
import type { Deposit } from "@/lib/types";
import { walletChanged } from "@/lib/useWallet";

/** The amount first (the transfer is matched to it), then the account to pay into, then waiting for the bank. */
export default function DepositPage() {
  const router = useRouter();
  const { naira, status } = useMoney();
  const [amount, setAmount] = useState("");
  const [dep, setDep] = useState<Deposit | null>(null);
  const [view, setView] = useState<"" | "age" | "pending" | "done" | "failed">("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState("");
  const key = useRef({ amount: "", key: "" });
  useEffect(() => { if (!naira) router.replace("/wallet"); }, [naira, router]);

  const start = async () => {
    setError(""); setBusy(true);
    if (key.current.amount !== amount) key.current = { amount, key: newKey() };
    try { setDep(await api<Deposit>("/api/cash/deposits", { method: "POST", key: key.current.key, body: { amount_kobo: Number(amount) * 100 } })); setView(""); }
    catch (e) {
      if (e instanceof ApiError && e.code === "age_unverified") setView("age"); else setError((e as Error).message);
      if (e instanceof ApiError && e.status) key.current = { amount: "", key: "" };
    }
    setBusy(false);
  };
  const check = async (id: string) => {
    try {
      const d = await api<Deposit>(`/api/cash/deposits/${id}`);
      setView(d.status === "succeeded" ? "done" : d.status === "failed" ? "failed" : "pending");
      if (d.status === "succeeded") { walletChanged(); window.dispatchEvent(new Event("fb:notes")); }
    } catch (e) { setError((e as Error).message); }
  };
  const sent = async () => {
    if (!dep) return;
    setView("pending");
    // Test mode has no bank to hear from, so the server is asked to play its part.
    if (status?.test_deposits) await api("/api/cash/sandbox/complete-deposit", { method: "POST", body: { deposit_id: dep.id } }).catch(() => {});
    check(dep.id);
  };
  const waiting = view === "pending" ? dep?.id : "";
  useEffect(() => { if (!waiting) return; const t = setInterval(() => check(waiting), 10_000); return () => clearInterval(t); }, [waiting]);
  const copy = (what: string, v: string) => navigator.clipboard.writeText(v).then(() => { setCopied(what); setTimeout(() => setCopied(""), 2500); }).catch(() => {});
  const again = () => { setDep(null); key.current = { amount: "", key: "" }; setView(""); };
  const row = (label: string, v: string, canCopy = false) => (
    <div className="detail-row"><span><small className="muted block-line">{label}</small><b>{v}</b></span>{canCopy && <button className="link muted" aria-label={`Copy ${label.toLowerCase()}`} onClick={() => copy(label, v)}><Icon name={copied === label ? "check" : "copy"} /></button>}</div>
  );

  return (
    <div className="stack narrow">
      {copied && <div className="toast" role="status"><b>Copied Successfully</b></div>}
      <div className="page-head"><Link href="/wallet" aria-label="Back to wallet"><Icon name="back" /></Link><h1>Deposit Funds</h1></div>
      {!dep ? (
        <>
          <p className="muted">Enter the amount you want to add. We then show you the account to transfer it to.</p>
          <AmountField id="dep" label="Amount you’re sending" value={amount} onChange={setAmount} />
          {status && <p className="muted small-text">From {money(status.min_deposit_kobo, "NGN")} to {money(status.max_deposit_kobo, "NGN")} per transfer.</p>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block" disabled={!Number(amount) || busy} onClick={start}>{busy ? "Please wait…" : "Continue"}</button>
        </>
      ) : (
        <>
          <p className="muted">Transfer exactly {money(dep.amount_kobo, "NGN")} to the account below. We’ll credit your wallet once it clears.</p>
          {dep.transfer && <section className="card">{row("Bank Name", dep.transfer.bank_name)}{row("Account Number", dep.transfer.account_number, true)}{row("Account Name", dep.transfer.account_name)}{row("Reference", dep.transfer.reference, true)}{row("Amount", money(dep.amount_kobo, "NGN", true))}</section>}
          {status?.sandbox && <p className="notice small-text">Test mode: do not send any money. This account is made up. Press the button and the test deposit is credited.</p>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block" onClick={sent}>I’ve Sent the Transfer</button>
          <button className="link" onClick={again}>Change the amount</button>
          <p className="muted small-text">Deposits are usually confirmed within 5 to 15 minutes during banking hours.</p>
        </>
      )}
      {view === "age" && <AgeModal onClose={() => setView("")} onDone={start} />}
      {view === "pending" && dep && (
        <Modal title="Deposit" onClose={() => setView("")}><div className="center"><Seal tone="wait" /><h3>Confirming Your Transfer</h3><p className="muted">Your transaction is pending as we are confirming your transfer.</p></div>
          <div className="row"><button className="btn block" onClick={() => check(dep.id)}>Check Status Again</button><Link className="btn primary block" href="/wallet">Back To Wallet</Link></div></Modal>
      )}
      {view === "done" && dep && (
        <Modal title="Deposit" onClose={() => router.push("/wallet")}><div className="center"><Seal tone="ok" /><h3>Deposit Confirmed</h3><p className="muted">Your deposit of {money(dep.amount_kobo, "NGN")} has been confirmed and the funds added to your wallet.</p></div>
          <Link className="btn primary block" href="/wallet">Back To Wallet</Link></Modal>
      )}
      {view === "failed" && (
        <Modal title="Deposit" onClose={again}><div className="center"><Seal tone="bad" /><h3>Deposit Failed</h3><p className="muted">Unfortunately, your transaction didn’t go through. Please try again.</p></div>
          <div className="row"><button className="btn block" onClick={again}>Try Again</button><Link className="btn primary block" href="/wallet">Back To Wallet</Link></div></Modal>
      )}
    </div>
  );
}
