"use client";

import { useState } from "react";
import { Icon } from "./Icon";

/** A link with a copy button, and the share targets that accept a plain web link. */
export function ShareLink({ url, text, label = "Your Live Link" }: { url: string; text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 2500); } catch { /* no permission: the link can still be selected */ } };
  const u = encodeURIComponent(url), t = encodeURIComponent(text);
  const canShare = typeof navigator !== "undefined" && "share" in navigator;
  return (
    <div className="share-link">
      <b>{label}</b>
      <div className="copy-row"><span>{url}</span><button type="button" onClick={copy} aria-label="Copy link"><Icon name={copied ? "check" : "copy"} /></button></div>
      <span className="sr-only" role="status">{copied ? "Copied" : ""}</span>
      <div className="share-to"><span className="muted small-text">Share to</span>
        <a href={`https://wa.me/?text=${t}%20${u}`} target="_blank" rel="noreferrer">WhatsApp</a>
        <a href={`https://www.facebook.com/sharer/sharer.php?u=${u}`} target="_blank" rel="noreferrer">Facebook</a>
        <a href={`https://twitter.com/intent/tweet?text=${t}&url=${u}`} target="_blank" rel="noreferrer">X</a>
        {canShare && <button type="button" onClick={() => navigator.share({ url, text }).catch(() => {})}>More…</button>}
      </div>
    </div>
  );
}
