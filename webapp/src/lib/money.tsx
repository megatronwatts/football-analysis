"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api";

/** PLAY = play coins (whole numbers). NGN = Naira, always held in kobo (1 naira = 100 kobo), as the API sends it. */
export type Currency = "PLAY" | "NGN";
export interface CashStatus {
  enabled: boolean; sandbox: boolean; test_deposits?: boolean; min_deposit_kobo: number; max_deposit_kobo: number; min_withdrawal_kobo: number;
  min_stake_kobo: number; max_stake_kobo: number;
}

const group = (n: number, digits: number) => n.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** "₦1,850", "₦24,500.50" (exact = always two decimals), or "🪙 1,850" for play coins. */
export function money(n: number, currency: string = "PLAY", exact = false): string {
  if (currency !== "NGN") return `🪙 ${group(Math.round(n), 0)}`;
  return `₦${group(n / 100, exact || n % 100 !== 0 ? 2 : 0)}`;
}
export const moneySigned = (n: number, currency?: string, exact?: boolean) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${money(Math.abs(n), currency, exact)}`;
/** "₦3.2M", "₦620K": tables and podiums. */
export function moneyShort(n: number, currency: string = "PLAY"): string {
  const v = currency === "NGN" ? n / 100 : n;
  const s = v >= 1_000_000 ? `${+(v / 1_000_000).toFixed(1)}M` : v >= 10_000 ? `${Math.round(v / 1000)}K` : group(Math.round(v), 0);
  return `${currency === "NGN" ? "₦" : "🪙 "}${s}`;
}

interface Money { cur: Currency; status: CashStatus | null; naira: boolean }
const Ctx = createContext<Money>({ cur: "PLAY", status: null, naira: false });
export const useMoney = () => useContext(Ctx);

/** The whole app uses Naira when the server has it switched on (CASH_ENABLED), otherwise play coins as before. */
export function MoneyProvider({ children }: { children: React.ReactNode }) {
  const [m, setM] = useState<Money | null>(null);
  useEffect(() => {
    api<CashStatus>("/api/cash/status")
      .then((status) => setM({ status, naira: status.enabled, cur: status.enabled ? "NGN" : "PLAY" }))
      .catch(() => setM({ status: null, naira: false, cur: "PLAY" }));
  }, []);
  if (!m) return <div className="spinner page" aria-label="Loading" />;
  return <Ctx.Provider value={m}>{children}</Ctx.Provider>;
}

/** One key per attempt: sending the same request again after a dropped connection can never charge twice. */
export const newKey = () => crypto.randomUUID();
