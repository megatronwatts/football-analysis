"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

const TABS = [
  { href: "/settings", label: "Account" },
  { href: "/settings/security", label: "Security" },
  { href: "/settings/notifications", label: "Notifications" },
  { href: "/settings/preferences", label: "Preferences" },
  { href: "/settings/betting", label: "Betting Preferences" },
  { href: "/settings/streamer", label: "Streamer Settings" },
  { href: "/settings/help", label: "Help & Legal" },
];

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const nav = useRef<HTMLElement>(null);
  // On phones the tabs are one scrolling row: keep the current one in sight.
  useEffect(() => {
    const el = nav.current, on = el?.querySelector<HTMLElement>("[aria-current]");
    if (el && on) el.scrollLeft = on.offsetLeft - el.offsetLeft - 40;
  }, [path]);
  return (
    <div className="settings">
      <nav ref={nav} className="subnav" aria-label="Settings">
        {TABS.map((t) => (
          <Link key={t.href} href={t.href} aria-current={path === t.href || (t.href !== "/settings" && path.startsWith(t.href + "/")) ? "page" : undefined}>{t.label}</Link>
        ))}
      </nav>
      <div className="stack narrow">{children}</div>
    </div>
  );
}
