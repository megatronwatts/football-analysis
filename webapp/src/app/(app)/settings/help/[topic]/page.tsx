"use client";

import Link from "next/link";
import { notFound } from "next/navigation";
import { use, useRef, useState } from "react";
import { Icon, Seal } from "@/components/Icon";
import { LEGAL_TITLES, LegalBody } from "@/components/Legal";
import { Modal } from "@/components/Modal";
import { SafetyTools } from "@/components/SafetyTools";
import { api } from "@/lib/api";
import { asDataUrl, sizeOf, toJpeg } from "@/lib/pictures";

const TOPICS = ["Account", "Deposits and withdrawals", "Bets", "Streaming and FastBox", "Something else"];

export default function HelpTopic({ params }: { params: Promise<{ topic: string }> }) {
  const { topic } = use(params);
  const title = topic === "contact" ? "Contact Support" : LEGAL_TITLES[topic];
  if (!title) notFound();
  return (
    <>
      <div className="page-head"><Link href="/settings/help" aria-label="Back to help"><Icon name="back" /></Link><h1>{title}</h1></div>
      {topic === "contact" ? <Contact /> : <LegalBody topic={topic} />}
      {topic === "responsible-gambling" && <SafetyTools />}
    </>
  );
}

const MOST_FILES = 3, MOST_BYTES = 3_000_000;
type Attached = { name: string; data: string };

function Contact() {
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<Attached[]>([]);
  const add = async (list: FileList | null) => {
    setError(""); setBusy(true);
    const next = [...files];
    try {
      for (const f of Array.from(list ?? [])) {
        if (next.length >= MOST_FILES) throw new Error(`You can add up to ${MOST_FILES} files.`);
        const pdf = f.type === "application/pdf";
        if (!pdf && !f.type.startsWith("image/")) throw new Error("Only pictures and PDF files can be added.");
        if (pdf && f.size > MOST_BYTES) throw new Error("Together the files can be up to 3 MB.");
        const data = pdf ? await asDataUrl(f) : await toJpeg(f, 1600, false, 0.8);
        if (next.reduce((n, x) => n + sizeOf(x.data), sizeOf(data)) > MOST_BYTES) throw new Error("Together the files can be up to 3 MB.");
        next.push({ name: f.name, data });
      }
    } catch (e) { setError((e as Error).message); }
    setFiles(next); setBusy(false);
  };
  const [topic, setTopic] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const send = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try { await api("/api/support", { method: "POST", body: { topic, message, ...(files.length ? { files } : {}) } }); setSent(true); setTopic(""); setMessage(""); setFiles([]); } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  return (
    <form className="card" onSubmit={send}>
      <label htmlFor="s-topic">Topic</label>
      <select id="s-topic" required value={topic} onChange={(e) => setTopic(e.target.value)}><option value="" disabled>Select Topic</option>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select>
      <label htmlFor="s-msg">Message</label>
      <textarea id="s-msg" required minLength={5} maxLength={4000} rows={7} placeholder="Tell us what is going on..." value={message} onChange={(e) => setMessage(e.target.value)} />
      <small className="muted">{message.length}/4000. Never send us your password or a full bank account number.</small>
      <p className="field-name">Attachments (Optional)</p>
      <input ref={input} type="file" accept="image/*,application/pdf" multiple hidden onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
      {files.length > 0 && <ul className="file-list">{files.map((f, i) => <li key={i}><span>{f.name}</span><small className="muted">{Math.max(1, Math.round(sizeOf(f.data) / 1000))} KB</small>
        <button type="button" aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((_, j) => j !== i))}><Icon name="close" /></button></li>)}</ul>}
      <div><button type="button" className="btn small" disabled={busy || files.length >= MOST_FILES} onClick={() => input.current?.click()}>Add Files</button> <small className="muted">Pictures or PDF, up to {MOST_FILES}.</small></div>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="btn primary block" disabled={busy}>Send Message</button>
      {sent && <Modal title="Successful" onClose={() => setSent(false)}><div className="center"><Seal tone="ok" /><h3>Message Sent</h3><p className="muted">Your message went through. Our team will get back to you by email.</p></div><button type="button" className="btn primary block" onClick={() => setSent(false)}>Done</button></Modal>}
    </form>
  );
}
