"use client";

import Link from "next/link";
import { useState } from "react";
import { BOX } from "@/components/Logo";
import { api } from "@/lib/api";
import { statusLabel, useBoxes } from "@/lib/useBoxes";

export default function Devices() {
  const { boxes, error, reload } = useBoxes(false);
  const [problem, setProblem] = useState("");

  const remove = async (id: string, label: string) => {
    if (!window.confirm(`Remove ${label} from your account?`)) return;
    setProblem("");
    try {
      await api(`/api/devices/${encodeURIComponent(id)}`, { method: "DELETE" });
      reload();
    } catch (err) {
      setProblem((err as Error).message);
    }
  };

  return (
    <div className="stack">
      <div className="row between wrap">
        <h1>My {BOX}es</h1>
        <Link className="btn primary" href="/setup">Add a {BOX}</Link>
      </div>
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {boxes === null ? (error ? null : <div className="spinner" aria-label="Loading" />)
        : boxes.length === 0 ? <p className="muted">No boxes yet. Add the one you have.</p>
          : boxes.map((b) => (
            <div className="card row between wrap" key={b.id}>
              <div>
                <b>{b.name || b.id}</b>
                <small className="muted block-line">{b.id}</small>
              </div>
              <div className="row wrap">
                <span className={`pill ${b.online ? "ok" : ""}`}>{b.online ? (b.signal ? "Online · picture" : "Online") : "Offline"}</span>
                {b.status && b.status !== "none" && b.status !== "stopped" && (
                  <span className={`pill ${b.status === "ready" ? "ok" : ""}`}>{statusLabel[b.status]}</span>
                )}
                <Link className="btn small" href={`/live/${encodeURIComponent(b.id)}`}>Open</Link>
                <button className="btn small" onClick={() => remove(b.id, b.name || b.id)}>Remove</button>
              </div>
            </div>
          ))}
    </div>
  );
}
