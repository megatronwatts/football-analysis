"""Bluetooth LE side of box setup: what the website's "Connect by Bluetooth" button talks to (webapp/src/lib/boxBle.ts).

One GATT service, three characteristics:
  INFO  read           plain JSON: {"v", "name", "claimed", "tail"}  (tail = last 4 characters of the box id, or "")
  RX    write          messages from the browser
  TX    notify         messages to the browser

A message is cut into chunks. Each chunk starts with one flag byte: bit 0 = last chunk, bit 1 = the message is encrypted.

Pairing in the Bluetooth sense is not used, so the link itself is readable by anyone near. The messages are not:
  1. browser -> {"t":"hello","pk"}; box -> {"t":"hello","pk","salt","claimed"}      (fresh P-256 keys, plain)
  2. both derive AES-256-GCM keys, one per direction, with HKDF over the shared key. On a box that already has an owner the
     label's secret goes into the derivation too, so without it nothing decrypts and the box refuses the session.
A blank box has no secret yet, so whoever is near it first can set it up; that is what being blank means.

Needs the system packages python3-dbus, python3-gi, python3-cryptography.
"""
import hashlib
import json
import os
import struct
import threading
import time

import dbus
import dbus.service
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from gi.repository import GLib

SERVICE = "fb0c0001-5e7a-4b1e-9c55-fa57b0c5e700"
INFO, RX, TX = (SERVICE.replace("fb0c0001", f"fb0c000{n}") for n in (2, 3, 4))
BLUEZ, PROPS, OM = "org.bluez", "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
GATT_S, GATT_C, ADV = "org.bluez.GattService1", "org.bluez.GattCharacteristic1", "org.bluez.LEAdvertisement1"
LAST, SEALED = 1, 2
MAX_MESSAGE = 4096
SESSION_IDLE_S = 300
BAD_LIMIT, BAD_WINDOW_S = 8, 600


def b64(raw):
    import base64
    return base64.b64encode(raw).decode()


def unb64(s):
    import base64
    return base64.b64decode(s, validate=True)


def derive(shared, secret, salt, client_pk, box_pk):
    """-> (key browser->box, key box->browser). `secret` is "" on a blank box."""
    mix = hashlib.sha256(b"fastbox|" + secret.encode()).digest() if secret else bytes(32)
    okm = HKDF(hashes.SHA256(), 64, salt, b"fastbox-setup-v1" + client_pk + box_pk).derive(shared + mix)
    return okm[:32], okm[32:]


class Session:
    def __init__(self, device, client_pk, secret):
        priv = ec.generate_private_key(ec.SECP256R1())
        self.pk = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.salt, self.device, self.used = os.urandom(16), device, time.monotonic()
        shared = priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), client_pk))
        k_in, k_out = derive(shared, secret, self.salt, client_pk, self.pk)
        self._in, self._out, self._n_in, self._n_out = AESGCM(k_in), AESGCM(k_out), 0, 0

    def open(self, data):
        plain = self._in.decrypt(struct.pack(">IQ", 0, self._n_in), data, None)      # the counter also stops replays
        self._n_in += 1
        self.used = time.monotonic()
        return json.loads(plain)

    def seal(self, msg):
        data = self._out.encrypt(struct.pack(">IQ", 0, self._n_out), json.dumps(msg).encode(), None)
        self._n_out += 1
        return data


class Characteristic(dbus.service.Object):
    def __init__(self, bus, path, service, uuid, flags, on_read=None, on_write=None, on_stop=None):
        super().__init__(bus, path)
        self.path, self.on_read, self.on_write, self.on_stop, self.notifying = path, on_read, on_write, on_stop, False
        self.props = {"Service": dbus.ObjectPath(service), "UUID": uuid, "Flags": dbus.Array(flags, signature="s")}

    @dbus.service.method(GATT_C, in_signature="a{sv}", out_signature="ay")
    def ReadValue(self, options):
        return dbus.ByteArray(self.on_read()[int(options.get("offset", 0)):])

    @dbus.service.method(GATT_C, in_signature="aya{sv}")
    def WriteValue(self, value, options):
        self.on_write(bytes(value), str(options.get("device", "")), int(options.get("mtu", 23)))

    @dbus.service.method(GATT_C)
    def StartNotify(self):
        self.notifying = True

    @dbus.service.method(GATT_C)
    def StopNotify(self):
        self.notifying = False
        if self.on_stop:
            self.on_stop()

    @dbus.service.signal(PROPS, signature="sa{sv}as")
    def PropertiesChanged(self, iface, changed, invalidated):
        pass

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        return self.props if iface == GATT_C else {}

    def notify(self, data):
        self.PropertiesChanged(GATT_C, {"Value": dbus.ByteArray(data)}, [])


