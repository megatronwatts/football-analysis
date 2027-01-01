"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import { useMoney } from "@/lib/money";

const LINKS = [
  ["Support", [["contact", "Contact Support", "Send our team a message about a specific issue."], ["faqs", "FAQs", "Quick answers to the most common questions."]]],
  ["Legal", [["terms", "Terms of Service", "The rules for using FastBet, covering betting, payments, and streaming."], ["privacy", "Privacy Policy", "What data we collect, how we use it, and the choices you have over it."],
    ["responsible-gambling", "Responsible Gambling", "Tips for betting responsibly, plus limits and breaks."]]],
] as const;

export default function Help() {
  const { naira } = useMoney();
  return (
    <>
      <h1>Help &amp; Legal</h1>
      {LINKS.map(([title, items]) => (
        <section key={title} className="stack"><h2>{title}</h2>
          {items.map(([slug, name, hint]) => <Link key={slug} className="card row between" href={`/settings/help/${slug}`}><span><b>{name}</b><small className="muted block-line">{hint}</small></span><Icon name="next" size={18} /></Link>)}</section>
      ))}
      {!naira && <section className="card"><h2>How play coins work</h2>
        <ul className="plain-list">
          <li>Every account starts with 5,000 play coins, and you can claim more once a day in your wallet.</li>
          <li>Play coins have no cash value. They can&apos;t be bought, sold or withdrawn, and no real money is involved.</li>
          <li>A bet takes its stake from your wallet straight away. A win pays back stake × odds; a loss pays nothing.</li>
        </ul></section>}
    </>
  );
}
