"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { BetCard } from "@/components/BetCard";
import { DateRangeModal } from "@/components/bits";
import { BetModal } from "@/components/BetModal";
import { api } from "@/lib/api";
import { endOfDay, groupByDay, startOfDay } from "@/lib/format";
import { money, useMoney } from "@/lib/money";
import type { BetsResponse } from "@/lib/types";

type Tab = "all" | "settled" | "active";

export default function MyBets() {
  const { cur } = useMoney();
  const [tab, setTab] = useState<Tab>("all");
  const [range, setRange] = useState({ from: "", to: "" });
  const [dates, setDates] = useState(false);
  const [data, setData] = useState<BetsResponse | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState("");

  useEffect(() => {
    const q = new URLSearchParams({ status: tab, currency: cur });
    if (range.from) q.set("since", String(startOfDay(range.from)));
    if (range.to) q.set("until", String(endOfDay(range.to)));
    let stop = false;
    const load = () => api<BetsResponse>(`/api/bets?${q}`)
      .then((d) => { if (!stop) { setData(d); setError(""); } }).catch((e) => { if (!stop) setError((e as Error).message); });
    load();
    const t = setInterval(load, 15_000); // open bets settle in the background
    return () => { stop = true; clearInterval(t); };
  }, [tab, range, cur]);

  const tabs: [Tab, string, number | undefined][] = [
    ["all", "All Bets", data?.counts.all], ["settled", "Settled Bets", data?.counts.settled], ["active", "Active Bets", data?.counts.active],
  ];
  const filtered = !!(range.from || range.to);

  return (
    <div className="stack">
      <div className="row between wrap">
        <h1>My Bets</h1>
        <div className="row wrap">
          <div className="chips" role="group" aria-label="Show">
            {tabs.map(([k, label, n]) => (
              <button key={k} className={`chip ${tab === k ? "on" : ""}`} aria-pressed={tab === k} onClick={() => setTab(k)}>
                {label}{n !== undefined && <> · {n}</>}
              </button>
            ))}
          </div>
          <button className={`chip ${filtered ? "on" : ""}`} aria-label="Choose dates" onClick={() => setDates(true)}>📅</button>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <div className="spinner" aria-label="Loading" />}

      {data && (
        <>
          <dl className="summary-row">
            <div><dd>{money(data.summary.wagered, cur)}</dd><dt>Wagered</dt></div>
            <div><dd className="won-text">{money(data.summary.won, cur)}</dd><dt>Won</dt></div>
            <div><dd>{data.summary.win_rate}%</dd><dt>Win Rate</dt></div>
          </dl>
          {data.bets.length === 0 ? (
            <section className="card center empty">
              <div className="empty-icon" aria-hidden="true">💰</div>
              <h2>{data.counts.all === 0 && !filtered ? "No Bets Yet" : "No bets here"}</h2>
              <p className="muted">
                {data.counts.all === 0 && !filtered ? "You haven't placed any bets yet. Join a live game and place your first bet to get started."
                  : "Nothing matches this view. Try another tab or clear the dates."}
              </p>
              <Link className="btn primary" href="/games">Browse Live Games</Link>
            </section>
          ) : groupByDay(data.bets, (b) => b.placed_at).map(([day, bets]) => (
            <section key={day} className="stack">
              <h2 className="day-heading"><span>{day}</span></h2>
              {bets.map((b) => <BetCard key={b.id} bet={b} onOpen={() => setOpen(b.id)} />)}
            </section>
          ))}
        </>
      )}

      {dates && (
        <DateRangeModal from={range.from} to={range.to} action="View Bets" onClose={() => setDates(false)}
          onSet={(from, to) => { setRange({ from, to }); setDates(false); }} />
      )}
      {open && <BetModal id={open} onClose={() => setOpen("")} />}
    </div>
  );
}
