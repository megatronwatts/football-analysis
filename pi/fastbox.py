#!/usr/bin/python3
"""The one program a FastBox runs, from power-on: Bluetooth set-up, Wi-Fi, the fallback hotspot, and the streamer.

    fastbox run                 what the service runs (root)
    fastbox status              what this box thinks it is
    fastbox reset               make it a blank box again (forgets its label and Wi-Fi)

Every box is installed the same way and starts blank. Its id and secret exist in the website's database and on its label; the
box learns them when its owner sets it up (over Bluetooth, or on the hotspot page), checks them with the website, and keeps
them in STATE. Settings that are the same for every box are in CONFIG.

Runs on the system Python (python3-dbus, python3-gi, python3-cryptography); the streamer runs in its own venv as an
unprivileged user.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import portal
import update

HERE = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("FASTBOX_CONFIG", "/etc/fastbox/config.json"))
STATE = Path(os.environ.get("FASTBOX_STATE", "/var/lib/fastbox")) / "identity.json"
RUN = Path(os.environ.get("FASTBOX_RUN", "/run/fastbox"))
USER = os.environ.get("FASTBOX_USER", "fastbox")           # "" = run the streamer as whoever runs this (testing)
PYTHON = os.environ.get("FASTBOX_PYTHON", str(HERE / ".venv/bin/python"))

HOTSPOT_AFTER_S = 45       # offline this long before the hotspot opens (Wi-Fi often needs a moment after boot)
VISIBLE_AFTER_BOOT_S = 900 # a box that is set up and online can be found over Bluetooth this long after power-on
VERIFY_S = 100             # the website may need a minute to wake up
ID_RE, SECRET_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$"), re.compile(r"^[\x21-\x7e]{8,64}$")

MESSAGES = {
    "bad_label": "The website does not know that box ID and secret. Check the label.",
    "no_internet": "The box joined your Wi-Fi but cannot reach the website. Check that this Wi-Fi has internet.",
    "need_label": "Enter the box ID and secret from the label.",
    "bad_wifi": "Enter the network name, and a password of 8 to 63 characters (or none for an open network).",
}


def read_json(path):
    try:
        d = json.loads(Path(path).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data, mode=0o600, group=None):
    """Atomic and flushed to the card: people pull the plug."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    if group is not None:
        os.chown(tmp, 0, group)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def serial_tail():
    try:
        return Path("/proc/device-tree/serial-number").read_text().strip("\0\n ")[-4:].upper()
    except OSError:
        return "0000"


