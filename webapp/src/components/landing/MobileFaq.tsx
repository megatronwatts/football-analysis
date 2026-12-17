"use client";

import { useState } from "react";

type Item = { q: string; a?: string };

/** Phone FAQ: a list with a red plus / minus. The first two start open. Unwritten answers say so. */
export function MobileFaq({ items }: { items: Item[] }) {
  const [open, setOpen] = useState<Set<number>>(new Set([0, 1]));
  const flip = (i: number) => setOpen((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; });
  return (
    <div className="mp-faq-list">
      {items.map((it, i) => (
        <div key={it.q} className={`mp-faq-item${open.has(i) ? " open" : ""}`}>
          <button type="button" aria-expanded={open.has(i)} onClick={() => flip(i)}>
            <span>{it.q}</span><i aria-hidden="true" />
          </button>
          {open.has(i) && (it.a ? <p>{it.a}</p> : <p><span className="mp-todo">Answer coming soon.</span></p>)}
        </div>
      ))}
    </div>
  );
}
