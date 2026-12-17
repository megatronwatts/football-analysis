"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { getToken } from "@/lib/api";

/** Top bar of the public page. Login goes to the existing sign-in; someone already signed in gets a way back in. */
export function LandingNav() {
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => setSignedIn(!!getToken()), []);
  return (
    <header className="lp-nav">
      <Link href="/" aria-label="FastBet home"><Logo /></Link>
      <nav aria-label="Sections">
        <a href="#how-it-works">How it Works</a>
        <a href="#live-games">Live Games</a>
        <a href="#for-streamers">For Streamers</a>
        <a href="#rewards">Rewards</a>
      </nav>
      <div className="lp-nav-end">
        <Link className="lp-btn lp-btn-red lp-btn-sm" href={signedIn ? "/dashboard" : "/login"}>{signedIn ? "Open app" : "Login"}</Link>
        <ThemeToggle />
      </div>
    </header>
  );
}
