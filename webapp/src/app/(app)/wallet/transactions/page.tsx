"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { DateRangeModal } from "@/components/bits";
import { CashTxRow, loadTx, type Tx } from "@/components/CashTx";
import { Icon } from "@/components/Icon";
import { PlayTransactions } from "@/components/PlayTransactions";
import { endOfDay, startOfDay } from "@/lib/format";
import { money, useMoney } from "@/lib/money";

export default function Transactions() {
  const { naira } = useMoney();
  return naira ? <NairaTransactions /> : <PlayTransactions />;
}

const monthOf = (at: number | Date) => new Date(typeof at === "number" ? at * 1000 : at).toLocaleDateString(undefined, { month: "long", year: "numeric" });

function NairaTransactions() {
  const [items, setItems] = useState<Tx[] | null>(null);
  const [q, setQ] = useState("");
  const [month, setMonth] = useState("");
  const [range, setRange] = useState({ from: "", to: "" });
  const [dates, setDates] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { loadTx().then(setItems).catch((e) => setError((e as Error).message)); }, []);
  const months = useMemo(() => { const n = new Date(); return [0, 1, 2].map((i) => monthOf(new Date(n.getFullYear(), n.getMonth() - i, 1))); }, []);
  const groups = useMemo(() => {
    const text = q.trim().toLowerCase(), out: [string, Tx[]][] = [];
    for (const t of items ?? []) {
      if (month && monthOf(t.at) !== month) continue;
      if (range.from && t.at < startOfDay(range.from) || range.to && t.at > endOfDay(range.to)) continue;
      if (text && !`${t.title} ${t.status} ${money(Math.abs(t.kobo), "NGN")}`.toLowerCase().includes(text)) continue;
      const day = new Date(t.at * 1000).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
      if (out.at(-1)?.[0] === day) out.at(-1)![1].push(t); else out.push([day, [t]]);
    }
    return out;
  }, [items, q, month, range]);
  const ranged = !!(range.from || range.to);
  const pick = (m: string) => { setMonth(m); setRange({ from: "", to: "" }); };

  return (
    <div className="stack">
      <div className="page-head"><Link href="/wallet" aria-label="Back to wallet"><Icon name="back" /></Link><h1>Transactions</h1></div>
      <div className="row wrap">
        <label className="sr-only" htmlFor="tx-search">Search transaction</label>
        <input id="tx-search" type="search" className="search" placeholder="Search transaction" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="tags scroll" role="group" aria-label="Month">
          {["", ...months].map((m) => <button key={m || "all"} className={`tag-btn ${month === m && !ranged ? "on" : ""}`} aria-pressed={month === m && !ranged} onClick={() => pick(m)}>{m || "All"}</button>)}
          <button className={`tag-btn ${ranged ? "on" : ""}`} aria-label="Choose dates" onClick={() => setDates(true)}><Icon name="calendar" size={18} /></button>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {items === null && !error && <div className="spinner" aria-label="Loading" />}
      {items && groups.length === 0 && (
        <section className="center empty"><Icon name="search" size={44} /><h2>No Transaction</h2>
          <p className="muted">Can’t find any transaction for this time frame. Please try again or make more transactions.</p>
          <Link className="btn primary" href="/games">Browse Live Games</Link></section>
      )}
      {groups.map(([day, list]) => <section key={day}><h2 className="day-heading"><span>{day}</span></h2><ul className="plain tx-list">{list.map((t) => <CashTxRow key={t.id} t={t} />)}</ul></section>)}
      {dates && <DateRangeModal from={range.from} to={range.to} action="Set Date" onClose={() => setDates(false)} onSet={(from, to) => { setRange({ from, to }); setMonth(""); setDates(false); }} />}
    </div>
  );
}
