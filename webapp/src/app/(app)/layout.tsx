"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon, type IconName } from "@/components/Icon";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Avatar } from "@/components/bits";
import { api, clearSession, getEmail, getToken } from "@/lib/api";
import { money, MoneyProvider, useMoney } from "@/lib/money";
import type { Me, Notes } from "@/lib/types";
import { useWallet } from "@/lib/useWallet";

const NAV: { href: string; label: string; icon: IconName; badge?: boolean; desk?: boolean }[] = [
  { href: "/dashboard", label: "Dashboard", icon: "home" },
  { href: "/games", label: "Games", icon: "games" },
  { href: "/bets", label: "My Bets", icon: "bets" },
  { href: "/leaderboard", label: "Leaderboard", icon: "board" },
  { href: "/notifications", label: "Notifications", icon: "bell", badge: true, desk: true }, // on phones the bell is in the top bar
  { href: "/settings", label: "Settings", icon: "gear" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [email, setEmail] = useState<string | null>(null);
  useEffect(() => {
    if (!getToken()) router.replace(window.location.search.includes("invite=") ? `/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}` : "/login");
    else setEmail(getEmail());
  }, [router]);
  if (email === null) return <div className="spinner page" aria-label="Loading" />;
  return <MoneyProvider><Shell email={email}>{children}</Shell></MoneyProvider>;
}

function Shell({ email, children }: { email: string; children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [unread, setUnread] = useState(0);
  const [handle, setHandle] = useState("");
  const [small, setSmall] = useState(false);
  const { status, naira } = useMoney();
  const { wallet, balance, cur } = useWallet();

  useEffect(() => {
    setSmall(localStorage.getItem("fb_side") === "small");
    api<Me>("/api/me").then((m) => setHandle(m.username)).catch(() => {});
  }, []);

  // The unread count on the bell: checked on every page change and every 30 s (bets settle in the background).
  useEffect(() => {
    const load = () => api<Notes>("/api/notifications?limit=1").then((n) => setUnread(n.unread.all)).catch(() => {});
    load();
    const t = setInterval(load, 30_000);
    window.addEventListener("fb:notes", load);
    return () => { clearInterval(t); window.removeEventListener("fb:notes", load); };
  }, [path]);

  const logout = () => { clearSession(); router.replace("/login"); };
  const fold = () => { localStorage.setItem("fb_side", small ? "" : "small"); setSmall(!small); };
  const shown = balance === null ? "…" : money(balance, cur, naira);
  const badge = unread > 0 && <b className="dot-badge" aria-label={`${unread} unread`}>{unread > 99 ? "99+" : unread}</b>;

  return (
    <div className={`shell ${small ? "small" : ""}`}>
      <header className="topbar">
        <Logo />
        <div className="row">
          <Link className="wallet-pill" href="/wallet" aria-label={`Wallet, ${shown}`}>{shown}</Link>
          <ThemeToggle />
          <Link className="bell" href="/notifications" aria-label="Notifications"><Icon name="bell" />{badge}</Link>
        </div>
      </header>
      <nav className="sidebar" aria-label="Main">
        <div className="side-head"><Logo /><button type="button" className="side-fold" onClick={fold} aria-label={small ? "Widen menu" : "Narrow menu"}><Icon name="panel" /></button></div>
        <ul>
          {NAV.map((n) => (
            <li key={n.href} className={n.desk ? "desk" : ""}>
              <Link href={n.href} aria-current={path.startsWith(n.href) ? "page" : undefined} title={n.label}>
                <Icon name={n.icon} /><span>{n.label}</span>{n.badge && badge}
              </Link>
            </li>
          ))}
        </ul>
        <div className="sidebar-foot">
          <div className="wallet-card">
            <small className="muted">Wallet{naira ? "" : " · play coins"}</small>
            <b>{shown}</b>
            <Link className="btn primary small block" href={naira ? "/wallet/deposit" : "/wallet"}>{naira ? "Add Funds" : wallet?.can_claim ? "Get play coins" : "Open wallet"}</Link>
          </div>
          <div className="account">
            <Avatar name={handle || email} user={handle} size={36} />
            <span title={email}><b>{handle ? `@${handle}` : "…"}</b><small className="muted block-line">{email}</small></span>
            <ThemeToggle />
          </div>
          <button className="link danger logout" onClick={logout} aria-label="Logout"><Icon name="logout" /><span>Logout</span></button>
        </div>
      </nav>
      <main className="content">
        {naira && status?.sandbox && <p className="test-bar" role="note"><b>Test mode.</b> Balances are test Naira: no real money is taken or paid out.</p>}
        {children}
      </main>
    </div>
  );
}
