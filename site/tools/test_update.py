"""Checks for box software updates (pi/update.py, pi/guard.py, make_release.py):  python site/tools/test_update.py
Everything happens in a throwaway folder with a throwaway key. Needs ssh-keygen (Windows, macOS and Linux have it)."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T = Path(tempfile.mkdtemp())
home, state, src, signers = T / "opt", T / "state", T / "src", T / "signers"
for d in (home, state, src):
    d.mkdir()
NAMES = ("stream.py", "portal.py", "ble.py", "fastbox.py", "update.py", "VERSION")
for n in NAMES:
    shutil.copy(ROOT / "pi" / n, home / n)
    shutil.copy(ROOT / "pi" / n, src / n)
(home / "VERSION").write_text("1.1.0\n")


class Site(BaseHTTPRequestHandler):
    release, heard = {}, []

    def log_message(self, *a):
        pass

    def answer(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def do_GET(self):
        self.answer(Site.release)

    def do_POST(self):
        Site.heard.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.answer({"ok": True, "command": "update"} if "signal" in Site.heard[-1] else {"ok": True})


srv = HTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = f"http://127.0.0.1:{srv.server_port}"
(T / "config.json").write_text(json.dumps({"backend_url": API}))
(state / "identity.json").write_text(json.dumps({"device_id": "FB-TEST01", "device_secret": "secret-1234"}))
os.environ.update(FASTBOX_HOME=str(home), FASTBOX_STATE=str(state), FASTBOX_SIGNERS=str(signers), FASTBOX_CONFIG=str(T / "config.json"),
                  FASTBOX_RUN=str(T / "run"), FASTBOX_USER="", FASTBOX_RELEASE_KEY=str(T / "key"), FASTBOX_PI_DIR=str(src), FASTBOX_RELEASE_OUT=str(T / "release.json"))
sys.path.insert(0, str(ROOT / "pi"))
import fastbox  # noqa: E402
import guard  # noqa: E402
import stream  # noqa: E402
import update  # noqa: E402

ok = []


def check(name, cond, extra=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   {extra}"))


def key(path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)], check=True)
    typ, k = Path(str(path) + ".pub").read_text().split()[:2]
    return f'fastbox namespaces="fastbox-release" {typ} {k}\n'


def build(version, **change):
    """A release made with the real tool from changed sources."""
    shutil.copytree(ROOT / "pi", src, dirs_exist_ok=True, ignore=lambda d, names: [n for n in names if n not in NAMES])
    (src / "VERSION").write_text(version + "\n")
    for n, text in change.items():
        (src / (n + ".py")).write_text(text, encoding="utf-8")
    (T / "release.json").unlink(missing_ok=True)
    r = subprocess.run([sys.executable, str(ROOT / "site/tools/make_release.py"), "build"], capture_output=True, text=True)
    return json.loads((T / "release.json").read_text()) if r.returncode == 0 else r.stderr


def why(release):
    try:
        update.check(release)
        return ""
    except update.Refused as e:
        return str(e)


check("without a public key the box offers restart only", update.can() == ["restart"])
signers.write_text(key(T / "key"))
check("with one, updates too", update.can() == ["restart", "update"])
good = build("1.2.0", portal=(ROOT / "pi/portal.py").read_text(encoding="utf-8") + "\nNEW = 1\n")
check("a signed release is accepted", isinstance(good, dict) and why(good) == "", good)
check("unchanged versions are not built twice", "not newer" in subprocess.run([sys.executable, str(ROOT / "site/tools/make_release.py"), "build"], capture_output=True, text=True).stderr)

payload = json.loads(base64.b64decode(good["payload"]))
pack = lambda d: base64.b64encode(json.dumps(d).encode()).decode()  # noqa: E731


def resign(d, k):
    f = T / "x"
    f.write_bytes(json.dumps(d).encode())
    Path(str(f) + ".sig").unlink(missing_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(k), "-n", "fastbox-release", str(f)], check=True, capture_output=True)
    return {"version": d["version"], "payload": pack(d), "sig": Path(str(f) + ".sig").read_text()}


evil = {**payload, "files": {**payload["files"], "stream.py": "import os"}}
check("changed after signing: refused", "not signed" in why({**good, "payload": pack(evil)}))
key(T / "other")
check("signed with another key: refused", "not signed" in why(resign(payload, T / "other")))
check("no signature, nonsense, nothing: refused", all(why(r) for r in ({**good, "sig": ""}, {**good, "payload": "@@"}, {}, {"payload": 1, "sig": 2})))
mk = lambda **c: resign({**payload, **c}, T / "key")  # noqa: E731
at = lambda v: {"version": v, "files": {**payload["files"], "VERSION": v}}  # noqa: E731
check("the same or an older version: refused", "already" in why(mk(**at("1.1.0"))) and "already" in why(mk(**at("1.0.9"))))
check("a file outside the list: refused", "damaged" in why(mk(files={**payload["files"], "../../etc/passwd": "x"})) and "damaged" in why(mk(files={**payload["files"], "guard.py": "x"})))
check("code that does not compile: refused", "does not fit" in why(mk(files={**payload["files"], "ble.py": "def ("})))

# ---- the whole way: website -> streamer -> fastbox.py -> new files -----------------------------------------------------------------
box = fastbox.Box()
killed = []
fastbox.os = types.SimpleNamespace(**{**vars(os), "kill": lambda pid, sig: killed.append(sig)})
Site.release = good
out = []
stream.print = lambda *a, **k: out.append(" ".join(map(str, a)))
threading.Thread(target=stream.heartbeat_loop, daemon=True, args=({"backend_url": API, "device_id": "FB-TEST01", "device_secret": "s", "version": "1.1.0",
                                                                   "can": ["restart", "update"]}, types.SimpleNamespace(signal=True))).start()
for _ in range(50):
    if any("command" in x for x in out):
        break
    threading.Event().wait(0.1)
check("the streamer reports version and abilities, and passes the command on", Site.heard[0] == {"signal": True, "version": "1.1.0", "can": ["restart", "update"]} and "command: update" in out)
box.obey("update")
check("the new files are in place and the service restarts", (home / "VERSION").read_text().strip() == "1.2.0" and "NEW = 1" in (home / "portal.py").read_text(encoding="utf-8") and len(killed) == 1)
check("the old ones are kept until it works", update.pending() and (state / "previous/VERSION").read_text().strip() == "1.1.0")
guard.main()
box.reached_website()
check("reaching the website confirms it", not update.pending() and update.note() == "")
guard.main()
check("after that nothing goes back", (home / "VERSION").read_text().strip() == "1.2.0")

# ---- updates that go wrong -----------------------------------------------------------------------------------------------------------
Site.release = build("1.3.0", fastbox="raise SystemExit(1)\n")
before = (home / "fastbox.py").read_bytes()
box.obey("update")
check("a broken but signed version is installed", (home / "VERSION").read_text().strip() == "1.3.0")
for _ in range(3):
    subprocess.run([sys.executable, str(ROOT / "pi/guard.py")], capture_output=True)
check("three starts are allowed", (home / "VERSION").read_text().strip() == "1.3.0")
r = subprocess.run([sys.executable, str(ROOT / "pi/guard.py")], capture_output=True, text=True)
check("then the old software is back", r.returncode == 0 and (home / "VERSION").read_text().strip() == "1.2.0" and (home / "fastbox.py").read_bytes() == before, r.stdout + r.stderr)
Site.heard.clear()
box.reached_website(); box.reached_website()
check("the owner is told, once", len(Site.heard) == 1 and "did not start" in Site.heard[0]["note"] and "signal" not in Site.heard[0], Site.heard)
version, files = update.check(build("1.4.0"))
update.install(version, files)
p = json.loads((state / "pending.json").read_text())
guard.save(state / "pending.json", {**p, "state": "copying"})
(home / "ble.py").write_text("half a fi")
guard.main()
check("a power cut in the middle: the old software is back at once", (home / "VERSION").read_text().strip() == "1.2.0" and "class" in (home / "ble.py").read_text(encoding="utf-8"))
(state / "pending.json").write_text("{broken")
guard.main()
check("a damaged note does not stop the box", (home / "VERSION").read_text().strip() == "1.2.0" and not update.pending())
Site.release, killed[:] = {**good, "sig": "x"}, []
Site.heard.clear()
box.obey("update")
check("a refused update changes nothing and says why", not killed and "not signed" in Site.heard[0]["note"] and (home / "VERSION").read_text().strip() == "1.2.0")
ran = []
fastbox.subprocess = types.SimpleNamespace(run=lambda a, **k: ran.append(a))
box.obey("restart")
check("restart reboots the Pi", ran == [["systemctl", "reboot"]])
box.obey("rm -rf /")
check("anything else is ignored", len(ran) == 1)
print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
