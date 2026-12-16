"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { BOX } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { clearSession, getEmail } from "@/lib/api";
import { useBoxes } from "@/lib/useBoxes";

export default function Settings() {
  const router = useRouter();
  const { boxes } = useBoxes(false);
  const email = getEmail();

  const logout = () => {
    clearSession();
    router.replace("/login");
  };

  return (
    <div className="stack narrow">
      <h1>Settings</h1>

      <section className="card">
        <h2>Account</h2>
        <div className="row">
          <div className="avatar" aria-hidden="true">{email.slice(0, 1).toUpperCase()}</div>
          <div>
            <b>{email}</b>
            <small className="muted block-line">Signed in on this device</small>
          </div>
        </div>
        <button className="btn danger small" onClick={logout}>Log out</button>
      </section>

      <section className="card">
        <div className="row between">
          <div>
            <h2>Appearance</h2>
            <p className="muted">Light or dark. Your choice is remembered on this device.</p>
          </div>
          <ThemeToggle />
        </div>
      </section>

      <section className="card">
        <div className="row between wrap">
          <div>
            <h2>My {BOX}es</h2>
            <p className="muted">{boxes === null ? "Loading…" : `${boxes.length} on your account`}</p>
          </div>
          <div className="row wrap">
            <Link className="btn small" href="/devices">Manage</Link>
            <Link className="btn primary small" href="/setup">Add a {BOX}</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
