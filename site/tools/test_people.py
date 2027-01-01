"""Checks for profile photos, files with support messages and referral codes:  python site/tools/test_people.py
Throwaway SQLite file, no network."""
import base64
import os
import sys
import tempfile
from pathlib import Path

os.environ.update(SQLITE_PATH=os.path.join(tempfile.mkdtemp(), "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40)
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import _routes_admin as radmin  # noqa: E402
import _routes_people as people  # noqa: E402
import _security as sec  # noqa: E402
import _store as db  # noqa: E402
import index  # noqa: E402

c, bad = TestClient(index.app), 0


def check(name, cond, extra=""):
    global bad
    bad += not cond
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   {extra}"))


def user(email, **more):
    index.limiter.fails.clear()
    r = c.post("/api/signup", json={"email": email, "password": "password1", **more})
    return {"Authorization": "Bearer " + r.json()["token"]} if r.status_code == 200 else r


def admin(role):
    radmin.create_admin(f"{role}@t.test", role, role, "a long password 1")
    r = c.post("/api/admin/auth/login", json={"email": f"{role}@t.test", "password": "a long password 1"}).json()
    v = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": sec.totp_code(r["secret"])}).json()
    return {"Authorization": "Bearer " + v["token"]}


def picture(w=256, h=256, flags=()):
    img = (np.indices((h, w)).sum(0) % 255).astype(np.uint8)
    return cv2.imencode(".jpg", cv2.merge([img, img, 255 - img]), list(flags))[1].tobytes()


b64 = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
U, V = user("ada@t.test"), user("kola@t.test")

# ---- the picture cleaner ----------------------------------------------------------------------------------------------
pic = picture()
exif = b"\xff\xe1" + (2 + 20).to_bytes(2, "big") + b"Exif\0\0GPS-HERE-123456"[:20].ljust(20, b"\0")
dirty = pic[:2] + exif + b"\xff\xfe\x00\x08SECRET" + pic[2:] + b"<script>alert(1)</script>"
clean = people.clean_jpeg(dirty, 512)
same = lambda a, b: np.array_equal(cv2.imdecode(np.frombuffer(a, np.uint8), 1), cv2.imdecode(np.frombuffer(b, np.uint8), 1))  # noqa: E731
check("metadata, comments and anything after the picture are dropped", b"GPS" not in clean and b"SECRET" not in clean and b"script" not in clean)
check("the picture itself is unchanged", same(clean, pic))
for name, flags in (("progressive", (cv2.IMWRITE_JPEG_PROGRESSIVE, 1)), ("with restart markers", (cv2.IMWRITE_JPEG_RST_INTERVAL, 4))):
    p = picture(flags=flags)
    check(f"{name} JPEGs work", same(people.clean_jpeg(p, 512), p))


def refused(raw, side=512):
    try:
        people.clean_jpeg(raw, side)
        return False
    except ValueError:
        return True


check("not a picture, cut off, too large", all(refused(x) for x in (b"", b"GIF89a", b"\xff\xd8", b"\xff\xd8\xff\xd9", pic[:len(pic) // 2], pic[:30], picture(600, 20))))
check("no crash on random damage", all(refused(pic[:i] + b"\xff\x01\xff" + pic[i + 3:]) or True for i in range(2, 700, 7)))

# ---- profile photo ------------------------------------------------------------------------------------------------------
c.get("/api/me", headers=U), c.get("/api/me", headers=V)
put = lambda h, raw: c.put("/api/me/avatar", headers=h, json={"image": "data:image/jpeg;base64," + b64(raw)})  # noqa: E731
check("needs a login", c.put("/api/me/avatar", json={"image": b64(pic)}).status_code == 401)
r = put(U, dirty)
key = r.json().get("avatar")
check("a photo is saved", r.status_code == 200 and key, r.text)
got = c.get("/api/avatars?names=ADA,kola,nobody,a%20b", headers=V).json()["avatars"]
check("others find it by username", got == {"ada": key}, got)
r = c.get(f"/api/avatars/{key}.jpg")
check("it is served clean, as a picture only", r.status_code == 200 and r.content == clean and r.headers["content-type"] == "image/jpeg"
      and r.headers["x-content-type-options"] == "nosniff")
check("a page cannot be uploaded", put(U, b"<html>").status_code == 400)
check("too large is refused", put(U, pic + b"\0" * 250_000).status_code == 413 and c.put("/api/me/avatar", headers=U, content=b'{"image":"' + b"A" * 900_000 + b'"}').status_code == 413)
k2 = put(U, picture(100, 100)).json()["avatar"]
check("a new photo replaces the old", c.get(f"/api/avatars/{key}.jpg").status_code == 404 and c.get(f"/api/avatars/{k2}.jpg").status_code == 200)
S, F = admin("super"), admin("finance")
uid = db.user_by_email("ada@t.test")["id"]
check("an admin can remove a photo, finance cannot", c.delete(f"/api/admin/users/{uid}/avatar", headers=F).status_code == 403
      and c.delete(f"/api/admin/users/{uid}/avatar", headers=S).status_code == 200 and c.get(f"/api/avatars/{k2}.jpg").status_code == 404)
put(U, pic)
check("the owner can remove it", c.delete("/api/me/avatar", headers=U).status_code == 200 and c.get("/api/avatars?names=ada", headers=U).json()["avatars"] == {})

# ---- support files --------------------------------------------------------------------------------------------------------
pdf = b"%PDF-1.4\nhello"
say = lambda h, files: c.post("/api/support", headers=h, json={"topic": "Bets", "message": "Please look at this", "files": files})  # noqa: E731
check("a message without files works as before", c.post("/api/support", headers=U, json={"topic": "Bets", "message": "Please look"}).status_code == 200)
r = say(U, [{"name": "../../bad\r\n\"name.exe", "data": b64(dirty)}, {"name": "slip.pdf", "data": b64(pdf)}])
check("a picture and a PDF are accepted", r.status_code == 200, r.text)
msgs = c.get("/api/admin/messages", headers=S).json()["items"]
m = next(x for x in msgs if x["files"])
check("the admin sees the files", [f["mime"] for f in m["files"]] == ["image/jpeg", "application/pdf"] or [f["mime"] for f in m["files"]] == ["application/pdf", "image/jpeg"])
img, doc = sorted(m["files"], key=lambda f: f["mime"], reverse=True)
check("file names are made harmless", "/" not in img["name"] and '"' not in img["name"] and "\n" not in img["name"] and img["name"].endswith(".jpg"), img["name"])
r = c.get(f"/api/admin/messages/{m['id']}/files/{doc['id']}", headers=S)
check("the admin can download", r.content == pdf and r.headers["content-disposition"].startswith("attachment"))
check("nobody else can", c.get(f"/api/admin/messages/{m['id']}/files/{doc['id']}", headers=U).status_code == 401
      and c.get(f"/api/admin/messages/{m['id']}/files/{doc['id']}").status_code == 401)
n = len(msgs)
check("other kinds, four files, too much: refused and nothing stored", say(V, [{"name": "a.html", "data": b64(b"<html>")}]).status_code == 400
      and say(V, [{"name": "a.pdf", "data": b64(pdf)}] * 4).status_code == 400 and say(V, [{"name": "a.pdf", "data": b64(pdf + b"0" * 1_600_000)}] * 2).status_code == 413
      and len(c.get("/api/admin/messages", headers=S).json()["items"]) == n)

# ---- referral codes ----------------------------------------------------------------------------------------------------------
mine = c.get("/api/me/referral", headers=U).json()
code = mine["code"]
check("everybody has one code, and it stays", len(code) == 8 and c.get("/api/me/referral", headers=U).json()["code"] == code and c.get("/api/me/referral", headers=V).json()["code"] != code)
index.limiter.fails.clear()
check("a code can be checked, any capitals", c.get(f"/api/referral/{code.lower()}").json() == {"by": "ada"} and c.get("/api/referral/NOPENOPE").status_code == 404)
for _ in range(9):
    r = c.get("/api/referral/NOPENOPE")
check("trying codes is throttled", r.status_code == 429)
r = user("x@t.test", ref="NOPENOPE")
check("a wrong code makes no account", getattr(r, "status_code", 0) == 400 and not db.user_by_email("x@t.test"))
W = user("new@t.test", ref=code.lower())
w = db.user_by_email("new@t.test")
coins = lambda h: c.get("/api/wallet", headers=h).json()["balance"]  # noqa: E731
a0, w0 = coins(U), coins(W)
check("joining alone gives nothing", c.get("/api/me/referral", headers=U).json()["joined"] == 1 and w0 == 5000 and a0 == 5000)
people.reward(db.user_by_id(w["id"]))
people.reward(db.user_by_id(w["id"]))
check("the first bet gives both of them play coins, once", coins(U) == a0 + 1000 and coins(W) == w0 + 1000 and c.get("/api/me/referral", headers=U).json()["earned"] == 1000)
people.reward(db.user_by_id(db.user_by_email("kola@t.test")["id"]))
check("nobody else gets anything", coins(V) == 5000)
check("it shows in the wallet", any(t["label"] == "Referral reward" for t in c.get("/api/wallet/transactions", headers=U).json()["items"]))

# ---- leaving ---------------------------------------------------------------------------------------------------------------------
put(U, pic)
check("the account can be deleted", c.request("DELETE", "/api/me", headers=U, json={"password": "password1"}).status_code == 200)
check("photo, files and the referral link go with it", not db.run("SELECT user_id FROM avatars") and not db.run("SELECT id FROM message_files") and db.user_by_id(w["id"])["referred_by"] is None)
people.reward(db.user_by_id(w["id"]))
api = Path(__file__).resolve().parent.parent / "api"
check("no literal % in SQL (Postgres would read it as a placeholder)", not [p.name for p in api.glob("*.py") if "LIKE '" in p.read_text(encoding="utf-8")])
print("\nall passed" if not bad else f"\n{bad} FAILED")
sys.exit(bool(bad))
