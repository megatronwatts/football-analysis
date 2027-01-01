"""Profile photos, files sent with a support message, and referral codes.

Pictures are always JPEG: the browser draws the chosen picture on a canvas and sends the result, so any format it can open
works. clean_jpeg() then checks the file marker by marker and keeps only what is needed to show it, which drops the camera,
date and GPS notes phones add and anything hidden before, between or after the picture data. Files are kept in the database
(Render's disk is wiped on every deploy). Photos are served from a random address; support files only to admins.
"""
import base64
import binascii
import re
import secrets
import struct

from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response

import _routes_bets as rb
import _store as db

AVATAR_BYTES, AVATAR_SIDE = 200_000, 512
FILES_MAX, FILES_BYTES, PICTURE_SIDE = 3, 3_000_000, 2400     # one message: three files, 3 MB together
FILES_PER_USER = 15_000_000
REFERRAL_COINS = 1000             # play coins for both, when the invited friend places a first bet
REFERRAL_MAX = 50                 # friends one person is rewarded for
CODE_CHARS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
NAME_RE = re.compile(r"[^A-Za-z0-9 ._()-]+")


# ---- pictures --------------------------------------------------------------------------------------------------------
def clean_jpeg(raw, max_side):
    """The same picture without its metadata; ValueError when this is not a complete JPEG of a sensible size."""
    if raw[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, i, size, scans = [b"\xff\xd8"], 2, None, 0
    while True:
        if i + 2 > len(raw) or raw[i] != 0xFF:
            raise ValueError("broken JPEG")
        m = raw[i + 1]
        if m == 0xFF:                                     # fill byte
            i += 1
            continue
        if m == 0xD9:
            if not size or not scans:
                raise ValueError("no picture")
            return b"".join(out) + b"\xff\xd9"
        if i + 4 > len(raw):
            raise ValueError("broken JPEG")
        n = struct.unpack(">H", raw[i + 2:i + 4])[0]
        end = i + 2 + n
        if n < 2 or end > len(raw):
            raise ValueError("broken JPEG")
        if m in (0xC0, 0xC1, 0xC2):
            if size or n < 8:
                raise ValueError("broken JPEG")
            h, w = struct.unpack(">HH", raw[i + 5:i + 9])
            if not (0 < w <= max_side and 0 < h <= max_side):
                raise ValueError("picture too large")
            size = (w, h)
        if m in (0xC0, 0xC1, 0xC2, 0xC4, 0xDB, 0xDD, 0xDA):   # frame, tables, restart interval, scan; APPn and comments are dropped
            out.append(raw[i:end])
        elif not (0xE0 <= m <= 0xEF or m == 0xFE):
            raise ValueError("unsupported JPEG")
        i = end
        if m == 0xDA:
            if not size:
                raise ValueError("broken JPEG")
            scans += 1
            j = i
            while True:                                   # picture data runs until a marker that is not stuffing or a restart
                j = raw.find(b"\xff", j)
                if j < 0 or j + 1 >= len(raw):
                    raise ValueError("cut-off JPEG")
                if raw[j + 1] == 0 or 0xD0 <= raw[j + 1] <= 0xD7:
                    j += 2
                    continue
                break
            out.append(raw[i:j])
            i = j


def unpack(data, limit):
    """base64 (with or without a data: prefix) -> bytes."""
    s = str(data or "")
    s = s.split(",", 1)[1] if s.startswith("data:") and "," in s else s
    if len(s) > limit * 4 // 3 + 8:
        raise HTTPException(413, "that file is too large")
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "that file did not arrive in one piece; try again")


async def json_body(request: Request, limit):
    """Refuses an oversized body while it arrives, instead of first reading all of it."""
    got = bytearray()
    async for part in request.stream():
        got += part
        if len(got) > limit:
            raise HTTPException(413, "that is too large to send")
    import json
    try:
        body = json.loads(bytes(got) or b"{}")
    except ValueError:
        raise HTTPException(400, "bad request")
    if not isinstance(body, dict):
        raise HTTPException(400, "bad request")
    return body