class App(dbus.service.Object):
    PATH = "/com/fastbet/fastbox"

    def __init__(self, bus, read_info, on_write, on_stop):
        super().__init__(bus, self.PATH)
        svc = self.PATH + "/service0"
        self.tx = Characteristic(bus, svc + "/tx", svc, TX, ["notify"], on_stop=on_stop)
        self.chars = [Characteristic(bus, svc + "/info", svc, INFO, ["read"], on_read=read_info),
                      Characteristic(bus, svc + "/rx", svc, RX, ["write"], on_write=on_write), self.tx]
        self.svc = svc

    @dbus.service.method(OM, out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        out = {dbus.ObjectPath(self.svc): {GATT_S: {"UUID": SERVICE, "Primary": True}}}
        out.update({dbus.ObjectPath(c.path): {GATT_C: c.props} for c in self.chars})
        return out


class Advert(dbus.service.Object):
    def __init__(self, bus, n, name):
        super().__init__(bus, f"/com/fastbet/fastbox/advert{n}")
        self.name, self.path = name, f"/com/fastbet/fastbox/advert{n}"

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        return {"Type": "peripheral", "ServiceUUIDs": dbus.Array([SERVICE], signature="s"), "LocalName": self.name,
                "MinInterval": dbus.UInt32(100), "MaxInterval": dbus.UInt32(250)}

    @dbus.service.method(ADV)
    def Release(self):
        pass


class Ble:
    """Everything here runs on the GLib main loop, except send(), which may be called from any thread.
    `box` provides: name(), secret() ("" while blank), tail(), handle(msg, reply) (run on its own thread)."""

    def __init__(self, bus, box):
        self.bus, self.box = bus, box
        self.session, self.buf, self.buf_dev, self.mtu, self.bad = None, b"", "", 23, []
        self.advert, self.n, self.want, self.adapter, self.busy = None, 0, False, None, threading.Lock()
        self.app = App(bus, self.info, self.on_write, self.end)
        bus.watch_name_owner(BLUEZ, self.bluez_changed)          # also fires now, and again if bluetoothd restarts

    # ---- registration
    def bluez_changed(self, owner):
        self.adapter = self.advert = None
        self.end()
        if owner:
            GLib.timeout_add_seconds(1, self.register)

    def register(self):
        try:
            objs = dbus.Interface(self.bus.get_object(BLUEZ, "/"), OM).GetManagedObjects()
            path = next((p for p, i in objs.items() if "org.bluez.GattManager1" in i and "org.bluez.LEAdvertisingManager1" in i), None)
            if not path:
                print("bluetooth: no adapter yet, trying again", flush=True)
                return True                                      # GLib: call me again
            obj = self.bus.get_object(BLUEZ, path)
            props = dbus.Interface(obj, PROPS)
            props.Set("org.bluez.Adapter1", "Powered", True)
            for prop in ("Discoverable", "Pairable"):            # only our own LE service, no classic pairing
                props.Set("org.bluez.Adapter1", prop, False)
            dbus.Interface(obj, "org.bluez.GattManager1").RegisterApplication(
                App.PATH, {}, reply_handler=lambda: print("bluetooth: setup service ready", flush=True),
                error_handler=lambda e: print("bluetooth: could not register:", e, flush=True))
            self.adapter = obj
            self._apply()
            return False
        except dbus.DBusException as e:
            print("bluetooth:", e.get_dbus_message(), "- trying again", flush=True)
            return True

    def advertise(self, on):
        """Any thread. Being visible is what lets a phone find the box; an open session is not affected."""
        GLib.idle_add(self._set_want, on)

    def _set_want(self, on):
        self.want = on
        self._apply()

    def _apply(self):
        if not self.adapter:
            return
        mgr, name = dbus.Interface(self.adapter, "org.bluez.LEAdvertisingManager1"), self.box.name()
        if self.advert and (not self.want or self.advert.name != name):
            old, self.advert = self.advert, None
            try:
                mgr.UnregisterAdvertisement(old.path)
            except dbus.DBusException:
                pass
            old.remove_from_connection()
        if self.want and not self.advert:
            self.n += 1
            ad = self.advert = Advert(self.bus, self.n, name)

            def failed(e):
                print("bluetooth: could not advertise:", e, flush=True)
                if self.advert is ad:
                    self.advert = None                           # the supervisor's next tick tries again
                ad.remove_from_connection()
            mgr.RegisterAdvertisement(ad.path, {}, reply_handler=lambda: print(f"bluetooth: visible as {name}", flush=True),
                                      error_handler=failed)

    # ---- messages
    def info(self):
        return json.dumps({"v": 1, "name": self.box.name(), "claimed": bool(self.box.secret()), "tail": self.box.tail()}).encode()

    def active(self):
        s = self.session
        return bool(s and time.monotonic() - s.used < SESSION_IDLE_S)

    def end(self):
        self.session, self.buf = None, b""

    def on_write(self, chunk, device, mtu):
        if not chunk:
            return
        if device != self.buf_dev:
            self.buf, self.buf_dev = b"", device
        self.mtu = max(23, mtu)
        self.buf += chunk[1:]
        if len(self.buf) > MAX_MESSAGE:
            self.buf = b""
            return self._send_plain({"t": "error", "code": "too_long"})
        if chunk[0] & LAST:
            data, self.buf = self.buf, b""
            try:
                self.on_message(data, bool(chunk[0] & SEALED), device)
            except (ValueError, KeyError, TypeError) as e:
                print("bluetooth: bad message:", type(e).__name__, flush=True)
                self._send_plain({"t": "error", "code": "bad_message"})

    def on_message(self, data, sealed, device):
        now = time.monotonic()
        if not sealed:
            msg = json.loads(data)
            if msg.get("t") != "hello":
                raise ValueError("expected hello")
            self.bad = [t for t in self.bad if now - t < BAD_WINDOW_S]
            if self.box.secret() and len(self.bad) >= BAD_LIMIT:
                return self._send_plain({"t": "error", "code": "locked"})
            if self.active() and self.session.device != device:
                return self._send_plain({"t": "error", "code": "busy"})
            secret = self.box.secret()
            self.session = Session(device, unb64(msg["pk"]), secret)
            return self._send_plain({"t": "hello", "pk": b64(self.session.pk), "salt": b64(self.session.salt), "claimed": bool(secret)})
        s = self.session
        if not s or s.device != device:
            return self._send_plain({"t": "error", "code": "no_session"})
        try:
            msg = s.open(data)
        except InvalidTag:
            self.session = None
            if self.box.secret():
                self.bad.append(now)
            return self._send_plain({"t": "error", "code": "bad_secret" if self.box.secret() else "bad_message"})
        if not isinstance(msg, dict):
            raise ValueError("not an object")
        threading.Thread(target=self._work, args=(msg, s), daemon=True).start()

    def _work(self, msg, session):
        reply = lambda m: GLib.idle_add(self._send_sealed, session, m)       # noqa: E731
        if not self.busy.acquire(blocking=False):
            return reply({"t": "error", "code": "busy"})
        try:
            self.box.handle(msg, reply)
        except Exception as e:
            print("bluetooth: request failed:", repr(e), flush=True)
            reply({"t": "error", "code": "failed"})
        finally:
            self.busy.release()

    def _send_sealed(self, session, msg):
        if self.session is session:                              # the phone may have gone away meanwhile
            session.used = time.monotonic()
            self._chunks(session.seal(msg), SEALED)

    def _send_plain(self, msg):
        self._chunks(json.dumps(msg).encode(), 0)

    def _chunks(self, data, flag):
        n = min(self.mtu - 3, 244) - 1
        for i in range(0, len(data), n):
            self.app.tx.notify(bytes([flag | (LAST if i + n >= len(data) else 0)]) + data[i:i + n])
