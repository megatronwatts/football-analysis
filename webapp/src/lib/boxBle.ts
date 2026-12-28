// Talks to a FastBox over Web Bluetooth. The other end is pi/ble.py, which describes the protocol.
// Web Bluetooth exists in Chrome and Edge on Android, Windows, macOS and ChromeOS; no iPhone browser and not Firefox or Safari.

const SERVICE = "fb0c0001-5e7a-4b1e-9c55-fa57b0c5e700";
const INFO = "fb0c0002-5e7a-4b1e-9c55-fa57b0c5e700";
const RX = "fb0c0003-5e7a-4b1e-9c55-fa57b0c5e700";
const TX = "fb0c0004-5e7a-4b1e-9c55-fa57b0c5e700";
const LAST = 1, SEALED = 2;
/** Fits the smallest Bluetooth packet, so it works whatever size the two sides agreed on. */
const CHUNK = 19;

export interface BoxInfo { v: number; name: string; claimed: boolean; tail: string }
export interface Network { ssid: string; signal: number; secure: boolean }
export interface SetupRequest { id?: string; secret?: string; ssid?: string; password?: string; hidden?: boolean }
export type SetupState = "joining" | "checking" | "online" | "failed";
type Msg = { t: string; [k: string]: unknown };

const TEXT: Record<string, string> = {
  bad_secret: "This box belongs to a different label. Check that the code you typed is the one on this box.",
  locked: "Too many wrong codes. Wait 10 minutes, then try again.",
  busy: "The box is being set up from another phone. Try again in a moment.",
  no_session: "The connection to the box was reset. Connect again.",
  lost: "The Bluetooth connection dropped. Stay close to the box and connect again.",
  timeout: "The box did not answer. Move closer and connect again.",
};
export class BoxError extends Error {
  constructor(readonly code: string, message?: string) {
    super(message || TEXT[code] || "The box could not do that. Connect again.");
  }
}

/** The two things the protocol needs from a connection; the tests put something else than Web Bluetooth here. */
export interface Pipe { write(chunk: Uint8Array<ArrayBuffer>): Promise<void>; close(): void }

const enc = new TextEncoder(), dec = new TextDecoder();
const b64 = (b: Uint8Array) => btoa(String.fromCharCode(...b));
const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const join = (...parts: Uint8Array[]) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
};
const nonce = (n: number) => { const b = new Uint8Array(12); new DataView(b.buffer).setBigUint64(4, BigInt(n)); return b; };

export class BoxLink {
  private keys: { out: CryptoKey; in: CryptoKey } | null = null;
  private nOut = 0;
  private nIn = 0;
  private buf: Uint8Array[] = [];
  private inbox: Msg[] = [];
  private waiter: { ok: (m: Msg) => void; fail: (e: Error) => void } | null = null;
  private dead: BoxError | null = null;
  private work: Promise<void> = Promise.resolve();   // messages are opened one after the other, in order

  constructor(private pipe: Pipe, readonly info: BoxInfo) {}

  // ---- called by the pipe
  receive(chunk: Uint8Array) {
    if (!chunk.length) return;
    this.buf.push(chunk.slice(1));
    if (!(chunk[0] & LAST)) return;
    const data = join(...this.buf);
    this.buf = [];
    const sealed = !!(chunk[0] & SEALED);
    this.work = this.work.then(async () => {
      let raw: Uint8Array = data;
      if (sealed) {
        if (!this.keys) return;
        raw = new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: nonce(this.nIn++) }, this.keys.in, data));
      }
      const msg = JSON.parse(dec.decode(raw)) as Msg;
      // the box answers in the clear only before the keys exist, or to say something went wrong
      if (!sealed && this.keys && msg.t !== "error") return;
      if (this.waiter) { const w = this.waiter; this.waiter = null; w.ok(msg); } else this.inbox.push(msg);
    }).catch(() => this.lost("no_session"));
  }
  lost(code = "lost") {
    this.dead ??= new BoxError(code);
    this.waiter?.fail(this.dead);
    this.waiter = null;
  }

  // ---- messages
  private async next(ms: number): Promise<Msg> {
    const queued = this.inbox.shift();
    if (queued) return check(queued);
    if (this.dead) throw this.dead;
    let timer: ReturnType<typeof setTimeout>;
    const msg = await new Promise<Msg>((ok, fail) => {
      this.waiter = { ok, fail };
      timer = setTimeout(() => { this.waiter = null; fail(new BoxError("timeout")); }, ms);
    }).finally(() => clearTimeout(timer));
    return check(msg);
  }
  private async send(msg: Msg) {
    let data = enc.encode(JSON.stringify(msg));
    let flag = 0;
    if (this.keys) {
      data = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce(this.nOut++) }, this.keys.out, data));
      flag = SEALED;
    }
    for (let i = 0; i < data.length; i += CHUNK) {
      if (this.dead) throw this.dead;
      await this.pipe.write(join(new Uint8Array([flag | (i + CHUNK >= data.length ? LAST : 0)]), data.subarray(i, i + CHUNK)));
    }
  }

  /** Agree on keys. A box that already has an owner only understands us if `secret` is the one on its label. */
  async open(secret: string) {
    this.keys = null;                                    // also after a wrong code: start over on the same connection
    this.nOut = this.nIn = 0;
    this.inbox = [];
    const pair = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, false, ["deriveBits"]);
    const pk = new Uint8Array(await crypto.subtle.exportKey("raw", pair.publicKey));
    await this.send({ t: "hello", pk: b64(pk) });
    const hello = await this.next(10_000);
    const boxPk = unb64(String(hello.pk));
    const peer = await crypto.subtle.importKey("raw", boxPk, { name: "ECDH", namedCurve: "P-256" }, false, []);
    const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: peer }, pair.privateKey, 256));
    const mix = hello.claimed ? new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode("fastbox|" + secret))) : new Uint8Array(32);
    const ikm = await crypto.subtle.importKey("raw", join(shared, mix), "HKDF", false, ["deriveBits"]);
    const okm = new Uint8Array(await crypto.subtle.deriveBits(
      { name: "HKDF", hash: "SHA-256", salt: unb64(String(hello.salt)), info: join(enc.encode("fastbox-setup-v1"), pk, boxPk) }, ikm, 512));
    const key = (b: Uint8Array<ArrayBuffer>, use: KeyUsage) => crypto.subtle.importKey("raw", b, "AES-GCM", false, [use]);
    this.keys = { out: await key(okm.slice(0, 32), "encrypt"), in: await key(okm.slice(32), "decrypt") };
  }

  async scan(): Promise<Network[]> {
    await this.send({ t: "scan" });
    const nets: Network[] = [];
    for (;;) {
      const m = await this.next(45_000);
      if (m.t === "scan_done") return nets;
      if (m.t === "net") nets.push({ ssid: String(m.ssid), signal: Number(m.signal), secure: !!m.secure });
    }
  }

  /** Resolves when the box is on the Wi-Fi and the website accepted it; otherwise throws a BoxError with the reason. */
  async setup(req: SetupRequest, onState: (s: SetupState) => void) {
    await this.send({ t: "setup", ...req });
    for (;;) {
      const m = await this.next(150_000);
      if (m.t !== "state") continue;
      if (m.state === "failed") throw new BoxError(String(m.code), String(m.message || ""));
      onState(m.state as SetupState);
      if (m.state === "online") return;
    }
  }
  close() { this.lost(); this.pipe.close(); }
}

