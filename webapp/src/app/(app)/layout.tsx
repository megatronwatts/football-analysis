"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { api, clearSession, getEmail, getToken } from "@/lib/api";
import { coins } from "@/lib/format";
import type { Notes } from "@/lib/types";
import { useWallet } from "@/lib/useWallet";

const NAV = [
  { href: "/", label: "Dashboard", icon: "⌂" },
  { href: "/games", label: "Games", icon: "🎮" },
  { href: "/bets", label: "My Bets", icon: "🧾" },
  { href: "/leaderboard", label: "Leaderboard", icon: "🏆" },
  { href: "/notifications", label: "Notifications", icon: "🔔", badge: true },
  { href: "/settings", label: "Settings", icon: "⚙" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [email, setEmail] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const { wallet } = useWallet();

  useEffect(() => {
    if (!getToken()) router.replace("/login");
    else setEmail(getEmail());
  }, [router]);

  // The unread count on the bell: checked on every page change and every 30 s (bets settle in the background).
  useEffect(() => {
    if (email === null) return;
    const load = () => api<Notes>("/api/notifications?limit=1").then((n) => setUnread(n.unread.all)).catch(() => {});
    load();
    const t = setInterval(load, 30_000);
    window.addEventListener("fb:notes", load);
    return () => { clearInterval(t); window.removeEventListener("fb:notes", load); };
  }, [email, path]);

  if (email === null) return <div className="spinner page" aria-label="Loading" />;

  const logout = () => {
    clearSession();
    router.replace("/login");
  };

  return (
    <div className="shell">
      <header className="topbar">
        <Logo />
        <div className="row">
          {wallet && <Link className="pill" href="/wallet" aria-label="Wallet">🪙 {coins(wallet.balance)}</Link>}
          <ThemeToggle />
          <button className="link danger" onClick={logout}>Logout</button>
        </div>
      </header>
      <nav className="sidebar" aria-label="Main">
        <Logo />
        <ul>
          {NAV.map((n) => (
            <li key={n.href}>
              <Link href={n.href} aria-current={(n.href === "/" ? path === "/" : path.startsWith(n.href)) ? "page" : undefined}>
                <span aria-hidden="true">{n.icon}</span>{n.label}
                {n.badge && unread > 0 && <b className="dot-badge" aria-label={`${unread} unread`}>{unread > 99 ? "99+" : unread}</b>}
              </Link>
            </li>
          ))}
        </ul>
        <div className="sidebar-foot">
          <div className="wallet-card">
            <small className="muted">Wallet · play coins</small>
            <b>🪙 {wallet ? coins(wallet.balance) : "…"}</b>
            <Link className="btn primary small block" href="/wallet">{wallet?.can_claim ? "Get play coins" : "Open wallet"}</Link>
          </div>
          <div className="account">
            <div className="avatar" aria-hidden="true">{email.slice(0, 1).toUpperCase()}</div>
            <span title={email}>{email}</span>
            <ThemeToggle />
          </div>
          <button className="link danger" onClick={logout}>Logout</button>
        </div>
      </nav>
      <main className="content">{children}</main>
    </div>
  );
}
