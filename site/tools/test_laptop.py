"""Checks for the laptop-as-pod mode:  python site/tools/test_laptop.py

A box listed in LAPTOP_WORKER_DEVICES never gets a RunPod pod: Go Live waits for the laptop's worker, which
registers its https tunnel address. A fake worker answers /health and /finish.
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HITS = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        HITS.append(self.path)
        self._send({"ok": True, "ready": True, "stream_live": True})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        HITS.append("POST " + self.path)
        self._send({"saved": True})


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
WORKER = f"http://127.0.0.1:{srv.server_port}"

tmp = tempfile.mkdtemp()
os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40, DEV_LOG_EMAILS="1", WEB_URL="http://web.test",
                  PUBLIC_URL="https://api.test", LAPTOP_WORKER_DEVICES="lap-box",
                  LAPTOP_WORKER_HOSTS="trycloudflare.com,127.0.0.1")
for k in ("RUNPOD_API_KEY", "POD_IMAGE", "LOCAL_WORKER_URL", "LOCAL_PODS"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from fastapi.testclient import TestClient  # noqa: E402

import _security as sec  # noqa: E402
import _store as db  # noqa: E402
import index  # noqa: E402

c = TestClient(index.app)
ok = []


def check(name, cond):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def make_box(did):
    salt = sec.new_salt()
    db.create_device(did, salt, sec.hash_secret("pairing99", salt), "")
    return {"X-Device-Id": did, "X-Device-Secret": "pairing99"}


lap, other = make_box("lap-box"), make_box("other-box")
tok = c.post("/api/signup", json={"email": "a@b.co", "password": "password1"}).json()["token"]
me = {"Authorization": "Bearer " + tok}
for did, h in (("lap-box", lap), ("other-box", other)):
    r = c.post("/api/devices/claim", headers=me, json={"device_id": did, "secret": "pairing99"})
    check(f"claim {did}", r.status_code == 200)

check("allowed host: https tunnel", index.laptop_url_ok("https://quiet-fox-1.trycloudflare.com") == "https://quiet-fox-1.trycloudflare.com")
check("rejects other hosts", index.laptop_url_ok("https://evil.example.com") is None)
check("rejects a look-alike host", index.laptop_url_ok("https://nottrycloudflare.com") is None)
check("rejects plain http on a tunnel", index.laptop_url_ok("http://a.trycloudflare.com") is None)
check("rejects a path", index.laptop_url_ok("https://a.trycloudflare.com/x") is None)
check("rejects credentials", index.laptop_url_ok("https://u:p@a.trycloudflare.com") is None)
check("http loopback only when listed", index.laptop_url_ok(WORKER) == WORKER)

check("other box: no laptop endpoint", c.get("/api/device/laptop-worker", headers=other).status_code == 403)
check("bad secret refused", c.get("/api/device/laptop-worker", headers={**lap, "X-Device-Secret": "nope"}).status_code == 401)
r = c.get("/api/device/laptop-worker", headers=lap)
env = r.json().get("env", {})
check("laptop gets worker settings", r.status_code == 200 and env.get("DEVICE_ID") == "lap-box"
      and env["RESULTS_URL"] == "https://api.test/api/device/results" and env["WORKER_TOKEN"]
      and "RUNPOD" not in json.dumps(env))

check("before the laptop registers: waiting, no pod", c.post("/api/devices/lap-box/golive", headers=me).json()["status"] == "starting")
check("bad address refused", c.post("/api/device/laptop-worker", headers=lap, json={"url": "https://evil.example.com"}).status_code == 400)
check("register", c.post("/api/device/laptop-worker", headers=lap, json={"url": WORKER}).json() == {"ok": True, "restart": False})
ep = c.get("/api/device/endpoint", headers=lap).json()
check("Pi is pointed at the laptop worker", ep.get("status") == "ready" and ep["ws_url"] == WORKER.replace("http", "ws") + "/ingest"
      and ep["worker_token"] == env["WORKER_TOKEN"])
s = c.get("/api/devices/lap-box/session", headers=me).json()
check("browser gets the laptop's state + video urls", s["status"] == "ready" and s["stream_url"].startswith(WORKER + "/stream.mjpg?vt=")
      and s["state_url"].startswith(WORKER + "/state?vt="))
other_s = c.get("/api/devices/other-box/session", headers=me).json()
check("other box untouched (no pod yet)", other_s["status"] == "none")

r = c.post("/api/devices/lap-box/stop", headers=me).json()
check("End stream saves through the laptop worker", r["saved"] is True and "POST /finish" in HITS and r["status"] == "stopped")
check("after End stream the address is forgotten", c.get("/api/devices/lap-box/session", headers=me).json()["status"] == "none")
check("laptop is told to start a fresh worker", c.post("/api/device/laptop-worker", headers=lap, json={"url": WORKER}).json()["restart"] is True)
check("then it can register again", c.post("/api/device/laptop-worker", headers=lap, json={"url": WORKER}).json()["restart"] is False)
c.post("/api/devices/lap-box/golive", headers=me)
check("worker asking to stop (full time) also resets it", c.post("/api/device/done", headers={"X-Worker-Token": env["WORKER_TOKEN"]},
      json={"device_id": "lap-box"}).status_code == 200 and index.laptop_url("lap-box") is None
      and c.post("/api/device/laptop-worker", headers=lap, json={"url": WORKER}).json()["restart"] is True)
c.post("/api/device/laptop-worker", headers=lap, json={"url": WORKER})
index._laptop["lap-box"]["seen"] -= index.LAPTOP_TTL + 1
check("address expires when the laptop goes quiet", index.laptop_url("lap-box") is None)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
