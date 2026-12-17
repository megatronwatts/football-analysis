"use client";
import Link from "next/link";
import { use, useState } from "react";
import { notFound } from "next/navigation";
import { aapi } from "@/lib/adminApi";
import { ErrorLine, Icon, PageHead, useToast } from "@/components/admin/ui";

const GUIDES: { cat: string; title: string; body: string[] }[] = [
  { cat: "Money", title: "How to approve a withdrawal", body: ["Open Financial Operations, then Withdrawals. Pending requests are listed first.", "Check the amount, the bank and the last four digits of the account, and the bettor's ID check status. Withdrawals over the no-ID limit need a verified ID.", "Choose Approve and confirm. The money is already held from the bettor's wallet; approving asks the payment provider to send it. The status becomes Processing and turns Paid when the provider confirms.", "You cannot approve your own withdrawal."] },
  { cat: "Money", title: "How to reject a withdrawal", body: ["Choose Reject, pick a reason (or write one under Other) and confirm.", "The held money goes straight back to the bettor's wallet and they are told the reason. Rejected requests cannot be re-opened: the bettor can make a new one."] },
  { cat: "Money", title: "Resolving a payment or settlement dispute", body: ["Open Financial Operations, then Disputes, and choose Resolve.", "Uphold keeps things as they are. Refund pays the amount back to the wallet through the ledger (finance only, with a note). Escalate hands the case to compliance as a flagged account.", "Every resolution is written to the audit log with your name."] },
  { cat: "Bets", title: "Voiding a bet", body: ["Use this when a game feed was wrong or a bet should never have been accepted. Open Bets & Settlement, choose Void on the live bet and give a reason.", "The stake is refunded and the bettor is told why. A bet that has already settled cannot be voided here: use a dispute and a refund."] },
  { cat: "Safety", title: "Handling a flagged account", body: ["Accounts are flagged automatically when a payment amount does not match, or by hand from Financial Operations.", "Open Compliance & RG, then Review. Dismiss if nothing is wrong, lower their limit, or suspend. A suspended account is signed out and cannot deposit, bet or withdraw."] },
  { cat: "Safety", title: "Reviewing an ID check", body: ["Open the KYC Queue and choose Review. Compare the name and the last digits with what the user entered.", "This panel records your decision; it does not check the ID against NIN or BVN. If a rejection is needed, say why: the user sees your note."] },
  { cat: "Account", title: "Setting up your authenticator", body: ["On your first sign-in the page shows a secret and a link for your authenticator app. Add it, type the 6-digit code, and save the eight backup codes somewhere safe.", "Each backup code works once. If you lose both your phone and the codes, a super admin must reset your account."] },
];
const FAQS: [string, string][] = [
  ["Why can't I see the Financial Operations tab data?", "Money screens are limited by role. Finance, compliance and super admins can see them; support cannot."],
  ["Does approving a withdrawal pay out real money?", "Only when the server is connected to a real payment provider. Until then the sandbox provider is used and no money moves; a Sandbox button appears on processing withdrawals to play the bank's part."],
  ["Where do I see who did what?", "Compliance & RG, Audit Log. Entries are chained together so an edited or deleted row shows up as a broken chain."],
  ["I was signed out by myself, why?", "Sessions end after 8 hours, or after 60 minutes of no activity, and when you change your password."],
  ["Can I undo a refund?", "No. Refunds are ledger entries and ledger entries are never edited. If one was wrong, post a correcting adjustment and note it."],
];
const ESC: [string, string, string][] = [
  ["Suspected fraud", "Compliance Lead", "Immediate"], ["FastBox outage", "Engineering on-call", "Immediate"], ["Withdrawal over ₦500,000", "Finance Lead", "Same day"],
  ["Legal or regulatory request", "Legal team", "Within 24 hrs"], ["Media enquiry", "Communications Lead", "Within 24 hrs"],
];
const TOPICS = ["Bug", "Payments", "Account access", "Device or stream", "Other"];

const POLICY: Record<string, { title: string; note: string; points: string[] }> = {
  conduct: { title: "Admin Code of Conduct", note: "Working draft for the team. Have it reviewed by the company's counsel before treating it as binding.", points: [
    "Use the panel only for the task in front of you. Do not look up people out of curiosity.", "Never share your password, authenticator or backup codes, and never sign in for someone else.",
    "Two people handle money: you cannot approve your own withdrawal, and refunds need a written reason.", "Never promise a bettor an outcome, a refund or a limit change outside the panel.",
    "Report anything suspicious straight away, using the Escalation Matrix.", "Everything you do is recorded in the audit log under your name."] },
  data: { title: "Data Handling Policy", note: "Working draft for the team. Have it reviewed against the Nigeria Data Protection Act by counsel before treating it as binding.", points: [
    "Bank account numbers are stored encrypted and shown only as the last four digits. Do not ask for or write down full numbers.", "ID document details are limited to the name, ID type and last digits.",
    "Do not export user lists or paste user details into chat, email or other tools.", "Keep reports and notes you make free of personal details that you do not need.",
    "Access is by role: ask a super admin if you need more, and give it back when you do not.", "Report any suspected leak at once as an immediate escalation."] },
  terms: { title: "User-Facing Terms & Privacy Policy", note: "Not written yet. Terms of use and a privacy policy for a real-money betting service are legal documents and must come from a qualified lawyer licensed in Nigeria. Until they exist, do not take real deposits from the public.", points: [] },
};

