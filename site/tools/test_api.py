"""API checks on a throwaway SQLite database:  python site/tools/test_api.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40, LOCAL_WORKER_URL="http://127.0.0.1:9",  # nothing listens on :9
                  DEV_LOG_EMAILS="1", WEB_URL="http://web.test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from fastapi.testclient import TestClient  # noqa: E402

import _security as sec  # noqa: E402
import index  # noqa: E402

c = TestClient(index.app)
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def auth(tok):
    return {"Authorization": "Bearer " + tok}


check("health", c.get("/api/health").json()["ok"])
check("signup rejects bad email", c.post("/api/signup", json={"email": "nope", "password": "12345678"}).status_code == 400)
check("signup rejects short password", c.post("/api/signup", json={"email": "a@b.co", "password": "123"}).status_code == 400)
r = c.post("/api/signup", json={"email": "Alice@Example.com", "password": "alicepass1"})
check("signup ok", r.status_code == 200 and r.json()["email"] == "alice@example.com")
alice = r.json()["token"]
check("duplicate email refused", c.post("/api/signup", json={"email": "alice@example.com", "password": "x" * 8}).status_code == 409)
check("login wrong password", c.post("/api/login", json={"email": "alice@example.com", "password": "wrongpass"}).status_code == 401)
check("login unknown email", c.post("/api/login", json={"email": "who@example.com", "password": "wrongpass"}).status_code == 401)
check("login ok (case-insensitive email)", c.post("/api/login", json={"email": "ALICE@example.com", "password": "alicepass1"}).status_code == 200)
check("me needs login", c.get("/api/me").status_code == 401)
check("forged session refused", c.get("/api/me", headers=auth(sec.sign({"kind": "session", "uid": "x", "exp": 9e9}, "wrong"))).status_code == 401)
check("me ok, no devices", c.get("/api/me", headers=auth(alice)).json()["devices"] == [])

check("admin needs token", c.post("/api/admin/devices", json={}).status_code == 401)
r = c.post("/api/admin/devices", json={"device_id": "pitch-01", "name": "Box"}, headers={"X-Admin-Token": "a" * 40})
check("admin creates device", r.status_code == 200 and r.json()["device_id"] == "pitch-01")
code = r.json()["secret"]

r = c.get("/api/device/endpoint", headers={"X-Device-Id": "pitch-01", "X-Device-Secret": "bad"})
check("pi with wrong secret refused", r.status_code == 401)
r = c.get("/api/device/endpoint", headers={"X-Device-Id": "pitch-01", "X-Device-Secret": code})
check("pi before registration -> unregistered", r.json().get("status") == "unregistered")

check("claim with wrong code refused", c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": "nope"}, headers=auth(alice)).status_code == 400)
r = c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": code, "name": "Living room"}, headers=auth(alice))
check("claim ok", r.status_code == 200 and r.json()["devices"][0]["name"] == "Living room")

bob = c.post("/api/signup", json={"email": "bob@example.com", "password": "bobpass12"}).json()["token"]
check("other account cannot claim it", c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": code}, headers=auth(bob)).status_code == 409)
check("other account cannot open it", c.get("/api/devices/pitch-01/session", headers=auth(bob)).status_code == 404)
check("other account cannot list its matches", c.get("/api/devices/pitch-01/matches", headers=auth(bob)).status_code == 404)

r = c.get("/api/devices/pitch-01/session", headers=auth(alice))
check("owner session: worker down -> starting, no URLs", r.json()["status"] == "starting" and "state_url" not in r.json())
pi = {"X-Device-Id": "pitch-01", "X-Device-Secret": code}
r = c.get("/api/device/endpoint", headers=pi)
check("pi after registration but before Go Live -> idle (no GPU spend)", r.json().get("status") == "idle")
check("heartbeat needs the secret", c.post("/api/device/heartbeat", json={}, headers={"X-Device-Id": "pitch-01", "X-Device-Secret": "bad"}).status_code == 401)
check("device offline before any heartbeat", c.get("/api/me", headers=auth(alice)).json()["devices"][0]["online"] is False)
r = c.post("/api/device/heartbeat", json={"signal": True}, headers=pi)
check("heartbeat ok", r.status_code == 200 and r.json()["registered"] is True and r.json()["live"] is False)
d0 = c.get("/api/me", headers=auth(alice)).json()["devices"][0]
check("device now online with a picture", d0["online"] is True and d0["signal"] is True and d0["live"] is False)
check("other account cannot Go Live", c.post("/api/devices/pitch-01/golive", headers=auth(bob)).status_code == 404)
r = c.post("/api/devices/pitch-01/golive", headers=auth(alice))
check("Go Live starts the pod (worker down -> starting)", r.status_code == 200 and r.json()["status"] == "starting")
check("device is live after Go Live", c.get("/api/me", headers=auth(alice)).json()["devices"][0]["live"] is True)
r = c.get("/api/device/endpoint", headers=pi)
check("pi after Go Live -> waits for worker", r.json().get("status") == "starting")

summary = {"device_id": "pitch-01", "score": [2, 1], "minute": "90+2'", "events": [{"event": "goal", "team": "home", "minute": "12'"}],
           "stats": {"possession_pct": {"home": 55, "away": 45}}}
tok = index.worker_token_for("pitch-01")
os.environ["RUNPOD_API_KEY"] = "rp_secret_key"
index.RUNPOD_KEY = "rp_secret_key"
check("pods are never given the RunPod key", "rp_secret_key" not in json.dumps(index.worker_env("pitch-01")))
check("each device gets its own worker token", index.worker_token_for("pitch-01") != index.worker_token_for("pitch-02"))
check("results need worker token", c.post("/api/device/results", json=summary, headers={"X-Worker-Token": "bad"}).status_code == 401)
check("the shared secret is not a worker token", c.post("/api/device/results", json=summary, headers={"X-Worker-Token": "w" * 40}).status_code == 401)
check("one device's token cannot save for another device",
      c.post("/api/device/results", json=dict(summary, device_id="other-box"), headers={"X-Worker-Token": tok}).status_code in (400, 401))
r = c.post("/api/device/results", json=summary, headers={"X-Worker-Token": tok})
check("results saved", r.status_code == 200)
mid = r.json()["saved"]
lst = c.get("/api/devices/pitch-01/matches", headers=auth(alice)).json()
check("owner lists the match", len(lst) == 1 and lst[0]["score"] == "2-1")
m = c.get(f"/api/matches/{mid}", headers=auth(alice)).json()
check("owner opens the match", m["score"] == [2, 1] and m["stats"]["possession_pct"]["home"] == 55)
check("other account cannot open the match", c.get(f"/api/matches/{mid}", headers=auth(bob)).status_code == 404)

check("done needs the device's token", c.post("/api/device/done", json={"device_id": "pitch-01"}, headers={"X-Worker-Token": "bad"}).status_code == 401)
r = c.post("/api/device/done", json={"device_id": "pitch-01"}, headers={"X-Worker-Token": tok})
check("pod can ask to be stopped (no RunPod key involved)", r.status_code == 200)
check("live is cleared after done", c.get("/api/me", headers=auth(alice)).json()["devices"][0]["live"] is False)
r = c.post("/api/devices/pitch-01/stop", headers=auth(alice))
check("End stream answers even when the worker is down", r.status_code == 200 and r.json()["saved"] is False)

# ---- password reset, profile
import io, contextlib  # noqa: E402,E401
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    r = c.post("/api/password/forgot", json={"email": "alice@example.com"})
    r2 = c.post("/api/password/forgot", json={"email": "nobody@example.com"})
check("forgot answers ok for known and unknown emails alike", r.json() == r2.json() == {"ok": True})
link = [ln for ln in buf.getvalue().splitlines() if "/reset?token=" in ln]
check("reset link emailed only for the real account", len(link) == 1 and "alice@example.com" not in link[0].split("token=")[-1])
rtok = link[0].split("token=")[-1].strip()
check("reset rejects short password", c.post("/api/password/reset", json={"token": rtok, "password": "123"}).status_code == 400)
check("reset rejects forged token", c.post("/api/password/reset", json={"token": "x.y", "password": "newpass123"}).status_code == 400)
check("session token is not a reset token", c.post("/api/password/reset", json={"token": alice, "password": "newpass123"}).status_code == 400)
r = c.post("/api/password/reset", json={"token": rtok, "password": "newpass123"})
check("reset works and signs in", r.status_code == 200 and r.json()["email"] == "alice@example.com")
check("old password no longer works", c.post("/api/login", json={"email": "alice@example.com", "password": "alicepass1"}).status_code == 401)
check("new password works", c.post("/api/login", json={"email": "alice@example.com", "password": "newpass123"}).status_code == 200)
check("reset link is single use", c.post("/api/password/reset", json={"token": rtok, "password": "another1234"}).status_code == 400)
check("profile name saved", c.put("/api/me", json={"name": "Alice"}, headers=auth(alice)).status_code == 200
      and c.get("/api/me", headers=auth(alice)).json()["name"] == "Alice")

check("owner removes device", c.delete("/api/devices/pitch-01", headers=auth(alice)).status_code == 200)
check("device list empty again", c.get("/api/me", headers=auth(alice)).json()["devices"] == [])
check("bob can claim it after removal", c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": code}, headers=auth(bob)).status_code == 200)

check("new owner does not see the old owner's matches", c.get("/api/devices/pitch-01/matches", headers=auth(bob)).json() == [])

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed" + (f"; FAILED: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
