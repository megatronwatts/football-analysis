"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { DateRangeModal } from "@/components/bits";
import { TxRow } from "@/components/TxRow";
import { api } from "@/lib/api";
import { endOfDay, startOfDay } from "@/lib/format";
import type { WalletItem } from "@/lib/types";

const MONTHS = 3;

function monthTabs() {
  const now = new Date();
  return Array.from({ length: MONTHS }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const end = new Date(d.getFullYear(), d.getMonth() + 1, 0, 23, 59, 59);
    return { key: `${d.getFullYear()}-${d.getMonth()}`, label: d.toLocaleDateString(undefined, { month: "long", year: "numeric" }),
      since: Math.floor(d.getTime() / 1000), until: Math.floor(end.getTime() / 1000) };
  });
}

export default function Transactions() {
  const router = useRouter();
  const months = useMemo(monthTabs, []);
  const [month, setMonth] = useState("all");
  const [range, setRange] = useState({ from: "", to: "" });
  const [dates, setDates] = useState(false);
  const [q, setQ] = useState("");
  const [items, setItems] = useState<WalletItem[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const p = new URLSearchParams({ limit: "500" });
    const m = months.find((x) => x.key === month);
    const since = range.from ? startOfDay(range.from) : m?.since;
    const until = range.to ? endOfDay(range.to) : m?.until;
    if (since) p.set("since", String(since));
    if (until) p.set("until", String(until));
    if (q.trim()) p.set("q", q.trim());
    let stop = false;
    const t = setTimeout(() => {
      api<{ items: WalletItem[] }>(`/api/wallet/transactions?${p}`).then((d) => { if (!stop) { setItems(d.items); setError(""); } })
        .catch((e) => { if (!stop) setError((e as Error).message); });
    }, 250);
    return () => { stop = true; clearTimeout(t); };
  }, [month, range, q, months]);

  const groups = useMemo(() => {
    const out: [string, WalletItem[]][] = [];
    for (const t of items ?? []) {
      const g = new Date(t.created * 1000).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
      if (out.length && out[out.length - 1][0] === g) out[out.length - 1][1].push(t); else out.push([g, [t]]);
    }
    return out;
  }, [items]);

  return (
    <div className="stack narrow">
      <div className="row wrap">
        <button className="link" onClick={() => router.back()} aria-label="Back">‹ Back</button>
        <h1>Transactions</h1>
      </div>
      <div className="row wrap">
        <label className="sr-only" htmlFor="tx-search">Search transaction</label>
        <input id="tx-search" type="search" className="search" placeholder="Search transaction" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="chips" role="group" aria-label="Month">
          <button className={`chip ${month === "all" ? "on" : ""}`} aria-pressed={month === "all"} onClick={() => { setMonth("all"); setRange({ from: "", to: "" }); }}>All</button>
          {months.map((m) => (
            <button key={m.key} className={`chip ${month === m.key ? "on" : ""}`} aria-pressed={month === m.key}
              onClick={() => { setMonth(m.key); setRange({ from: "", to: "" }); }}>{m.label}</button>
          ))}
          <button className={`chip ${range.from || range.to ? "on" : ""}`} aria-label="Choose dates" onClick={() => setDates(true)}>📅</button>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {items === null && !error && <div className="spinner" aria-label="Loading" />}
      {items && items.length === 0 && (
        <section className="card center empty">
          <div className="empty-icon" aria-hidden="true">🔍</div>
          <h2>No Transaction</h2>
          <p className="muted">Can&apos;t find any transaction for this time frame. Please try again or place more bets.</p>
          <Link className="btn primary" href="/games">Browse Live Games</Link>
        </section>
      )}
      {groups.map(([day, list]) => (
        <section key={day}>
          <h2 className="day-heading"><span>{day}</span></h2>
          <ul className="plain tx-list">{list.map((t) => <TxRow key={t.id} tx={t} />)}</ul>
        </section>
      ))}
      {dates && (
        <DateRangeModal from={range.from} to={range.to} action="Set Date" onClose={() => setDates(false)}
          onSet={(from, to) => { setRange({ from, to }); setMonth("all"); setDates(false); }} />
      )}
    </div>
  );
}
