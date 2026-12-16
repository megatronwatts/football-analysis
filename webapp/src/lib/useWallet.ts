"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Wallet } from "./types";

const EVENT = "fb:wallet";

/** Tell every open wallet display to reload (after a bet, a claim, a settlement). */
export const walletChanged = () => window.dispatchEvent(new Event(EVENT));

/** The play-coin balance, kept fresh: reloads on walletChanged(), and every 30 s for settlements. */
export function useWallet() {
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const load = useCallback(() => { api<Wallet>("/api/wallet").then(setWallet).catch(() => {}); }, []);
  useEffect(() => {
    load();
    window.addEventListener(EVENT, load);
    const t = setInterval(load, 30_000);
    return () => { window.removeEventListener(EVENT, load); clearInterval(t); };
  }, [load]);
  return { wallet, reload: load };
}