function check(m: Msg): Msg {
  if (m.t === "error") throw new BoxError(String(m.code));
  return m;
}

// ---- Web Bluetooth (only the parts used here; TypeScript does not ship these types) -----------------------------------------
interface Char extends EventTarget {
  value?: DataView;
  readValue(): Promise<DataView>;
  writeValueWithResponse(v: Uint8Array<ArrayBuffer>): Promise<void>;
  startNotifications(): Promise<Char>;
}
interface Gatt { connect(): Promise<Gatt>; disconnect(): void; getPrimaryService(u: string): Promise<{ getCharacteristic(u: string): Promise<Char> }> }
interface Bt { getAvailability(): Promise<boolean>; requestDevice(o: unknown): Promise<EventTarget & { gatt: Gatt }> }
const bluetooth = (): Bt | undefined => (navigator as Navigator & { bluetooth?: Bt }).bluetooth;

export const canUseBluetooth = () => typeof navigator !== "undefined" && !!bluetooth() && window.isSecureContext;

/** Must be called from a click. Shows the browser's own list of nearby boxes. Returns null if the person closed it. */
export async function pickBox(): Promise<BoxLink | null> {
  const bt = bluetooth();
  if (!bt) throw new BoxError("unsupported", "This browser cannot use Bluetooth.");
  if (!(await bt.getAvailability())) throw new BoxError("off", "Bluetooth is off on this device. Switch it on, then try again.");
  let device: EventTarget & { gatt: Gatt };
  try {
    device = await bt.requestDevice({ filters: [{ services: [SERVICE] }] });
  } catch (e) {
    if ((e as Error).name === "NotFoundError") return null;
    throw new BoxError("blocked", "The browser did not allow Bluetooth. Allow it for this site, then try again.");
  }
  let last: unknown;
  for (let attempt = 0; attempt < 3; attempt++) {          // the first connection often fails on Android and Windows
    try {
      const gatt = await device.gatt.connect();
      const svc = await gatt.getPrimaryService(SERVICE);
      const [info, rx, tx] = [await svc.getCharacteristic(INFO), await svc.getCharacteristic(RX), await svc.getCharacteristic(TX)];
      const raw = await info.readValue();
      const link = new BoxLink({ write: (c) => rx.writeValueWithResponse(c), close: () => device.gatt.disconnect() },
        JSON.parse(dec.decode(raw)) as BoxInfo);
      tx.addEventListener("characteristicvaluechanged", () => {
        const v = tx.value;
        if (v) link.receive(new Uint8Array(v.buffer.slice(v.byteOffset, v.byteOffset + v.byteLength) as ArrayBuffer));
      });
      device.addEventListener("gattserverdisconnected", () => link.lost());
      await tx.startNotifications();
      return link;
    } catch (e) {
      last = e;
      device.gatt.disconnect();
      await new Promise((r) => setTimeout(r, 800));
    }
  }
  console.warn("bluetooth:", last);
  throw new BoxError("connect", "Could not connect to the box. Stand next to it, check that it is on, and try again.");
}
