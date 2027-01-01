"use client";

import Link from "next/link";
import { notFound } from "next/navigation";
import { use, useState } from "react";
import { Icon, Seal } from "@/components/Icon";
import { LEGAL_TITLES, LegalBody } from "@/components/Legal";
import { Modal } from "@/components/Modal";
import { SafetyTools } from "@/components/SafetyTools";
import { api } from "@/lib/api";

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

function Contact() {
  const [topic, setTopic] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const send = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try { await api("/api/support", { method: "POST", body: { topic, message } }); setSent(true); setTopic(""); setMessage(""); } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  return (
    <form className="card" onSubmit={send}>
      <label htmlFor="s-topic">Topic</label>
      <select id="s-topic" required value={topic} onChange={(e) => setTopic(e.target.value)}><option value="" disabled>Select Topic</option>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select>
      <label htmlFor="s-msg">Message</label>
      <textarea id="s-msg" required minLength={5} maxLength={4000} rows={7} placeholder="Tell us what is going on..." value={message} onChange={(e) => setMessage(e.target.value)} />
      <small className="muted">{message.length}/4000. Never send us your password or a full bank account number.</small>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="btn primary block" disabled={busy}>Send Message</button>
      {sent && <Modal title="Successful" onClose={() => setSent(false)}><div className="center"><Seal tone="ok" /><h3>Message Sent</h3><p className="muted">Your message went through. Our team will get back to you by email.</p></div><button type="button" className="btn primary block" onClick={() => setSent(false)}>Done</button></Modal>}
    </form>
  );
}
