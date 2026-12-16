import { coins, dayTime, signed } from "@/lib/format";
import type { WalletItem } from "@/lib/types";

export function TxRow({ tx }: { tx: WalletItem }) {
  const credit = tx.amount > 0;
  return (
    <li className="tx">
      <span className={`tx-icon ${credit ? "in" : "out"}`} aria-hidden="true">{credit ? "↙" : "↗"}</span>
      <span className="tx-text">
        <b>{tx.label}</b> <span className="pill ok small">{tx.status}</span>
        <small className="muted block-line">{tx.note && tx.note !== tx.label ? `${tx.note} · ` : ""}{dayTime(tx.created)}</small>
      </span>
      <b className={credit ? "won-text" : "lost-text"}>🪙 {signed(tx.amount)}</b>
      <span className="sr-only">{coins(Math.abs(tx.amount))} play coins</span>
    </li>
  );
}