def drop_avatar(uid):
    db.run("DELETE FROM avatars WHERE user_id = ?", (uid,))


# ---- files sent with a support message -----------------------------------------------------------------------------------
def read_files(uid, files):
    """Checks everything before anything is stored. -> [(name, mime, bytes)]"""
    if not files:
        return []
    if not isinstance(files, list) or len(files) > FILES_MAX:
        raise HTTPException(400, f"you can add up to {FILES_MAX} files")
    out, total = [], 0
    for f in files:
        if not isinstance(f, dict):
            raise HTTPException(400, "bad file")
        raw = unpack(f.get("data"), FILES_BYTES)
        total += len(raw)
        if total > FILES_BYTES:
            raise HTTPException(413, "together the files can be up to 3 MB")
        name = NAME_RE.sub("_", str(f.get("name", ""))).strip(" .")[-80:] or "file"
        stem = name.rsplit(".", 1)[0] or "file"
        if raw[:5] == b"%PDF-":
            out.append((stem + ".pdf", "application/pdf", raw))
            continue
        try:
            out.append((stem + ".jpg", "image/jpeg", clean_jpeg(raw, PICTURE_SIDE)))
        except ValueError:
            raise HTTPException(400, "only pictures and PDF files can be added")
    used = db.one("SELECT COALESCE(SUM(size), 0) AS n FROM message_files WHERE user_id = ?", (uid,))["n"]
    if int(used) + total > FILES_PER_USER:
        raise HTTPException(413, "you have sent a lot of files already; please describe it in words")
    return out


