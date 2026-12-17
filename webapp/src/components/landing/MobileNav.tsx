"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { getToken } from "@/lib/api";

/** Phone top bar: logo, Login, theme toggle and a menu button that opens the section links. */
export function MobileNav() {
  const [signedIn, setSignedIn] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => setSignedIn(!!getToken()), []);
  const close = () => setOpen(false);
  return (
    <header className="mp-nav">
      <Link href="/" aria-label="FastBet home" onClick={close}><Logo /></Link>
      <div className="mp-nav-end">
        <Link className="mp-btn mp-btn-red mp-btn-sm" href={signedIn ? "/dashboard" : "/login"}>{signedIn ? "Open app" : "Login"}</Link>
        <ThemeToggle />
        <button type="button" className="mp-burger" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen(!open)}>
          <i /><i /><i />
        </button>
      </div>
      {open && (
        <nav className="mp-menu" aria-label="Sections">
          <a href="#mp-how" onClick={close}>How it works</a>
          <a href="#mp-games" onClick={close}>Games</a>
          <a href="#mp-device" onClick={close}>FastBox</a>
          <a href="#mp-streamers" onClick={close}>For streamers</a>
          <a href="#mp-rewards" onClick={close}>Rewards</a>
          <a href="#mp-faq" onClick={close}>FAQ</a>
        </nav>
      )}
    </header>
  );
}
