"use client";

import { useRef, useState } from "react";
import { api } from "@/lib/api";
import { toJpeg } from "@/lib/pictures";
import { setPhoto, usePhoto } from "@/lib/usePhoto";
import { Avatar } from "./bits";

/** My profile photo with its Upload / Change and Remove buttons. Saves by itself. */
export function PhotoPicker({ username, name, size = 72 }: { username: string; name?: string; size?: number }) {
  const input = useRef<HTMLInputElement>(null);
  const photo = usePhoto(username);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (job: () => Promise<void>) => { setBusy(true); setError(""); try { await job(); } catch (e) { setError((e as Error).message); } setBusy(false); };
  const pick = (file?: File) => file && run(async () => {
    const image = await toJpeg(file, 320, true);
    setPhoto(username, (await api<{ avatar: string }>("/api/me/avatar", { method: "PUT", body: { image } })).avatar);
  });
  const remove = () => run(async () => { await api("/api/me/avatar", { method: "DELETE" }); setPhoto(username, ""); });
  return (
    <div className="photo-pick">
      <Avatar name={name || username} user={username} size={size} />
      <div>
        <input ref={input} type="file" accept="image/*" hidden onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        <div className="row"><button type="button" className="btn small" disabled={busy || !username} onClick={() => input.current?.click()}>{busy ? "Please wait…" : photo ? "Change Photo" : "Upload Photo"}</button>
          {photo && <button type="button" className="link muted" disabled={busy} onClick={remove}>Remove</button>}</div>
        {error ? <small className="error" role="alert">{error}</small> : <small className="muted">A square picture works best.</small>}
      </div>
    </div>
  );
}