class Box:
    def __init__(self):
        self.cfg = read_json(CONFIG)
        self.api = str(self.cfg.get("backend_url", "")).rstrip("/")
        if not self.api.startswith("https://") and not self.api.startswith("http://127.0.0.1"):
            sys.exit(f"{CONFIG}: backend_url must be the website API's https address")
        self.ident = read_json(STATE)
        if not (self.ident.get("device_id") and self.ident.get("device_secret")):
            self.ident = {}
        self.rejected = False            # the website refused our id/secret (the secret was replaced): open for set-up again
        self.setup_lock = threading.Lock()
        self.child, self.child_lock = None, threading.RLock()
        self.server, self.offline_since, self.child_retry = None, None, 0.0
        self.ble = None
        self.started = time.monotonic()
        self.updating, self.noted = threading.Lock(), False

    # ---- identity
    def blank(self):
        return self.rejected or not self.ident

    def secret(self):
        """What a visitor must know. "" = nobody has set this box up yet."""
        return "" if self.blank() else self.ident["device_secret"]

    def tail(self):
        return "" if self.blank() else self.ident["device_id"][-4:]

    def name(self):
        return "FastBox-" + (self.tail() or serial_tail())

    def ask_website(self, ident):
        """-> "ok" | "bad_label" | "no_internet". A heartbeat, so the website shows the box online at once."""
        end = time.monotonic() + VERIFY_S
        while True:
            req = urllib.request.Request(self.api + "/api/device/heartbeat", data=b'{"signal": false}', method="POST", headers={
                "Content-Type": "application/json", "User-Agent": "fastbox",
                "X-Device-Id": ident["device_id"], "X-Device-Secret": ident["device_secret"]})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    if json.load(r).get("ok"):
                        return "ok"
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    return "bad_label"
            except (OSError, ValueError):
                pass
            if time.monotonic() > end:
                return "no_internet"
            time.sleep(4)

    def tell_website(self, note):
        """What became of an update. It leaves the picture status alone; the next ordinary heartbeat follows anyway."""
        req = urllib.request.Request(self.api + "/api/device/heartbeat", method="POST",
                                     data=json.dumps({"version": update.version(), "note": note}).encode(), headers={
                                         "Content-Type": "application/json", "User-Agent": "fastbox",
                                         "X-Device-Id": self.ident["device_id"], "X-Device-Secret": self.ident["device_secret"]})
        try:
            urllib.request.urlopen(req, timeout=20).close()
        except (OSError, ValueError):
            pass

    def obey(self, command):
        """The owner pressed Restart or Update on the website."""
        if self.setup_lock.locked() or not self.updating.acquire(blocking=False):
            return
        try:
            print("box: the owner asked for:", command, flush=True)
            if command == "restart":
                subprocess.run(["systemctl", "reboot"], timeout=30)
            elif command == "update":
                try:
                    version, files = update.check(update.fetch(self.api, self.ident))
                    update.install(version, files)
                except update.Refused as e:
                    print("box: no update:", e, flush=True)
                    return self.tell_website(str(e))
                print("box: version", version, "is in place, starting it", flush=True)
                os.kill(os.getpid(), signal.SIGTERM)             # systemd starts the new version
        except Exception as e:
            print("box: could not do that:", repr(e), flush=True)
            self.tell_website("That did not work. Unplug the box, wait ten seconds and plug it in again.")
        finally:
            self.updating.release()

    def reached_website(self):
        if update.pending():
            print("box: version", update.version(), "works", flush=True)
            update.confirm()
            self.tell_website("")
        elif update.note() and not self.noted:
            self.noted = True
            self.tell_website(update.note())

    # ---- set-up (Bluetooth and hotspot page both end here)
    def set_up(self, req, report):
        """req: id + secret (both or neither), ssid + password + hidden (or no ssid to keep the network it has).
        report(state, code, message): joining, checking, then online or failed."""
        fail = lambda code, msg="": report("failed", code, msg or MESSAGES.get(code, ""))      # noqa: E731
        did, secret = str(req.get("id") or ""), str(req.get("secret") or "")
        ssid, pw = str(req.get("ssid") or ""), str(req.get("password") or "")
        if did or secret:
            if not ID_RE.match(did) or not SECRET_RE.match(secret):
                return fail("bad_label")
            ident = {"device_id": did, "device_secret": secret}
        elif not self.blank():
            ident = self.ident
        else:
            return fail("need_label")
        if ssid and (len(ssid.encode()) > 32 or (pw and not 8 <= len(pw) <= 63) or "\0" in ssid + pw):
            return fail("bad_wifi")
        if not self.setup_lock.acquire(blocking=False):
            return fail("busy", "The box is already being set up.")
        try:
            if ssid:
                report("joining", "", "")
                self.close_hotspot()
                ok, code, msg = portal.join(ssid, pw, bool(req.get("hidden")))
                if not ok:
                    return fail(code, msg)
            elif not portal.is_online():
                return fail("bad_wifi")
            report("checking", "", "")
            result = self.ask_website(ident)
            if result == "bad_label":
                return fail(result)
            if ident != self.ident or self.rejected:
                write_json(STATE, ident)
                self.ident, self.rejected = ident, False
                print("box: set up as", ident["device_id"], flush=True)
                self.stop_streamer()
            if result == "ok":
                report("online", "", "")
            else:                        # the Wi-Fi works and the label looks right; the streamer keeps trying the website
                fail(result)
        finally:
            self.setup_lock.release()
            self.offline_since = None

    def handle(self, msg, reply):
        """One decrypted Bluetooth request."""
        t = msg.get("t")
        if t == "scan":
            nets = portal.S.networks if self.server else portal.scan()      # the hotspot is using the radio
            for n in nets[:20]:
                reply({"t": "net", "ssid": n["ssid"], "signal": n["signal"], "secure": n["secure"]})
            reply({"t": "scan_done"})
        elif t == "setup":
            self.set_up(msg, lambda state, code, text: reply({"t": "state", "state": state, "code": code, "message": text}))
        else:
            reply({"t": "error", "code": "bad_message"})

    def setup_from_page(self, req):
        if not req["ssid"]:
            return portal.S.set("failed", MESSAGES["bad_wifi"])
        end = {}
        self.set_up(req, lambda state, code, text: end.update(state=state, text=text))
        portal.S.set("online" if end.get("state") == "online" else "failed", end.get("text", ""))
        if end.get("state") != "online":         # let the phone back in to read why
            if self.blank():                     # online but blank after a restart, it could not be found by this phone again
                portal.forget(req["ssid"])
            self.open_hotspot()

    # ---- hotspot
    def open_hotspot(self):
        if self.server:
            return
        if not portal.S.networks or portal.S.snapshot()["state"] != "failed":
            portal.S.networks = portal.scan()    # before the hotspot takes the radio
        if portal.start_hotspot(self.name(), self.secret()[:63] or portal.BLANK_PASSWORD):
            self.server = portal.serve(self, int(self.cfg.get("portal_port", 80)))
            self.hotspot_since = time.monotonic()
            print(f"hotspot: {self.name()} is up", flush=True)
        else:
            print("hotspot: could not start", flush=True)

    def close_hotspot(self):
        srv, self.server = self.server, None
        if srv:
            srv.shutdown()
            srv.server_close()
            portal.stop_hotspot()
            print("hotspot: closed", flush=True)

    # ---- streamer
    def start_streamer(self):
        with self.child_lock:
            conf = {k: v for k, v in self.cfg.items() if k != "portal_port"} | self.ident | {"version": update.version(), "can": update.can()}
            if conf.get("fallback_source"):
                conf["fallback_source"] = str(HERE / conf["fallback_source"])
            kw = {}
            if USER:
                import grp
                import pwd
                u = pwd.getpwnam(USER)
                write_json(RUN / "stream.json", conf, 0o640, u.pw_gid)
                kw = {"user": u.pw_uid, "group": u.pw_gid, "extra_groups": [grp.getgrnam("video").gr_gid]}
            else:
                write_json(RUN / "stream.json", conf)
            self.child = subprocess.Popen([PYTHON, "-u", str(HERE / "stream.py"), "--config", str(RUN / "stream.json")],
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd=HERE, **kw)
            threading.Thread(target=self.follow, args=(self.child,), daemon=True).start()

    def follow(self, child):
        for line in child.stdout:
            print("stream:", line.rstrip(), flush=True)
            if line.startswith("command: ") and child is self.child:
                threading.Thread(target=self.obey, args=(line.split()[1],), daemon=True).start()
            if line.startswith("heartbeat: ok") and child is self.child:
                threading.Thread(target=self.reached_website, daemon=True).start()
            if line.startswith("heartbeat: website said 401"):
                if child is self.child and self.ask_website(dict(self.ident)) == "bad_label" and child is self.child:
                    print("box: the website no longer accepts this box's secret; it can be set up again", flush=True)
                    self.rejected, self.recheck = True, time.monotonic() + 600

    def stop_streamer(self):
        with self.child_lock:
            child, self.child = self.child, None
            if child and child.poll() is None:
                child.terminate()
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()

    # ---- the loop
    def tick(self):
        now, online = time.monotonic(), portal.is_online()
        if self.rejected and online and now > self.recheck:
            self.recheck = now + 600
            if self.ask_website(dict(self.ident)) == "ok":
                self.rejected = False
        with self.child_lock:
            if self.blank():
                self.stop_streamer()
            elif self.child is None or self.child.poll() is not None:
                if now >= self.child_retry:
                    self.child_retry = now + 5
                    self.start_streamer()
        in_session = bool(self.ble and self.ble.active())
        if not self.setup_lock.locked():
            if online:
                self.offline_since = None
                self.close_hotspot()
            else:
                self.offline_since = self.offline_since or now
                if self.server and self.ident and now - self.hotspot_since > 300 and portal.S.snapshot()["state"] != "joining":
                    # the hotspot blocks the normal reconnect: after a power cut the router may simply have been slow
                    self.close_hotspot()
                    self.offline_since = now
                elif not self.server and not in_session and now - self.offline_since > HOTSPOT_AFTER_S:
                    self.open_hotspot()
        if online and now - self.started > 900 and not self.blank() and update.pending():
            # it starts, but in a quarter of an hour it did not get through to the website: the old one did
            if update.guard.put_back("The new version could not reach the website. The box went back to its old software."):
                os.kill(os.getpid(), signal.SIGTERM)
        if self.ble:
            self.ble.advertise(self.blank() or not online or in_session or now - self.started < VISIBLE_AFTER_BOOT_S)

    def loop(self):
        while True:
            try:
                self.tick()
            except Exception as e:                       # one bad nmcli answer must not end the service
                print("box: tick failed:", repr(e), flush=True)
            time.sleep(5)


