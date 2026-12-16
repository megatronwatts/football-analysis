"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { BOX } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { api, clearSession, getEmail } from "@/lib/api";
import type { Me } from "@/lib/types";
import { useBoxes } from "@/lib/useBoxes";

export default function Settings() {
  const router = useRouter();
  const { boxes } = useBoxes(false);
  const email = getEmail();
  const [name, setName] = useState("");
  const [saved, setSaved] = useState("");

  useEffect(() => { api<Me>("/api/me").then((m) => setName(m.name ?? "")).catch(() => {}); }, []);

  const saveName = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved("");
    try {
      await api("/api/me", { method: "PUT", body: { name: name.trim() } });
      setSaved("Saved");
    } catch (err) {
      setSaved((err as Error).message);
    }
  };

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
        <form onSubmit={saveName}>
          <label htmlFor="display-name">Display name</label>
          <input id="display-name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
          <div className="row">
            <button className="btn small">Save name</button>
            {saved && <span className="muted" role="status">{saved}</span>}
          </div>
        </form>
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
