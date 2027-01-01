"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { BankAccount } from "@/lib/types";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

const QUICK = [1000, 2000, 5000, 10000, 15000, 20000, 50000, 100000];
/** The naira box with its quick amounts. The value is whole naira, as text. */
export function AmountField({ id, label, value, onChange }: { id: string; label: string; value: string; onChange: (v: string) => void }) {
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <div className="naira-field"><span aria-hidden="true">₦</span>
        <input id={id} inputMode="numeric" value={value ? Number(value).toLocaleString("en-US") : ""} placeholder="0.00" onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 9))} /></div>
      <div className="chip-grid amounts">{QUICK.map((n) => <button key={n} type="button" className={`chip-amt ${value === String(n) ? "on" : ""}`} onClick={() => onChange(String(n))}>₦{n.toLocaleString("en-US")}</button>)}</div>
    </>
  );
}

/** Asked once, before the first deposit, bet or withdrawal. The server refuses anyone under 18. */
export function AgeModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [dob, setDob] = useState("");
  const [error, setError] = useState("");
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await api("/api/cash/profile", { method: "PUT", body: { dob } }); onDone(); } catch (err) { setError((err as Error).message); }
  };
  return (
    <Modal title="Confirm Your Age" onClose={onClose}>
      <form onSubmit={save}>
        <p className="muted">You must be 18 or over to use real money on FastBet. We ask for this once.</p>
        <label htmlFor="dob">Date of birth</label>
        <input id="dob" type="date" required value={dob} max={new Date().toISOString().slice(0, 10)} autoComplete="bday" onChange={(e) => setDob(e.target.value)} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block">Continue</button>
      </form>
    </Modal>
  );
}

const ID_TYPES = [["nin", "National ID (NIN)"], ["bvn", "BVN"], ["passport", "International passport"], ["drivers_licence", "Driver’s licence"], ["voters_card", "Voter’s card"]];
export function KycModal({ status, onClose }: { status: string; onClose: () => void }) {
  const [f, setF] = useState({ full_name: "", dob: "", id_type: "nin", id_number: "" });
  const [error, setError] = useState("");
  const [sent, setSent] = useState(status === "submitted");
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await api("/api/cash/kyc", { method: "POST", body: f }); setSent(true); } catch (err) { setError((err as Error).message); }
  };
  return (
    <Modal title="Verify Your Identity" onClose={onClose}>
      {sent ? <><p className="muted">Your details are with our team. We will notify you once they are checked, then you can withdraw larger amounts.</p><button className="btn primary block" onClick={onClose}>Done</button></> : (
        <form onSubmit={save}>
          <p className="muted">Withdrawals above the free limit need an identity check. Only the last four digits of your ID number are kept.</p>
          <label htmlFor="k-name">Full name, as on your ID</label><input id="k-name" required maxLength={80} autoComplete="name" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
          <label htmlFor="k-dob">Date of birth</label><input id="k-dob" type="date" required value={f.dob} onChange={(e) => setF({ ...f, dob: e.target.value })} />
          <label htmlFor="k-type">ID type</label><select id="k-type" value={f.id_type} onChange={(e) => setF({ ...f, id_type: e.target.value })}>{ID_TYPES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
          <label htmlFor="k-num">ID number</label><input id="k-num" required minLength={6} maxLength={20} autoComplete="off" value={f.id_number} onChange={(e) => setF({ ...f, id_number: e.target.value })} />
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary block">Submit</button>
        </form>
      )}
    </Modal>
  );
}

// Nigerian bank codes as used for transfers.
const BANKS: [string, string][] = [["044", "Access Bank"], ["050", "Ecobank"], ["070", "Fidelity Bank"], ["011", "First Bank"], ["214", "FCMB"], ["058", "GTBank"], ["301", "Jaiz Bank"],
  ["082", "Keystone Bank"], ["50211", "Kuda"], ["50515", "Moniepoint"], ["999992", "OPay"], ["999991", "PalmPay"], ["076", "Polaris Bank"], ["101", "Providus Bank"], ["221", "Stanbic IBTC"],
  ["232", "Sterling Bank"], ["032", "Union Bank"], ["033", "UBA"], ["215", "Unity Bank"], ["035", "Wema Bank"], ["057", "Zenith Bank"]];

