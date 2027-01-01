"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AgeModal, AmountField, BankPicker, KycModal } from "@/components/CashParts";
import { Icon, Seal } from "@/components/Icon";
import { Modal } from "@/components/Modal";
import { api, ApiError } from "@/lib/api";
import { money, newKey, useMoney } from "@/lib/money";
import type { BankAccount, Withdrawal } from "@/lib/types";
import { useWallet, walletChanged } from "@/lib/useWallet";

export default function WithdrawPage() {
  const router = useRouter();
  const { naira, status } = useMoney();
  const { cash } = useWallet();
  const [amount, setAmount] = useState("");
  const [bank, setBank] = useState<BankAccount | null>(null);
  const [view, setView] = useState<"" | "confirm" | "sending" | "done" | "failed" | "short" | "age" | "kyc">("");
  const [error, setError] = useState("");
  const [made, setMade] = useState<Withdrawal | null>(null);
  const key = useRef("");
  useEffect(() => { if (!naira) router.replace("/wallet"); }, [naira, router]);
  const kobo = Number(amount) * 100, balance = cash?.balance_kobo ?? 0, min = status?.min_withdrawal_kobo ?? 0;

  const review = () => { setError(""); if (kobo > balance) return setView("short"); key.current = newKey(); setView("confirm"); };
  const send = async () => {
    if (!bank) return;
    setView("sending");
    try {
      setMade(await api<Withdrawal>("/api/cash/withdrawals", { method: "POST", key: key.current, body: { amount_kobo: kobo, bank_id: bank.id } }));
      setView("done"); walletChanged();
    } catch (e) {
      const code = e instanceof ApiError ? e.code : "";
      setError((e as Error).message);
      // No answer means it may have gone through: the same key is kept, so confirming again cannot send it twice.
      setView(code === "insufficient_balance" ? "short" : code === "age_unverified" ? "age" : code === "kyc_required" ? "kyc" : e instanceof ApiError && e.status === 0 ? "confirm" : "failed");
    }
  };

  return (
    <div className="stack narrow">
      <div className="page-head"><Link href="/wallet" aria-label="Back to wallet"><Icon name="back" /></Link><h1>Withdraw Funds</h1></div>
      <p className="muted">Enter the amount you want to withdraw from your wallet below.</p>
      <AmountField id="wd" label="Amount" value={amount} onChange={setAmount} />
      <p className="small-text"><span className="muted">Available balance:</span> <b>{cash ? money(balance, "NGN", true) : "…"}</b></p>
      <h2>Withdraw To</h2>
      <BankPicker value={bank} onChange={setBank} />
      {kobo > 0 && kobo < min && <p className="muted small-text">The smallest withdrawal is {money(min, "NGN")}.</p>}
      {bank && <button className="btn primary block" disabled={!kobo || kobo < min || !cash} onClick={review}>Confirm Withdrawal</button>}

      {view === "confirm" && bank && (
        <Modal title="Confirm Withdrawal" onClose={() => setView("")}>
          <dl className="facts boxed">
            <div><dt>Amount</dt><dd>{money(kobo, "NGN", true)}</dd></div><div><dt>Fee</dt><dd>₦0.00</dd></div><div><dt>You’ll receive</dt><dd>{money(kobo, "NGN", true)}</dd></div>
            <div><dt>Bank</dt><dd>{bank.bank_name}</dd></div><div><dt>Account Number</dt><dd>******{bank.account_last4}</dd></div><div><dt>Account Name</dt><dd>{bank.account_name}</dd></div>
          </dl>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="row"><button className="btn block" onClick={() => setView("")}>Cancel</button><button className="btn primary block" onClick={send}>Confirm and Withdraw</button></div>
        </Modal>
      )}
      {view === "sending" && <Modal title="In Progress" onClose={() => {}} dismissible={false}><div className="center"><div className="spinner big" /><h3>Sending Your Request</h3><p className="muted">This usually takes a few seconds.</p></div></Modal>}
      {view === "done" && made && (
        <Modal title="Withdrawal" onClose={() => router.push("/wallet")}><div className="center"><Seal tone={made.status === "paid" ? "ok" : "wait"} /><h3>{made.status === "paid" ? "Withdrawal Sent" : "Withdrawal Requested"}</h3>
          <p className="muted">{made.status === "paid" ? `Your transfer of ${money(made.amount_kobo, "NGN")} has been sent to the receiving bank.` : `We are checking your withdrawal of ${money(made.amount_kobo, "NGN")}. You get a notification once it is sent to your bank.`}</p></div>
          <Link className="btn primary block" href="/wallet">Back To Wallet</Link></Modal>
      )}
      {view === "failed" && (
        <Modal title="Withdrawal" onClose={() => setView("")}><div className="center"><Seal tone="bad" /><h3>Withdrawal Failed</h3><p className="muted">{error} Your funds are safe in your wallet.</p></div>
          <div className="row"><button className="btn block" onClick={review}>Try Again</button><Link className="btn primary block" href="/wallet">Back To Wallet</Link></div></Modal>
      )}
      {view === "short" && (
        <Modal title="Withdrawal" onClose={() => setView("")}><div className="center"><Seal tone="warn" /><h3>Insufficient Balance</h3><p className="muted">You’re trying to withdraw more than your available balance of {money(balance, "NGN", true)}.</p></div>
          <div className="row"><Link className="btn block" href="/wallet/deposit">Deposit Funds</Link><button className="btn primary block" onClick={() => setView("")}>Adjust Amount</button></div></Modal>
      )}
      {view === "age" && <AgeModal onClose={() => setView("")} onDone={send} />}
      {view === "kyc" && <KycModal status={cash?.kyc ?? ""} onClose={() => setView("")} />}
    </div>
  );
}