export default function Topic({ params }: { params: Promise<{ topic: string }> }) {
  const { topic } = use(params);
  if (topic === "guides") return <Guides />;
  if (topic === "faqs") return <Faqs />;
  if (topic === "contact") return <Contact />;
  if (topic === "escalation") return <Escalation />;
  if (POLICY[topic]) return <Policy slug={topic} />;
  notFound();
}

const Back = () => <Link href="/admin/help" className="ad-back"><Icon name="chevron" size={14} /> Help & Legal</Link>;

function Guides() {
  const cats = ["All", ...new Set(GUIDES.map((g) => g.cat))];
  const [cat, setCat] = useState("All");
  const [open, setOpen] = useState<number | null>(null);
  const list = GUIDES.map((g, i) => ({ ...g, i })).filter((g) => cat === "All" || g.cat === cat);
  if (open !== null) {
    const g = GUIDES[open];
    return <><Back /><button type="button" className="ad-back" onClick={() => setOpen(null)}>← All guides</button><PageHead title={g.title} sub={g.cat} /><article className="ad-article">{g.body.map((p, i) => <p key={i}>{p}</p>)}</article></>;
  }
  return (
    <>
      <Back /><PageHead title="Help Center" sub="Guides for everyday admin tasks." />
      <div className="ad-chips">{cats.map((c) => <button type="button" key={c} className={c === cat ? "on" : ""} onClick={() => setCat(c)}>{c}</button>)}</div>
      <ul className="ad-guides">{list.map((g) => <li key={g.i}><button type="button" onClick={() => setOpen(g.i)}><strong>{g.title}</strong><small>{g.cat}</small><Icon name="chevron" size={16} /></button></li>)}</ul>
    </>
  );
}

function Faqs() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <><Back /><PageHead title="FAQs" sub="Quick answers." />
      <div className="ad-faq">{FAQS.map(([q, a], i) => (
        <div key={q} className={open === i ? "on" : ""}><button type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>{q}<Icon name="chevron" size={16} /></button>{open === i && <p>{a}</p>}</div>
      ))}</div></>
  );
}

function Escalation() {
  return (
    <><Back /><PageHead title="Escalation Matrix" sub="Who to contact, and how fast." />
      <div className="ad-tablewrap"><table className="ad-table"><thead><tr><th>Issue</th><th>Contact</th><th>Response time</th></tr></thead>
        <tbody>{ESC.map(([a, b, c]) => <tr key={a}><td>{a}</td><td>{b}</td><td>{c}</td></tr>)}</tbody></table></div></>
  );
}

function Contact() {
  const toast = useToast();
  const [topic, setTopic] = useState(TOPICS[0]);
  const [message, setMessage] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <><Back /><PageHead title="Contact Engineering or Support" sub="Tell us what is wrong. Your message is saved with your name and time." />
      <form className="ad-form" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setErr(null);
        try { await aapi("/api/admin/support", { method: "POST", body: { topic, message } }); setMessage(""); toast("Message sent"); } catch (er) { setErr((er as Error).message); } finally { setBusy(false); }
      }}>
        <label>Topic<select value={topic} onChange={(e) => setTopic(e.target.value)}>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select></label>
        <label>Message<span className="ad-areawrap"><textarea className="ad-area" value={message} maxLength={100} onChange={(e) => setMessage(e.target.value)} placeholder="What happened?" /><span>{message.length}/100</span></span></label>
        <p className="fine">Do not put passwords or full account numbers in a message. File attachments are not supported yet.</p>
        <ErrorLine error={err} />
        <button type="submit" className="ad-btn red" disabled={busy || message.trim().length < 5}>Send Message</button>
      </form></>
  );
}

function Policy({ slug }: { slug: string }) {
  const p = POLICY[slug];
  return (
    <><Back /><PageHead title={p.title} /><p className="ad-strip warn">{p.note}</p>
      {p.points.length > 0 && <ul className="ad-policy">{p.points.map((x) => <li key={x}>{x}</li>)}</ul>}</>
  );
}
