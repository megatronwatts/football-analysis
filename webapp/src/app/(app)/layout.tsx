"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo, BOX } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { clearSession, getEmail, getToken } from "@/lib/api";

const NAV = [
  { href: "/", label: "Dashboard", icon: "⌂" },
  { href: "/games", label: "Games", icon: "🎮" },
  { href: "/devices", label: `My ${BOX}es`, icon: "▣" },
  { href: "/settings", label: "Settings", icon: "⚙" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) router.replace("/login");
    else setEmail(getEmail());
  }, [router]);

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
          <ThemeToggle />
          <button className="link danger" onClick={logout}>Logout</button>
        </div>
      </header>
      <nav className="sidebar" aria-label="Main">
        <Logo />
        <ul>
          {NAV.map((n) => (
            <li key={n.href}>
              <Link href={n.href} aria-current={path === n.href ? "page" : undefined}>
                <span aria-hidden="true">{n.icon}</span>{n.label}
              </Link>
            </li>
          ))}
        </ul>
        <div className="sidebar-foot">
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
