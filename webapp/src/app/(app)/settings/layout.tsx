"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/settings", label: "Account" },
  { href: "/settings/security", label: "Security" },
  { href: "/settings/notifications", label: "Notifications" },
  { href: "/settings/preferences", label: "Preferences" },
  { href: "/settings/streamer", label: "Streamer Settings" },
  { href: "/settings/help", label: "Help & Legal" },
];

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <div className="settings">
      <nav className="subnav" aria-label="Settings">
        {TABS.map((t) => (
          <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined}>{t.label}</Link>
        ))}
      </nav>
      <div className="stack narrow">{children}</div>
    </div>
  );
}
