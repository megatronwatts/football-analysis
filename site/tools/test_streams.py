"""Checks for stream set-up, invite-only streams, schedules, chat, sessions, email codes and saved banks:  python site/tools/test_streams.py

Throwaway SQLite file, a fake worker and logged (not sent) emails. No money moves and no key is needed.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

STATE = {"ready": True, "stream_live": True, "analysis_active": True, "phase": "playing", "score": [1, 0], "minute": "20'", "clock": "20:00", "events": []}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, o):
        raw = json.dumps(o).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._send({"ok": True, "ready": True, "stream_live": True} if self.path.startswith("/health") else STATE)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        self._send({"saved": False})


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(SQLITE_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40, WORKER_TOKEN_SECRET="w" * 40,
                  ADMIN_TOKEN="a" * 40, LOCAL_WORKER_URL=f"http://127.0.0.1:{srv.server_port}", DEV_LOG_EMAILS="1", CASH_ENABLED="1",
                  PAYMENT_WEBHOOK_SECRET="x" * 30, SANDBOX_AUTOCOMPLETE="1")
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
from fastapi.testclient import TestClient  # noqa: E402

import _store as db  # noqa: E402
import index  # noqa: E402

c = TestClient(index.app)
bad = []


def check(name, ok):
    print(("ok    " if ok else "FAIL  ") + name)
    if not ok:
        bad.append(name)


def join(n, **k):
    r = c.post("/api/signup", json={"email": f"{n}@example.test", "password": "password-1", **k}, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def mailed(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn()
    m = re.search(r"code is (\d{6})", buf.getvalue())
    return r, m and m.group(1)


ann, bob, cat = join("ann", role="streamer"), join("bob"), join("cat")
box = c.post("/api/admin/devices", json={}, headers={"X-Admin-Token": "a" * 40}).json()
did, dh = box["device_id"], {"X-Device-Id": box["device_id"], "X-Device-Secret": box["secret"]}
check("box claimed", c.post("/api/devices/claim", json=box, headers=ann).status_code == 200)
check("role kept from sign-up", c.get("/api/me/prefs", headers=ann).json()["role"] == "streamer")
beat = lambda: c.post("/api/device/heartbeat", json={"signal": True}, headers=dh).json()  # noqa: E731

# auto-start
check("heartbeat does not go live by default", beat()["live"] is False)
c.put("/api/me/prefs", json={"auto_start": True}, headers=ann)
check("auto-start waits for the box to reconnect", beat()["live"] is False)
db.run("UPDATE devices SET last_seen = ? WHERE id = ?", (db.now() - 600, did))
check("auto-start goes live when the box comes back", beat()["live"] is True)
r = c.post(f"/api/devices/{did}/stop", headers=ann).json()
check("ending gives a summary", r["summary"]["peak_viewers"] == 0 and r["summary"]["cash"]["wagered"] == 0)
check("it stays ended while the box is online", beat()["live"] is False)
c.put("/api/me/prefs", json={"auto_start": False}, headers=ann)

# schedules and reminders
t = db.now()
check("past times are refused", c.post("/api/schedules", json={"game": "Football", "starts_at": t - 5}, headers=ann).status_code == 400)
check("no box, no schedule", c.post("/api/schedules", json={"game": "Football", "starts_at": t + 900}, headers=bob).status_code == 409)
s = c.post("/api/schedules", json={"game": "Football", "starts_at": t + 200}, headers=ann).json()
p = c.post("/api/schedules", json={"game": "Football", "starts_at": t + 900, "visibility": "invite"}, headers=ann).json()
seen = c.get("/api/schedules", headers=bob).json()["items"]
check("bettors see public plans only", [x["id"] for x in seen] == [s["id"]] and seen[0]["streamer"] == "ann")
check("private plan: no reminder for strangers", c.post(f"/api/schedules/{p['id']}/reminder", headers=bob).status_code == 404)
check("reminder set", c.post(f"/api/schedules/{s['id']}/reminder", headers=bob).json()["reminded"] is True)
n = [c.get("/api/notifications?category=games", headers=bob).json()["items"] for _ in range(2)][1]
check("the reminder arrives once", [x["kind"] for x in n] == ["reminder"] and n[0]["title"].startswith("Game Starting in"))
check("only the owner removes a plan", c.delete(f"/api/schedules/{s['id']}", headers=bob).status_code == 404)

# invite only
check("go live, invite only", c.post(f"/api/devices/{did}/golive", json={"game": "Football", "visibility": "invite"}, headers=ann).status_code == 200)
check("hidden from others", c.get("/api/games", headers=bob).json()["games"] == [] and len(c.get("/api/games", headers=ann).json()["games"]) == 1)
for path in ("", "/markets", "/activity"):
    check("refused " + (path or "/"), c.get(f"/api/games/{did}{path}", headers=bob).status_code == 403)
check("no bets either", c.post(f"/api/games/{did}/bets", json={"market": "result", "pick": "home", "stake": 100}, headers=bob).status_code == 403)
check("a wrong link does not work", c.get(f"/api/games/{did}?invite=nope", headers=bob).status_code == 403)
inv = c.get("/api/me/streaming", headers=ann).json()["invite"]
g = c.get(f"/api/games/{did}?invite={inv}", headers=bob)
check("the link lets bob in", g.status_code == 200 and len(c.get("/api/games", headers=bob).json()["games"]) == 1)
check("bob counts as a viewer", c.get(f"/api/games/{did}/activity", headers=bob).json()["viewers"] == 1)
c.post("/api/me/invite/reset", headers=ann)
check("a new link ends the old one", c.get(f"/api/games/{did}?invite={inv}", headers=bob).status_code == 403)
c.put("/api/me/prefs", json={"visibility": "public"}, headers=ann)

# chat and reactions
a = c.post(f"/api/games/{did}/comments", json={"body": "  up   Arsenal "}, headers=bob).json()
check("comment shows", a["comments"][0]["body"] == "up Arsenal" and a["comments"][0]["username"] == "bob")
cid = a["comments"][0]["id"]
check("others cannot remove it", c.delete(f"/api/games/{did}/comments/{cid}", headers=cat).status_code == 404)
check("the streamer can", c.delete(f"/api/games/{did}/comments/{cid}", headers=ann).json()["comments"] == [])
for _ in range(2):
    a = c.post(f"/api/games/{did}/reactions", json={"side": "home", "emoji": "fire"}, headers=bob)
check("reactions add up", a.json()["reactions"]["home"]["fire"] == 2)
check("unknown reaction refused", c.post(f"/api/games/{did}/reactions", json={"side": "home", "emoji": "x"}, headers=bob).status_code == 400)
check("chat has a speed limit", 429 in [c.post(f"/api/games/{did}/comments", json={"body": "hi"}, headers=cat).status_code for _ in range(14)])

# Naira: deposit, saved banks, bet, withdrawal
k = lambda n: {**bob, "Idempotency-Key": "key-for-test-" + n}  # noqa: E731
c.put("/api/cash/profile", json={"dob": "1990-01-01"}, headers=bob)
dep = c.post("/api/cash/deposits", json={"amount_kobo": 1_000_000}, headers=k("d")).json()
check("deposit gives an account to pay into", dep["transfer"]["bank_name"].startswith("Test Bank") and dep["status"] == "pending")
c.post("/api/cash/sandbox/complete-deposit", json={"deposit_id": dep["id"]}, headers=bob)
check("deposit confirmed", c.get(f"/api/cash/deposits/{dep['id']}", headers=bob).json()["status"] == "succeeded")
check("another user cannot read it", c.get(f"/api/cash/deposits/{dep['id']}", headers=cat).status_code == 404)
check("wallet notice", any("₦10,000.00 added" in x["body"] for x in c.get("/api/notifications?category=wallet", headers=bob).json()["items"]))
add = lambda num, **x: c.post("/api/cash/banks", json={"bank_code": "035", "bank_name": "Wema Bank", "account_number": num, "account_name": "Bob", **x}, headers=bob)  # noqa: E731
b1 = add("0123456789").json()["items"]
check("first bank is the default and is masked", b1[0]["is_default"] and "0123456789" not in json.dumps(b1) and b1[0]["account_last4"] == "6789")
check("same account twice refused", add("0123456789").status_code == 409)
check("bad number refused", add("123").status_code == 400)
b2 = add("9876543210").json()["items"]
check("default must be replaced before removal", c.delete(f"/api/cash/banks/{b1[0]['id']}", headers=bob).status_code == 409)
check("another user's bank is not usable", c.post("/api/cash/withdrawals", json={"amount_kobo": 100_000, "bank_id": b1[0]["id"]}, headers={**cat, "Idempotency-Key": "key-for-test-c"}).status_code == 404)
w = c.post("/api/cash/withdrawals", json={"amount_kobo": 100_000, "bank_id": b2[1]["id"]}, headers=k("w")).json()
check("withdrawal to a saved bank", w["status"] == "pending" and w["account_last4"] == "3210" and w["balance_kobo"] == 900_000)
m = c.get(f"/api/games/{did}", headers=bob).json()["markets"]["result"]["options"][0]
r = c.post(f"/api/games/{did}/bets", json={"market": "result", "pick": m["pick"], "stake_kobo": 50_000, "currency": "NGN", "odds": m["odds"]}, headers=k("b"))
check("cash bet", r.status_code == 200 and r.json()["bet"]["currency"] == "NGN")
check("totals keep the currencies apart", c.get(f"/api/games/{did}/activity?currency=NGN", headers=bob).json()["wagered"] == 50_000
      and c.get(f"/api/games/{did}/activity", headers=bob).json()["wagered"] == 0)
r = c.post(f"/api/devices/{did}/stop", headers=ann).json()["summary"]
check("summary has viewers and cash", r["peak_viewers"] >= 1 and r["cash"]["wagered"] == 50_000)
st = c.get("/api/me/streaming", headers=ann).json()
check("stream stats", st["streams"] == 2 and st["viewers"] == 1 and st["most_played"] == "Football")

# private profile
c.put("/api/me/prefs", json={"public_profile": False}, headers=bob)
check("private profile hidden", c.get("/api/leaderboard/users/bob", headers=cat).status_code == 404 and c.get("/api/leaderboard/users/bob", headers=bob).status_code == 200)

# sessions, email codes
ss = c.get("/api/me/sessions", headers=bob).json()["items"]
check("session listed", len(ss) == 1 and ss[0]["current"] and ss[0]["agent"] == "Chrome on Windows")
two = c.post("/api/login", json={"email": "bob@example.test", "password": "password-1"}).json()["token"]
other = {"Authorization": "Bearer " + two}
sid = next(x["id"] for x in c.get("/api/me/sessions", headers=other).json()["items"] if x["current"])
c.delete(f"/api/me/sessions/{sid}", headers=bob)
check("one session can be ended", c.get("/api/me", headers=other).status_code == 401 and c.get("/api/me", headers=bob).status_code == 200)
old = index.sec.sign({"kind": "session", "uid": db.user_by_email("bob@example.test")["id"], "exp": db.now() + 99, "ep": 0}, "s" * 40)
check("sign-ins from before this release still work", c.get("/api/me", headers={"Authorization": "Bearer " + old}).status_code == 200)
check("two-step needs a confirmed email", c.put("/api/me/two-factor", json={"on": True}, headers=bob).status_code == 409)
r, code = mailed(lambda: c.post("/api/me/verify/start", headers=bob).json())
check("wrong code refused", c.post("/api/me/verify/confirm", json={**r, "code": "000000" if code != "000000" else "1"}, headers=bob).status_code == 400)
check("email confirmed", c.post("/api/me/verify/confirm", json={**r, "code": code}, headers=bob).status_code == 200 and c.get("/api/me", headers=bob).json()["email_verified"])
check("two-step on", c.put("/api/me/two-factor", json={"on": True}, headers=bob).json()["on"])
r, code = mailed(lambda: c.post("/api/login", json={"email": "bob@example.test", "password": "password-1"}).json())
check("sign-in now asks for a code", r.get("needs_code") and "token" not in r)
check("verify tickets do not sign in", c.post("/api/me/verify/confirm", json={**r, "code": code}, headers=bob).status_code == 400)
check("the code signs in", "token" in c.post("/api/login/code", json={**r, "code": code}).json())

check("support message", c.post("/api/support", json={"topic": "Bets", "message": "Where is my bet?"}, headers=cat).json()["ok"])
check("support needs a topic", c.post("/api/support", json={"topic": "x", "message": "hello there"}, headers=cat).status_code == 400)
check("account deletion cleans up", c.request("DELETE", "/api/me", json={"password": "password-1"}, headers=cat).status_code == 200
      and not db.run("SELECT id FROM user_sessions WHERE user_id NOT IN (SELECT id FROM users)"))
print(f"\n{len(bad)} failed" if bad else "\nall passed")
os._exit(1 if bad else 0)