function AddBank({ first, onClose, onDone }: { first: boolean; onClose: () => void; onDone: (b: BankAccount[]) => void }) {
  const [f, setF] = useState({ code: "", number: "", name: "", def: first });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const r = await api<{ items: BankAccount[] }>("/api/cash/banks", { method: "POST", body: { bank_code: f.code, bank_name: BANKS.find((b) => b[0] === f.code)?.[1] ?? "", account_number: f.number, account_name: f.name, default: f.def } });
      onDone(r.items);
    } catch (err) { setError((err as Error).message); setBusy(false); }
  };
  return (
    <Modal title="Add New Account" onClose={onClose}>
      <form onSubmit={save}>
        <label htmlFor="b-bank">Bank</label>
        <select id="b-bank" required value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })}><option value="" disabled>Select bank</option>{BANKS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select>
        <label htmlFor="b-num">Account Number</label>
        <input id="b-num" required inputMode="numeric" pattern="[0-9]{10}" title="10 digits" maxLength={10} autoComplete="off" value={f.number} onChange={(e) => setF({ ...f, number: e.target.value.replace(/\D/g, "") })} />
        <label htmlFor="b-name">Account Name</label>
        <input id="b-name" required maxLength={80} autoComplete="off" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        {first ? <p className="muted small-text">This will be saved as your default account since it’s your first.</p>
          : <label className="check"><input type="checkbox" checked={f.def} onChange={(e) => setF({ ...f, def: e.target.checked })} /> Save as default</label>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>Add Account</button>
      </form>
    </Modal>
  );
}

/** Saved accounts on the withdraw screen: the one in use, choosing another, managing and adding. */
export function BankPicker({ value, onChange }: { value: BankAccount | null; onChange: (b: BankAccount | null) => void }) {
  const [banks, setBanks] = useState<BankAccount[] | null>(null);
  const [dialog, setDialog] = useState<"" | "choose" | "manage" | "add">("");
  const [error, setError] = useState("");
  const pick = useRef(onChange);
  useEffect(() => { pick.current = onChange; });
  const take = (items: BankAccount[], keep?: string) => { setBanks(items); pick.current(items.find((b) => b.id === keep) ?? items.find((b) => b.is_default) ?? items[0] ?? null); };
  useEffect(() => { api<{ items: BankAccount[] }>("/api/cash/banks").then((r) => { setBanks(r.items); pick.current(r.items.find((b) => b.is_default) ?? r.items[0] ?? null); }).catch((e) => setError((e as Error).message)); }, []);
  const act = async (path: string, method: string) => {
    try { take((await api<{ items: BankAccount[] }>(`/api/cash/banks/${path}`, { method })).items, value?.id); setError(""); } catch (e) { setError((e as Error).message); }
  };
  const line = (b: BankAccount) => <span><b>{b.account_name}</b> {b.is_default && <span className="pill small">Default</span>}<small className="muted block-line">{b.bank_name} · ****{b.account_last4}</small></span>;

  if (!banks) return error ? <p className="error" role="alert">{error}</p> : <div className="spinner" aria-label="Loading" />;
  return (
    <>
      {banks.length === 0 ? (
        <div className="quiet-empty"><Icon name="bank" size={36} /><b>No Bank Account Added Yet</b><p className="muted">Add a bank account to be able to withdraw your funds.</p>
          <button type="button" className="btn primary block" onClick={() => setDialog("add")}>Add Bank Account</button></div>
      ) : value && <div className="card row between"><span className="row"><Icon name="bank" />{line(value)}</span><button type="button" className="link" onClick={() => setDialog("choose")}>Change</button></div>}

      {dialog === "choose" && (
        <Modal title="Choose Account" onClose={() => setDialog("")}>
          <div className="choices">{banks.map((b) => <label key={b.id} className={`choice ${value?.id === b.id ? "on" : ""}`}><input type="radio" name="bank" checked={value?.id === b.id} onChange={() => { onChange(b); setDialog(""); }} /><i aria-hidden="true" />{line(b)}</label>)}</div>
          <div className="row"><button className="btn block" onClick={() => setDialog("manage")}>Manage Bank Accounts</button><button className="btn primary block" onClick={() => setDialog("add")}>Add New Account</button></div>
        </Modal>
      )}
      {dialog === "manage" && (
        <Modal title="Bank Accounts" onClose={() => { setDialog(""); setError(""); }}>
          {banks.map((b) => (
            <div key={b.id} className="detail-row">{line(b)}<span className="row">
              {!b.is_default && <button className="btn small" onClick={() => act(`${b.id}/default`, "PUT")}>Set as default</button>}
              <button className="link muted" aria-label={`Remove ${b.bank_name} account`} onClick={() => act(b.id, "DELETE")}><Icon name="trash" /></button></span></div>
          ))}
          {error && <p className="error small-text" role="alert">{error}</p>}
          <button className="btn primary block" onClick={() => setDialog("add")}>Add New Account</button>
        </Modal>
      )}
      {dialog === "add" && <AddBank first={banks.length === 0} onClose={() => setDialog("")} onDone={(items) => { const fresh = items.find((b) => !banks.some((o) => o.id === b.id)); take(items, fresh?.id); setDialog(""); }} />}
    </>
  );
}
