"use client";
// The signed-in admin frame: sidebar, top bar, session check.
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { aapi, adminToken, clearAdminToken } from "@/lib/adminApi";
import { Avatar, Icon, ToastHost } from "./ui";

export type Badges = { withdrawals: number; flags: number; kyc: number; disputes: number; support: number };
export type Me = { id: string; email: string; name: string; role: string; notif_prefs: Record<string, boolean>; badges: Badges };
const MeCtx = createContext<{ me: Me; refresh: () => void } | null>(null);
export const useMe = () => {
  const v = useContext(MeCtx);
  if (!v) throw new Error("useMe outside the admin shell");
  return v;
};
export const can = (role: string, ...roles: string[]) => role === "super" || roles.includes(role);

const NAV = [
  { href: "/admin", label: "Dashboard", icon: "dashboard" },
  { href: "/admin/users", label: "Users", icon: "users" },
  { href: "/admin/streams", label: "Streams", icon: "streams" },
  { href: "/admin/financial", label: "Financial Operations", icon: "money", badge: "withdrawals" as const },
  { href: "/admin/bets", label: "Bets & Settlement", icon: "target", badge: "disputes" as const },
  { href: "/admin/devices", label: "Streamers & Devices", icon: "devices" },
  { href: "/admin/compliance", label: "Compliance & RG", icon: "shield", badge: "flags" as const },
];
const LOWER = [
  { href: "/admin/settings", label: "Settings", icon: "settings", chevron: true },
  { href: "/admin/help", label: "Help & Legal", icon: "help" },
  { href: "/admin/help/contact", label: "Support", icon: "support" },
];

function flip() {
  const root = document.documentElement;
  const next = root.dataset.theme === "light" ? "dark" : "light";
  root.dataset.theme = next;
  localStorage.setItem("fb_theme", next);
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [menu, setMenu] = useState(false);
  const [bell, setBell] = useState(false);
  const [q, setQ] = useState("");
  const bellRef = useRef<HTMLDivElement>(null);

  const refresh = () => aapi<Me>("/api/admin/me").then(setMe).catch(() => {});
  useEffect(() => {
    if (!adminToken()) { router.replace("/admin/login"); return; }
    aapi<Me>("/api/admin/me").then(setMe).catch(() => router.replace("/admin/login"));
    const t = setInterval(refresh, 60_000);
    return () => clearInterval(t);
  }, [router]);
  useEffect(() => setMenu(false), [path]);
  useEffect(() => {
    const close = (e: MouseEvent) => bellRef.current && !bellRef.current.contains(e.target as Node) && setBell(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  if (!me) return <div className="ad-boot" role="status">Checking your session…</div>;

  const active = (href: string) => (href === "/admin" ? path === "/admin" : path.startsWith(href) && !(href === "/admin/help" && path === "/admin/help/contact"));
  const total = Object.values(me.badges).reduce((a, b) => a + b, 0);
  const logout = async () => {
    await aapi("/api/admin/auth/logout", { method: "POST" }).catch(() => {});
    clearAdminToken();
    router.replace("/admin/login");
  };
  const link = (n: { href: string; label: string; icon: string; badge?: keyof Badges; chevron?: boolean }) => (
    <Link key={n.href} href={n.href} className={active(n.href) ? "on" : ""} aria-current={active(n.href) ? "page" : undefined}>
      <Icon name={n.icon} /><span>{n.label}</span>
      {n.badge && me.badges[n.badge] > 0 && <b className="ad-count">{me.badges[n.badge]}</b>}
      {n.chevron && <Icon name="chevron" size={16} />}
    </Link>
  );

  return (
    <MeCtx.Provider value={{ me, refresh }}>
      <ToastHost>
        <div className={`ad-shell ${collapsed ? "collapsed" : ""} ${menu ? "menu" : ""}`}>
          <aside className="ad-side" aria-label="Admin navigation">
            <div className="ad-brand">
              <span className="ad-logo">
                <svg width="30" height="22" viewBox="0 0 28 22" aria-hidden="true"><path d="M0 6 28 0 14 22 11.5 13 16 7 7.5 11Z" fill="#f30c2c" /></svg>
                <i>FastBet</i> <em>Admin</em>
              </span>
              <button type="button" className="ad-iconbtn ad-collapse" onClick={() => setCollapsed((c) => !c)} aria-label="Collapse the menu"><Icon name="panel" size={22} /></button>
            </div>
            <nav>{NAV.map(link)}</nav>
            <hr />
            <nav>{LOWER.map(link)}</nav>
            <button type="button" className="ad-logout" onClick={logout}><Icon name="logout" /><span>Logout</span></button>
          </aside>
          <div className="ad-main">
            <div className="ad-top">
              <button type="button" className="ad-iconbtn ad-burger" onClick={() => setMenu((m) => !m)} aria-label="Open the menu"><Icon name="menu" /></button>
              <form className="ad-search" role="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) router.push(`/admin/users?q=${encodeURIComponent(q.trim())}`); }}>
                <Icon name="search" size={18} />
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search users, tickets, bets" aria-label="Search the admin panel" maxLength={60} />
              </form>
              <div className="ad-top-right">
                <div className="ad-bellwrap" ref={bellRef}>
                  <button type="button" className="ad-iconbtn round" onClick={() => setBell((b) => !b)} aria-label={`Notifications${total ? `, ${total} waiting` : ""}`} aria-expanded={bell}>
                    <Icon name="bell" />{total > 0 && <b className="ad-dot" />}
                  </button>
                  {bell && (
                    <div className="ad-pop" role="menu">
                      <h3>Waiting for you</h3>
                      {total === 0 && <p>Nothing needs review right now.</p>}
                      {me.badges.withdrawals > 0 && <Link href="/admin/financial" role="menuitem">{me.badges.withdrawals} withdrawal{me.badges.withdrawals === 1 ? "" : "s"} awaiting approval</Link>}
                      {me.badges.flags > 0 && <Link href="/admin/compliance" role="menuitem">{me.badges.flags} flagged account{me.badges.flags === 1 ? "" : "s"}</Link>}
                      {me.badges.kyc > 0 && <Link href="/admin/compliance?tab=kyc" role="menuitem">{me.badges.kyc} ID check{me.badges.kyc === 1 ? "" : "s"} to review</Link>}
                      {me.badges.disputes > 0 && <Link href="/admin/financial?tab=disputes" role="menuitem">{me.badges.disputes} open dispute{me.badges.disputes === 1 ? "" : "s"}</Link>}
                      {me.badges.support > 0 && <Link href="/admin/help/contact" role="menuitem">{me.badges.support} support message{me.badges.support === 1 ? "" : "s"}</Link>}
                    </div>
                  )}
                </div>
                <Link href="/admin/settings" className="ad-me">
                  <Avatar name={me.name} size={42} />
                  <span><strong>@{me.name.replace(/\s+/g, "")}</strong><small>{me.email}</small></span>
                </Link>
                <button type="button" className="ad-iconbtn ad-theme" onClick={flip} aria-label="Switch light or dark"><span className="sun"><Icon name="sun" size={24} /></span><span className="moon"><Icon name="moon" size={24} /></span></button>
              </div>
            </div>
            <main className="ad-content" id="main">{children}</main>
          </div>
          {menu && <div className="ad-scrim" onClick={() => setMenu(false)} />}
        </div>
      </ToastHost>
    </MeCtx.Provider>
  );
}
