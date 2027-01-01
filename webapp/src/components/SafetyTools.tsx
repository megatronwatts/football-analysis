"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { money, useMoney } from "@/lib/money";
import type { CashWallet } from "@/lib/types";
import { Modal } from "./Modal";

const FIELDS = [["daily_deposit_kobo", "Daily deposit limit"], ["weekly_deposit_kobo", "Weekly deposit limit"], ["daily_stake_kobo", "Daily betting limit"]] as const;
const BREAKS: [number, string][] = [[1, "1 day"], [7, "7 days"], [30, "30 days"], [90, "90 days"], [180, "6 months"], [365, "1 year"], [1825, "5 years"]];

/** Limits and breaks. Only shown when Naira is on. */
export function SafetyTools() {
  const { naira } = useMoney();
  const [w, setW] = useState<CashWallet | null>(null);
  const [v, setV] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [days, setDays] = useState(7);
  const [ask, setAsk] = useState(false);
  const load = () => api<CashWallet>("/api/cash/wallet").then((x) => {
    setW(x); setV(Object.fromEntries(FIELDS.map(([k]) => [k, x.limits[k] ? String(Math.round(x.limits[k]! / 100)) : ""])));
  }).catch((e) => setMsg((e as Error).message));
  useEffect(() => { if (naira) load(); }, [naira]);
  if (!naira) return null;
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const body = Object.fromEntries(FIELDS.filter(([k]) => v[k] && Number(v[k]) * 100 !== w?.limits[k]).map(([k]) => [k, Number(v[k]) * 100]));
    if (!Object.keys(body).length) return setMsg("Nothing to change.");
    try { await api("/api/cash/limits", { method: "PUT", body }); await load(); setMsg("Saved. A lower limit works at once; a higher one starts after the waiting time."); } catch (err) { setMsg((err as Error).message); }
  };
  const rest = async () => {
    try { await api("/api/cash/self-exclude", { method: "POST", body: { days } }); await load(); setMsg("Your break has started."); } catch (e) { setMsg((e as Error).message); }
    setAsk(false);
  };
  const pending = w?.limits.pending;
  return (
    <>
      <section className="card"><h2>Your Limits</h2>
        <form onSubmit={save}>
          {FIELDS.map(([k, label]) => <div key={k}><label htmlFor={k}>{label}</label><div className="naira-field"><span aria-hidden="true">₦</span>
            <input id={k} inputMode="numeric" placeholder="No limit set" disabled={!w} value={v[k] ? Number(v[k]).toLocaleString("en-US") : ""} onChange={(e) => setV({ ...v, [k]: e.target.value.replace(/\D/g, "").slice(0, 10) })} /></div></div>)}
          {pending && w?.limits.pending_effective && <p className="notice small-text">Starting {dayTime(w.limits.pending_effective)}: {FIELDS.filter(([k]) => pending[k]).map(([k, l]) => `${l.toLowerCase()} ${money(pending[k], "NGN")}`).join(", ")}.</p>}
          <button className="btn small" disabled={!w}>Save Limits</button>
        </form></section>
      <section className="card"><h2>Take a Break</h2>
        {w?.excluded_until ? <p className="muted">You are on a break until {dayTime(w.excluded_until)}. Deposits and bets are paused; you can still withdraw.</p> : <>
          <p className="muted">Deposits and bets stop for the time you choose. It cannot be cut short. You can still withdraw.</p>
          <div className="tags" role="group" aria-label="Length of break">{BREAKS.map(([d, l]) => <button key={d} type="button" className={`tag-btn ${days === d ? "on" : ""}`} aria-pressed={days === d} onClick={() => setDays(d)}>{l}</button>)}</div>
          <button className="btn small danger" disabled={!w} onClick={() => setAsk(true)}>Start Break</button></>}
      </section>
      {msg && <p className="muted" role="status">{msg}</p>}
      {ask && <Modal title="Start Your Break" onClose={() => setAsk(false)}><p className="muted">You will not be able to deposit or bet for {BREAKS.find((b) => b[0] === days)?.[1]}. This cannot be undone.</p>
        <div className="row"><button className="btn block" onClick={() => setAsk(false)}>Cancel</button><button className="btn primary block" onClick={rest}>Yes, Start Break</button></div></Modal>}
    </>
  );
}