def run():
    import dbus.mainloop.glib
    from gi.repository import GLib

    import ble
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    dbus.mainloop.glib.threads_init()
    box = Box()
    print(f"box: {box.name()}, {'blank, waiting to be set up' if box.blank() else 'set up as ' + box.ident['device_id']}", flush=True)
    box.ble = ble.Ble(dbus.SystemBus(), box)
    threading.Thread(target=box.loop, daemon=True).start()
    loop = GLib.MainLoop()
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, loop.quit)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    box.stop_streamer()
    box.close_hotspot()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "status", "reset"])
    ap.add_argument("--fake-wifi", action="store_true", help="testing: made-up networks, joining does nothing")
    a = ap.parse_args()
    if a.fake_wifi:
        portal.FAKE = True
        portal.is_online = lambda: True
    if a.command == "run":
        run()
    elif a.command == "status":
        ident = read_json(STATE)
        print("version:", update.version())
        print("box id: ", ident.get("device_id", "(blank)"))
        print("name:   ", "FastBox-" + (ident.get("device_id", "")[-4:] or serial_tail()))
        print("network:", "online" if portal.is_online() else "offline")
    else:
        if os.geteuid() != 0:
            sys.exit("run it with sudo")
        subprocess.run(["systemctl", "stop", "fastbox"])
        STATE.unlink(missing_ok=True)
        for line in portal.sh("nmcli", "-t", "-f", "UUID,TYPE", "connection").stdout.splitlines():
            uuid, _, typ = line.partition(":")
            if typ == "802-11-wireless":
                portal.sh("nmcli", "connection", "delete", uuid)
        subprocess.run(["systemctl", "start", "fastbox"])
        print("blank again")


if __name__ == "__main__":
    main()
