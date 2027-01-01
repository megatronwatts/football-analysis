"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CashTxRow, loadTx, type Tx } from "@/components/CashTx";
import { Icon } from "@/components/Icon";
import { PlayWallet } from "@/components/PlayWallet";
import { money, useMoney } from "@/lib/money";
import { useWallet } from "@/lib/useWallet";

export default function WalletPage() {
  const { naira } = useMoney();
  return naira ? <NairaWallet /> : <PlayWallet />;
}

function NairaWallet() {
  const { cash } = useWallet();
  const [items, setItems] = useState<Tx[] | null>(null);
  const [shown, setShown] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => { loadTx().then(setItems).catch((e) => setError((e as Error).message)); }, []);
  return (
    <div className="stack">
      <h1 className="sr-only">Wallet</h1>
      <div className="row between">
        <div><small className="muted">Available balance</small>
          <p className="big-number">{cash ? (shown ? money(cash.balance_kobo, "NGN", true) : "₦••••••") : "…"}</p><small className="muted">Updated just now</small></div>
        <button className="link muted" onClick={() => setShown(!shown)} aria-pressed={!shown} aria-label={shown ? "Hide balance" : "Show balance"}><Icon name={shown ? "eye" : "eyeoff"} /></button>
      </div>
      {!!cash?.excluded_until && <p className="notice">You are on a break from betting until {new Date(cash.excluded_until * 1000).toLocaleDateString()}. Deposits and bets are paused.</p>}
      <div className="wallet-actions">
        <Link className="card" href="/wallet/deposit"><Icon name="deposit" size={18} /><b>Deposit Funds</b></Link>
        <Link className="card" href="/wallet/withdraw"><Icon name="withdraw" size={18} /><b>Withdraw Funds</b></Link>
      </div>
      <div className="row between"><h2>Recent Transactions</h2><Link className="link" href="/wallet/transactions">See all</Link></div>
      {error && <p className="error" role="alert">{error}</p>}
      {items === null ? (error ? null : <div className="spinner" aria-label="Loading" />) : items.length === 0 ? <NoTx />
        : <ul className="plain tx-list">{items.slice(0, 6).map((t) => <CashTxRow key={t.id} t={t} />)}</ul>}
    </div>
  );
}

function NoTx() {
  return (
    <section className="center empty"><Icon name="search" size={44} /><h2>No Transaction</h2>
      <p className="muted">Your deposits, withdrawals and bets show here.</p><Link className="btn primary" href="/games">Browse Live Games</Link></section>
  );
}
