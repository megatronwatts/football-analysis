"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { useMoney } from "./money";
import type { CashWallet, Wallet } from "./types";

const EVENT = "fb:wallet";

/** Tell every open wallet display to reload (after a bet, a claim, a deposit, a settlement). */
export const walletChanged = () => window.dispatchEvent(new Event(EVENT));

/**
 * The balance in the app's currency, kept fresh: reloads on walletChanged(), and every 30 s for settlements.
 * `balance` is in play coins, or in kobo when the app runs on Naira; format it with money(balance, cur).
 */
export function useWallet() {
  const { cur, naira } = useMoney();
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [cash, setCash] = useState<CashWallet | null>(null);
  const load = useCallback(() => {
    if (naira) api<CashWallet>("/api/cash/wallet").then(setCash).catch(() => {});
    else api<Wallet>("/api/wallet").then(setWallet).catch(() => {});
  }, [naira]);
  useEffect(() => {
    load();
    window.addEventListener(EVENT, load);
    const t = setInterval(load, 30_000);
    return () => { window.removeEventListener(EVENT, load); clearInterval(t); };
  }, [load]);
  return { wallet, cash, cur, balance: naira ? cash?.balance_kobo ?? null : wallet?.balance ?? null, reload: load };
}