def keep_files(uid, mid, files):
    for name, mime, raw in files:
        db.run("INSERT INTO message_files (id, message_id, user_id, name, mime, size, data, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (db.new_id(), mid, uid, name, mime, len(raw), raw, db.now()))


def files_of(mids):
    out = {}
    if mids:
        for r in db.run(f"SELECT id, message_id, name, mime, size FROM message_files WHERE message_id IN ({', '.join('?' * len(mids))}) ORDER BY created, id", list(mids)):
            out.setdefault(r["message_id"], []).append({"id": r["id"], "name": r["name"], "mime": r["mime"], "size": r["size"]})
    return out


def download(mid, fid):
    r = db.one("SELECT name, mime, data FROM message_files WHERE id = ? AND message_id = ?", (fid, mid))
    if not r:
        raise HTTPException(404, "no such file")
    return Response(bytes(r["data"]), media_type=r["mime"], headers={
        "Content-Disposition": f'attachment; filename="{r["name"]}"', "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store", "Content-Security-Policy": "default-src 'none'; sandbox"})


# ---- referral codes ----------------------------------------------------------------------------------------------------------
def code_of(u):
    """Everybody's own code, made the first time it is needed."""
    if u.get("ref_code"):
        return u["ref_code"]
    for _ in range(6):
        code = "".join(secrets.choice(CODE_CHARS) for _ in range(8))
        try:
            db.run("UPDATE users SET ref_code = ? WHERE id = ? AND ref_code IS NULL", (code, u["id"]))
            break
        except Exception:                                 # somebody else has this one (unique index)
            continue
    return db.user_by_id(u["id"])["ref_code"]


def owner_of_code(code):
    code = re.sub(r"[\s-]", "", str(code or "")).upper()
    u = db.one("SELECT * FROM users WHERE ref_code = ?", (code,)) if re.fullmatch(r"[0-9A-Z]{8}", code) else None
    return None if not u or u.get("deactivated") or u.get("status") == "suspended" else u


def reward(u):
    """Called after a bet was placed: the invited person's first bet gives both of them play coins, once. Never naira."""
    by = u.get("referred_by")
    if not by or db.wallet_has(u["id"], "referral"):
        return
    friend = db.user_by_id(by)

    def give(uid, slot, note):
        try:                                              # the fixed id makes a second grant impossible, even at the same moment
            db.run("INSERT INTO wallet_entries (id, user_id, kind, amount, ref, note, created) VALUES (?, ?, 'referral', ?, NULL, ?, ?)",
                   (f"ref-{slot}-{u['id']}", uid, REFERRAL_COINS, note, db.now()))
            rb.notify(uid, "wallet", "Referral Reward", f"{rb.fmt(REFERRAL_COINS)} play coins were added to your wallet", REFERRAL_COINS, None, "wallet")
        except Exception:
            pass
    rb.ensure_wallet(u["id"])
    give(u["id"], "new", "Welcome gift for joining with a referral code")
    if friend and db.one("SELECT COUNT(*) AS n FROM wallet_entries WHERE user_id = ? AND kind = 'referral' AND id LIKE ?", (by, "ref-by-%"))["n"] < REFERRAL_MAX:
        rb.ensure_wallet(by)
        give(by, "by", f"@{rb.handle_of(u)} joined with your code")


# ---- routes ------------------------------------------------------------------------------------------------------------------
def setup(app, d):
    me = Depends(d.current_user)

    @app.put("/api/me/avatar")
    async def put_avatar(request: Request, user=me):
        body = await json_body(request, AVATAR_BYTES * 2)
        try:
            raw = clean_jpeg(unpack(body.get("image"), AVATAR_BYTES), AVATAR_SIDE)
        except ValueError:
            raise HTTPException(400, "that picture could not be read; try another one")
        if d.limiter.blocked("avatar:" + user["id"]):
            raise HTTPException(429, "too many changes; wait a few minutes")
        d.limiter.failed("avatar:" + user["id"])
        key = secrets.token_hex(12)
        drop_avatar(user["id"])
        db.run("INSERT INTO avatars (user_id, pic, data, created) VALUES (?, ?, ?, ?)", (user["id"], key, raw, db.now()))
        return {"avatar": key}

    @app.delete("/api/me/avatar")
    def delete_avatar(user=me):
        drop_avatar(user["id"])
        return {"ok": True}

    @app.get("/api/avatars")
    def avatars(names: str = "", user=me):
        """?names=ada,kola -> {"ada": "<key>"}: who has a photo, for the names on one screen."""
        want = list({n.lower() for n in names.split(",") if rb.USERNAME_RE.match(n)})[:100]
        if not want:
            return {"avatars": {}}
        rows = db.run("SELECT lower(u.username) AS name, a.pic FROM avatars a JOIN users u ON u.id = a.user_id "
                      f"WHERE u.deactivated = 0 AND lower(u.username) IN ({', '.join('?' * len(want))})", want)
        return {"avatars": {r["name"]: r["pic"] for r in rows}}

    @app.get("/api/avatars/{key}.jpg")
    def avatar(key: str):
        r = db.one("SELECT data FROM avatars WHERE pic = ?", (key,)) if re.fullmatch(r"[0-9a-f]{24}", key) else None
        if not r:
            raise HTTPException(404, "no such photo")
        return Response(bytes(r["data"]), media_type="image/jpeg", headers={
            "X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=86400", "Content-Security-Policy": "default-src 'none'; sandbox"})

    @app.get("/api/referral/{code}")
    def check_code(code: str, request: Request):
        """The sign-up form asks whether a code exists. Limited, so codes cannot be tried one after the other."""
        key = "refcode:" + d.client_ip(request)
        if d.limiter.blocked(key):
            raise HTTPException(429, "too many tries; wait a few minutes or leave the code empty")
        u = owner_of_code(code)
        if not u:
            d.limiter.failed(key)
            raise HTTPException(404, "we do not know that referral code")
        return {"by": rb.handle_of(u)}

    @app.get("/api/me/referral")
    def my_referral(user=me):
        n = db.one("SELECT COUNT(*) AS n FROM users WHERE referred_by = ?", (user["id"],))["n"]
        won = db.one("SELECT COALESCE(SUM(amount), 0) AS n FROM wallet_entries WHERE user_id = ? AND id LIKE ?", (user["id"], "ref-by-%"))["n"]
        return {"code": code_of(user), "joined": n, "earned": int(won), "reward": REFERRAL_COINS}
