import Link from "next/link";
import { Icon, PageHead } from "@/components/admin/ui";

const SUPPORT = [
  { href: "/admin/messages", icon: "mail", title: "Messages From Users", text: "What bettors and streamers sent to support." },
  { href: "/admin/help/guides", icon: "book", title: "Help Center", text: "Step-by-step guides for everyday admin tasks." },
  { href: "/admin/help/faqs", icon: "help", title: "FAQs", text: "Quick answers to common questions." },
  { href: "/admin/help/contact", icon: "mail", title: "Contact Engineering or Support", text: "Report a problem or ask for help." },
  { href: "/admin/help/escalation", icon: "scale", title: "Escalation Matrix", text: "Who to call, and how fast, for each kind of issue." },
];
const POLICIES = [
  { href: "/admin/help/conduct", icon: "doc", title: "Admin Code of Conduct", text: "How admins handle accounts and money." },
  { href: "/admin/help/data", icon: "lock", title: "Data Handling Policy", text: "What you may see, export and keep." },
  { href: "/admin/help/terms", icon: "doc", title: "User-Facing Terms & Privacy Policy", text: "What bettors and streamers agree to." },
];

export default function HelpIndex() {
  const card = (c: (typeof SUPPORT)[number]) => (
    <Link key={c.href} href={c.href} className="ad-linkcard"><span className="dot pink"><Icon name={c.icon} size={18} /></span><div><strong>{c.title}</strong><small>{c.text}</small></div><Icon name="chevron" size={16} /></Link>
  );
  return (
    <>
      <PageHead title="Help & Legal" sub="Guides, contacts and the rules we work by." />
      <h2 className="ad-h2">Support</h2><div className="ad-linkgrid">{SUPPORT.map(card)}</div>
      <h2 className="ad-h2">Policies</h2><div className="ad-linkgrid">{POLICIES.map(card)}</div>
      <p className="ad-foot">FastBet Admin v1.4.1</p>
    </>
  );
}
