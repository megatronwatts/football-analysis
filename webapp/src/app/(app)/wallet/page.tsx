"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Modal } from "@/components/Modal";
import { TxRow } from "@/components/TxRow";
import { api, ApiError } from "@/lib/api";
import { coins, dayTime } from "@/lib/format";
import type { WalletItem } from "@/lib/types";
import { useWallet, walletChanged } from "@/lib/useWallet";

export default function WalletPage() {
  const { wallet, reload } = useWallet();
  const [items, setItems] = useState<WalletItem[] | null>(null);
  const [shown, setShown] = useState(true);
  const [claiming, setClaiming] = useState<"" | "working" | "done" | "early">("");
  const [error, setError] = useState("");

  const loadTx = () => api<{ items: WalletItem[] }>("/api/wallet/transactions?limit=6").then((d) => setItems(d.items)).catch((e) => setError((e as Error).message));
  useEffect(() => { loadTx(); }, []);

  const claim = async () => {
    setClaiming("working"); setError("");
    try {
      await api("/api/wallet/claim", { method: "POST" });
      setClaiming("done");
    } catch (e) {
      if (e instanceof ApiError && e.code === "too_soon") setClaiming("early");
      else { setError((e as Error).message); setClaiming(""); }
    }
    reload(); loadTx(); walletChanged();
    window.dispatchEvent(new Event("fb:notes"));
  };

  return (
    <div className="stack narrow">
      <h1>Wallet</h1>
      <section className="card balance">
        <div className="row between">
          <small className="muted">Available balance · play coins</small>
          <button className="link muted" onClick={() => setShown(!shown)} aria-pressed={!shown} aria-label={shown ? "Hide balance" : "Show balance"}>
            {shown ? "👁" : "🙈"}
          </button>
        </div>
        <p className="big-number">🪙 {wallet ? (shown ? coins(wallet.balance) : "••••") : "…"}</p>
        <small className="muted">Updated just now</small>
        <div className="row wrap">
          <button className="btn primary grow" onClick={claim} disabled={!wallet || claiming === "working"}>
            {wallet?.can_claim ? `Get ${coins(wallet.claim_amount)} play coins` : "Get play coins"}
          </button>
          <Link className="btn grow" href="/games">Browse Live Games</Link>
        </div>
        {wallet && !wallet.can_claim && wallet.next_claim_at && (
          <small className="muted">You can claim again {dayTime(wallet.next_claim_at)}.</small>
        )}
        <p className="notice small-text">
          Play coins are for fun. They have no cash value, cannot be bought with money and cannot be withdrawn.
        </p>
      </section>
      {error && <p className="error" role="alert">{error}</p>}

      <section className="stack">
        <div className="row between">
          <h2>Recent Transactions</h2>
          <Link className="link" href="/wallet/transactions">See all →</Link>
        </div>
        {items === null ? <div className="spinner" aria-label="Loading" /> : items.length === 0
          ? <p className="muted">No transactions yet.</p>
          : <ul className="plain tx-list">{items.map((t) => <TxRow key={t.id} tx={t} />)}</ul>}
      </section>

      {claiming === "done" && (
        <Modal title="Play coins" onClose={() => setClaiming("")}>
          <div className="badge-round ok" aria-hidden="true">✓</div>
          <h3 className="center">Play coins added</h3>
          <p className="muted center">They are in your wallet now. Come back tomorrow for more.</p>
          <button className="btn primary block" onClick={() => setClaiming("")}>Back to wallet</button>
        </Modal>
      )}
      {claiming === "early" && (
        <Modal title="Play coins" onClose={() => setClaiming("")}>
          <div className="badge-round warn" aria-hidden="true">!</div>
          <h3 className="center">Already claimed</h3>
          <p className="muted center">You can claim play coins once a day. Try again later.</p>
          <button className="btn primary block" onClick={() => setClaiming("")}>OK</button>
        </Modal>
      )}
    </div>
  );
}
