import type { Metadata } from "next";
import "./admin.css";

export const metadata: Metadata = {
  title: { default: "FastBet Admin", template: "%s · FastBet Admin" },
  robots: { index: false, follow: false },
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <div className="ad">{children}</div>;
}
