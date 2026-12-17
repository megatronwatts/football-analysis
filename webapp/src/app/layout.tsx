import type { Metadata, Viewport } from "next";
import { Inter, Space_Grotesk, Unbounded } from "next/font/google";
import "./globals.css";

const body = Inter({ subsets: ["latin", "latin-ext"], variable: "--font-body" });
// The heading face of the public landing page (src/app/landing.css).
const landing = Unbounded({ subsets: ["latin", "latin-ext"], weight: ["500", "600", "700"], variable: "--font-landing" });
const display = Space_Grotesk({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  title: { default: "FastBet", template: "%s · FastBet" },
  description: "Follow your console matches live: score, possession, momentum and more.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Runs before the page paints, so a saved light/dark choice never flashes.
const theme = `try{var t=localStorage.getItem("fb_theme")||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark");document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="dark"}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${body.variable} ${display.variable} ${landing.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: theme }} /></head>
      <body>{children}</body>
    </html>
  );
}
