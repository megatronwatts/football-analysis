"""Checks for making boxes in the admin panel and registering them:  python site/tools/test_boxes.py
Throwaway SQLite file, no network."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.update(SQLITE_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40)
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
from fastapi.testclient import TestClient  # noqa: E402

import _routes_admin as radmin  # noqa: E402
import _security as sec  # noqa: E402
import _store as db  # noqa: E402
import index  # noqa: E402

c, bad = TestClient(index.app), 0


def check(name, cond, extra=""):
    global bad
    bad += not cond
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   {extra}"))


def admin(role):
    radmin.create_admin(f"{role}@t.test", role, role, "a long password 1")
    r = c.post("/api/admin/auth/login", json={"email": f"{role}@t.test", "password": "a long password 1"}).json()
    v = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": sec.totp_code(r["secret"])}).json()
    return {"Authorization": "Bearer " + v["token"]}


def user(email):
    return {"Authorization": "Bearer " + c.post("/api/signup", json={"email": email, "password": "password1"}).json()["token"]}


S, F, U, V = admin("super"), admin("finance"), user("u@t.test"), user("v@t.test")
post = lambda path, h, **body: c.post(path, headers=h, json=body)  # noqa: E731

check("needs an admin", c.post("/api/admin/boxes", json={"count": 1}).status_code == 401 and post("/api/admin/boxes", U, count=1).status_code == 401)
check("finance cannot add boxes", post("/api/admin/boxes", F, count=1).status_code == 403)
r = post("/api/admin/boxes", S, count=3)
gen = r.json()["boxes"]
check("three random boxes", r.status_code == 200 and len({b["id"] for b in gen}) == 3 and all(len(b["secret"]) == 10 for b in gen), r.text)
check("secrets are stored hashed", all(b["secret"] not in str(db.device(b["id"])) for b in gen))
check("a chosen id and secret", post("/api/admin/boxes", S, boxes=[{"id": "100234", "secret": "83920174"}]).status_code == 200)
check("the same id again is refused", post("/api/admin/boxes", S, boxes=[{"id": "100234", "secret": "83920175"}]).status_code == 409)
check("same id in other capitals is refused", post("/api/admin/boxes", S, boxes=[{"id": gen[0]["id"].lower(), "secret": "83920175"}]).status_code == 409)
for s in ("1234567", "11111111", "12345678", "has space1", "100999xx/"):
    check(f"weak or bad secret refused ({s})", post("/api/admin/boxes", S, boxes=[{"id": "100999", "secret": s}]).status_code == 400)
r = post("/api/admin/boxes", S, boxes=[{"id": "good-1", "secret": "83920174"}, {"id": "bad id", "secret": "83920174"}])
check("one bad row stores nothing", r.status_code == 400 and not db.device("good-1"))
check("batch limit, zero, nonsense", all(post("/api/admin/boxes", S, count=n).status_code == 400 for n in (0, 51, -1, "x")))

g = gen[0]
hb = lambda did, s: c.post("/api/device/heartbeat", headers={"X-Device-Id": did, "X-Device-Secret": s}, json={"signal": False})  # noqa: E731
r = post("/api/devices/claim", U, device_id=g["id"].lower(), secret=g["secret"], name="Lounge")
check("the owner registers it, any capitals", r.status_code == 200 and r.json()["device_id"] == g["id"], r.text)
check("someone else cannot", post("/api/devices/claim", V, device_id=g["id"], secret=g["secret"]).status_code == 409)
check("a wrong secret is refused", post("/api/devices/claim", V, device_id="100234", secret="83920170").status_code == 400)
check("the box can report in", hb(g["id"], g["secret"]).json().get("registered") is True)
check("a registered box keeps its secret", post(f"/api/admin/boxes/{g['id']}/secret", S).status_code == 409)
check("a used box cannot be deleted", c.delete(f"/api/admin/boxes/{g['id']}", headers=S).status_code == 409)
post(f"/api/admin/devices/{g['id']}/unpair", S, reason="sold")
new = post(f"/api/admin/boxes/{g['id']}/secret", S).json()["boxes"][0]["secret"]
check("after unpairing, a new secret replaces the old", hb(g["id"], g["secret"]).status_code == 401 and hb(g["id"], new).status_code == 200)
check("an unused box can be deleted", c.delete(f"/api/admin/boxes/{gen[1]['id']}", headers=S).status_code == 200 and not db.device(gen[1]["id"]))
for i in range(9):
    r = post("/api/devices/claim", V, device_id=gen[2]["id"], secret=f"wrong-guess-{i}")
check("guessing is throttled", r.status_code == 429)

# ---- restart and update from the website ------------------------------------------------------------------------
import time  # noqa: E402

D, W = gen[2]["id"], gen[2]["secret"]
index.limiter.fails.clear()
post("/api/devices/claim", U, device_id=D, secret=W)
beat = lambda **b: c.post("/api/device/heartbeat", headers={"X-Device-Id": D, "X-Device-Secret": W}, json=b).json()  # noqa: E731
mine = lambda: next(d for d in c.get("/api/me", headers=U).json()["devices"] if d["id"] == D)  # noqa: E731
beat(signal=True)
check("a box with the old software reports in as before", mine()["online"] and mine()["signal"] and mine()["version"] is None and not mine()["can_restart"])
check("and cannot be restarted from the website", post(f"/api/devices/{D}/restart", U).status_code == 409 and "command" not in beat(signal=True))
beat(signal=True, version="1.1.0", can=["restart", "update", "rm"])
check("a newer one says what it can do", mine()["version"] == "1.1.0" and mine()["can_restart"] and mine()["can_update"] and "rm" not in db.device(D)["can"])
check("only the owner can restart it", post(f"/api/devices/{D}/restart", V).status_code == 404)
check("restart asked", post(f"/api/devices/{D}/restart", U).status_code == 200 and mine()["command"] == "restart")
check("a set-up check does not use the command up", "command" not in beat(signal=False))
check("the streamer gets it, once", beat(signal=True, version="1.1.0", can=["restart"]).get("command") == "restart"
      and "command" not in beat(signal=True, version="1.1.0", can=["restart", "update"]) and mine()["command"] is None)
post(f"/api/devices/{D}/restart", U)
db.run("UPDATE devices SET command_at = ? WHERE id = ?", (int(time.time()) - 700, D))
check("an old command is dropped", mine()["command"] is None and "command" not in beat(signal=True, version="1.1.0", can=["restart", "update"]))
rel = lambda: c.get("/api/device/release", headers={"X-Device-Id": D, "X-Device-Secret": W})  # noqa: E731
index.RELEASE = {}
check("no release: nothing to update to", not mine()["update_available"] and post(f"/api/devices/{D}/update", U).status_code == 409 and rel().status_code == 404)
index.RELEASE = {"version": "1.1.0", "payload": "x", "sig": "y"}
check("the same version is no update", not mine()["update_available"])
index.RELEASE = {"version": "1.10.0", "payload": "x", "sig": "y"}
check("1.10.0 is newer than 1.1.0", mine()["update_available"] and mine()["latest"] == "1.10.0")
db.set_live(D, int(time.time()) + 600)
check("not while live", post(f"/api/devices/{D}/update", U).status_code == 409)
db.set_live(D, 0)
check("update asked, delivered, downloaded", post(f"/api/devices/{D}/update", U).status_code == 200
      and beat(signal=True, version="1.1.0", can=["restart", "update"]).get("command") == "update" and rel().json()["version"] == "1.10.0")
check("the release needs the box's secret", c.get("/api/device/release", headers={"X-Device-Id": D, "X-Device-Secret": "nope-nope"}).status_code == 401)
beat(version="1.1.0", note="The update is not signed by FastBet")
check("what went wrong reaches the owner, the picture status stays", "not signed" in mine()["note"] and mine()["signal"])
db.run("UPDATE devices SET last_seen = 1 WHERE id = ?", (D,))
check("an offline box cannot be restarted", post(f"/api/devices/{D}/restart", U).status_code == 409)

log = str(db.run("SELECT * FROM audit_log"))
check("audited, without secrets", "boxes_added" in log and "box_secret_reset" in log and g["secret"] not in log and new not in log and radmin.verify_audit()["ok"])
print("\nall passed" if not bad else f"\n{bad} FAILED")
sys.exit(bool(bad))
