"use client";

import { useState } from "react";

export type FaqItem = { q: string; a?: string };

/** Accordion. Questions whose answers are not written yet say so instead of inventing one. */
export function Faq({ items, open: first = [0, 1] }: { items: FaqItem[]; open?: number[] }) {
  const [open, setOpen] = useState<number[]>(first);
  const flip = (i: number) => setOpen((o) => (o.includes(i) ? o.filter((x) => x !== i) : [...o, i]));
  return (
    <div className="lp-faq-list">
      {items.map((it, i) => {
        const isOpen = open.includes(i);
        return (
          <div key={it.q} className={`lp-faq-item${isOpen ? " open" : ""}`}>
            <button type="button" aria-expanded={isOpen} aria-controls={`faq-${i}`} onClick={() => flip(i)}>
              <span>{it.q}</span>
              <span className="lp-faq-sign" aria-hidden="true">{isOpen ? "–" : "+"}</span>
            </button>
            {isOpen && <p id={`faq-${i}`}>{it.a ?? <span className="lp-todo">Answer coming soon.</span>}</p>}
          </div>
        );
      })}
    </div>
  );
}
