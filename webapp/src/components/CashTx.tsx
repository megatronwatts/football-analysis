"use client";

import { api } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { moneySigned } from "@/lib/money";
import type { Deposit, Withdrawal } from "@/lib/types";
import { Icon } from "./Icon";

export interface Tx { id: string; title: string; status: "Completed" | "Pending" | "Failed"; kobo: number; at: number; note?: string }

/** One list of everything that touched the Naira wallet: bank transfers with their status, and bets from the ledger. */
export async function loadTx(): Promise<Tx[]> {
  const [d, w, l] = await Promise.all([
    api<{ items: Deposit[] }>("/api/cash/deposits"), api<{ items: Withdrawal[] }>("/api/cash/withdrawals"),
    api<{ items: { id: string; kind: string; memo: string; amount_kobo: number; created: number }[] }>("/api/cash/transactions?limit=300"),
  ]);
  const bets: Record<string, string> = { bet_stake: "Bet Placed", stake: "Bet Placed", bet_won: "Bet Won", bet_win: "Bet Won", bet_void: "Bet Refunded", bet_refund: "Bet Refunded", adjust: "Adjustment", adjustment: "Adjustment" };
  return [
    ...d.items.map((x): Tx => ({ id: x.id, title: "Bank Deposit", status: x.status === "succeeded" ? "Completed" : x.status === "failed" ? "Failed" : "Pending", kobo: x.amount_kobo, at: x.created })),
    ...w.items.map((x): Tx => ({ id: x.id, title: `Withdrawal to ${x.bank_name}`, kobo: -x.amount_kobo, at: x.created, note: x.reason || `****${x.account_last4}`,
      status: x.status === "paid" ? "Completed" : x.status === "pending" || x.status === "processing" ? "Pending" : "Failed" })),
    ...l.items.filter((x) => bets[x.kind]).map((x): Tx => ({ id: x.id, title: bets[x.kind], status: "Completed", kobo: x.amount_kobo, at: x.created })),
  ].sort((a, b) => b.at - a.at);
}

export function CashTxRow({ t }: { t: Tx }) {
  const tone = t.status === "Completed" ? "ok" : t.status === "Pending" ? "warn" : "bad";
  return (
    <li className="tx">
      <span className="tx-icon"><Icon name={t.kobo > 0 ? "deposit" : "withdraw"} size={16} /></span>
      <span className="tx-text"><b>{t.title}</b> <span className={`pill small ${tone}`}>{t.status}</span>
        <small className="muted block-line">{dayTime(t.at)}{t.note ? ` · ${t.note}` : ""}</small></span>
      <b className={t.status === "Failed" ? "muted" : t.kobo > 0 ? "won-text" : "lost-text"}>{moneySigned(t.kobo, "NGN", true)}</b>
    </li>
  );
}
