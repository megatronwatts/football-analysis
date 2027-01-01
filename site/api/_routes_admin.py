"""Admin panel API (/api/admin/...). Separate accounts from bettors and streamers, never the user login.

Who may sign in: rows in `admins` (made with site/tools/new_admin.py, never through a public page). Every sign-in needs
the password AND a 6-digit authenticator code (TOTP; the first sign-in enrols the authenticator and shows one-time backup
codes). A session is a random token whose SHA-256 is stored; it ends after ADMIN_SESSION_HOURS (default 8) or
ADMIN_IDLE_MINUTES (default 60) without use, and can be revoked from Settings -> Security.

Roles: super (everything), finance (withdrawals, deposits, bets), compliance (flags, KYC, limits, users), support (users,
streams, devices, disputes - read mostly). Every change goes into the audit_log, a hash-chained append-only table: each row
stores the hash of the one before it, so an edited or deleted row shows up in `verify_audit()`.
"""
import hashlib
import json
import os
import re
import secrets
import time
from collections import defaultdict

from fastapi import Body, Depends, Header, HTTPException, Request

import _cash as cash
import _ledger as ledger
import _mail as mail
import _payments as pay
import _routes_people as people
import _security as sec
import _store as db

E = os.environ.get
SESSION_HOURS = float(E("ADMIN_SESSION_HOURS", "8"))
IDLE_MINUTES = float(E("ADMIN_IDLE_MINUTES", "60"))
MIN_PASSWORD = 12
ROLES = ("super", "finance", "compliance", "support")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REJECT_REASONS = ("Suspicious betting activity", "Failed verification", "Invalid bank details", "Policy violation")

# permission -> roles allowed
PERMS = {
    "read": ROLES,
    "users.suspend": ("super", "compliance", "support"),
    "finance.write": ("super", "finance"),
    "finance.read": ("super", "finance", "compliance"),
    "bets.write": ("super", "finance"),
    "compliance": ("super", "compliance"),
    "devices.write": ("super", "support"),
    "disputes.resolve": ("super", "finance", "support"),
    "admins": ("super",),
}


BOX_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")
BOX_SECRET_RE = re.compile(r"^[A-Za-z0-9_-]{8,40}$")
LABEL_CHARS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"         # no 0/O, 1/I/L: these are read off a sticker
MAX_BATCH = 50


def label_code(n):
    return "".join(secrets.choice(LABEL_CHARS) for _ in range(n))


def session_key():
    return E("SESSION_SECRET", "")


def client_ip(request):
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?"))


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


# ---- audit log (hash chained) -----------------------------------------------------------------------------------------
def audit(admin, action, target_type="", target_id="", detail=None, ip=""):
    """Append one row. Never updates or deletes. `admin` is the admin dict (or None for a system action)."""
    with db.transaction() as t:
        last = t.one("SELECT seq, row_hash FROM audit_log ORDER BY seq DESC LIMIT 1")
        seq, prev = (int(last["seq"]) + 1, last["row_hash"]) if last else (1, "")
        rid, ts = db.new_id(), db.now()
        body = json.dumps(detail or {}, sort_keys=True, separators=(",", ":"))
        aid, aem = (admin or {}).get("id", ""), (admin or {}).get("email", "")
        row_hash = sha("|".join([str(seq), rid, str(ts), aid, aem, action, target_type, str(target_id), body, ip, prev]))
        t.run("INSERT INTO audit_log (seq, id, ts, admin_id, admin_email, action, target_type, target_id, detail, ip, prev_hash, row_hash) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (seq, rid, ts, aid, aem, action, target_type, str(target_id), body, ip, prev, row_hash))
    return rid


def verify_audit():
    """-> {"ok", "rows", "broken_at"}: recompute the chain; a changed, removed or reordered row breaks it."""
    prev, n = "", 0
    for r in db.run("SELECT * FROM audit_log ORDER BY seq"):
        n += 1
        want = sha("|".join([str(r["seq"]), r["id"], str(r["ts"]), r["admin_id"], r["admin_email"], r["action"], r["target_type"],
                             str(r["target_id"]), r["detail"], r["ip"], prev]))
        if r["prev_hash"] != prev or r["row_hash"] != want or int(r["seq"]) != n:
            return {"ok": False, "rows": n, "broken_at": int(r["seq"])}
        prev = r["row_hash"]
    return {"ok": True, "rows": n, "broken_at": None}


# ---- admins and sessions ---------------------------------------------------------------------------------------------
def create_admin(email, name, role, password):
    email = email.strip().lower()
    if not EMAIL_RE.match(email) or role not in ROLES:
        raise ValueError("bad email or role")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"the password must be at least {MIN_PASSWORD} characters")
    if db.one("SELECT id FROM admins WHERE email = ?", (email,)):
        raise ValueError("an admin with that email already exists")
    salt = sec.new_salt()
    aid = db.new_id()
    db.run("INSERT INTO admins (id, email, name, role, pw_salt, pw_hash, created) VALUES (?, ?, ?, ?, ?, ?, ?)",
           (aid, email, name.strip()[:60], role, salt, sec.hash_secret(password, salt), db.now()))
    return aid


def new_session(admin, request):
    token = secrets.token_urlsafe(32)
    now = db.now()
    db.run("INSERT INTO admin_sessions (id, admin_id, token_hash, ip, agent, created, last_seen, expires, revoked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
           (db.new_id(), admin["id"], sha(token), client_ip(request), request.headers.get("user-agent", "")[:160], now, now, now + int(SESSION_HOURS * 3600)))
    return token


def public_admin(a):
    return {"id": a["id"], "email": a["email"], "name": a["name"] or a["email"].split("@")[0], "role": a["role"]}


def current_admin(authorization: str = Header("")):
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "sign in required")
    s = db.one("SELECT * FROM admin_sessions WHERE token_hash = ?", (sha(token),))
    now = db.now()
    if (not s or s["revoked"] or s["expires"] < now or now - s["last_seen"] > IDLE_MINUTES * 60):
        raise HTTPException(401, "session ended, sign in again")
    a = db.one("SELECT * FROM admins WHERE id = ?", (s["admin_id"],))
    if not a or a["disabled"]:
        raise HTTPException(401, "sign in required")
    if now - s["last_seen"] > 30:
        db.run("UPDATE admin_sessions SET last_seen = ? WHERE id = ?", (now, s["id"]))
    a["session_id"] = s["id"]
    return a


def need(perm):
    def dep(a=Depends(current_admin)):
        if a["role"] not in PERMS[perm]:
            raise HTTPException(403, f"your role ({a['role']}) cannot do this")
        return a
    return dep


def kobo_or_coins(row_currency, amount):
    return {"currency": row_currency, "amount": int(amount)}


# ---- setup ------------------------------------------------------------------------------------------------------------
def setup(app, d):
    limiter = d.limiter

    def throttle(key):
        if limiter.blocked(key):
            raise HTTPException(429, "too many failed attempts; wait a few minutes")

    def fail_(key):
        limiter.failed(key)

    # ------------------------------------------------ sign in / out -----------------------------------------------------
    @app.post("/api/admin/auth/login")
    async def admin_login(request: Request):
        body = await request.json()
        email, password = str(body.get("email", "")).strip().lower(), str(body.get("password", ""))
        ip = client_ip(request)
        throttle("adm-ip:" + ip)
        throttle("adm-em:" + email)
        a = db.one("SELECT * FROM admins WHERE email = ?", (email,))
        ok = sec.check_secret(password, a and a["pw_salt"], a and a["pw_hash"]) and bool(a) and not a["disabled"]
        if not ok:
            fail_("adm-ip:" + ip)
            fail_("adm-em:" + email)
            audit(None, "login_failed", "admin", email, {}, ip)
            raise HTTPException(401, "Incorrect email or password, try again")
        challenge = sec.sign({"kind": "admin_challenge", "aid": a["id"], "exp": time.time() + 300}, session_key())
        if a["totp_enabled"]:
            return {"step": "totp", "challenge": challenge}
        secret = sec.unseal(a["totp_secret"], cash.data_key()) if a["totp_secret"] else None
        if not secret:
            secret = sec.totp_new_secret()
            db.run("UPDATE admins SET totp_secret = ? WHERE id = ?", (sec.seal(secret, cash.data_key()), a["id"]))
        uri = f"otpauth://totp/FastBet%20Admin:{email}?secret={secret}&issuer=FastBet%20Admin&digits=6&period=30"
        return {"step": "enroll", "challenge": challenge, "secret": secret, "otpauth_uri": uri}

    @app.post("/api/admin/auth/verify")
    async def admin_verify(request: Request):
        body = await request.json()
        ip = client_ip(request)
        p = sec.verify(str(body.get("challenge", "")), session_key())
        if not p or p.get("kind") != "admin_challenge":
            raise HTTPException(401, "That sign-in expired, start again")
        a = db.one("SELECT * FROM admins WHERE id = ?", (p["aid"],))
        if not a or a["disabled"]:
            raise HTTPException(401, "That sign-in expired, start again")
        throttle("adm-2fa:" + a["id"])
        secret = sec.unseal(a["totp_secret"], cash.data_key()) if a["totp_secret"] else None
        code, backup = str(body.get("code", "")), str(body.get("backup_code", "")).strip().lower()
        codes = None
        if backup:
            hashes = json.loads(a["backup_codes"] or "[]")
            h = sha(backup.replace("-", ""))
            if not a["totp_enabled"] or h not in hashes:
                fail_("adm-2fa:" + a["id"])
                audit(a, "2fa_failed", "admin", a["id"], {"method": "backup"}, ip)
                raise HTTPException(401, "That code did not work, try again")
            hashes.remove(h)                                       # one use only
            db.run("UPDATE admins SET backup_codes = ? WHERE id = ?", (json.dumps(hashes), a["id"]))
        elif secret and sec.totp_ok(secret, code):
            if not a["totp_enabled"]:                              # first sign-in: the code proves the authenticator works
                plain = [secrets.token_hex(4) + "-" + secrets.token_hex(4) for _ in range(8)]
                db.run("UPDATE admins SET totp_enabled = 1, backup_codes = ? WHERE id = ?",
                       (json.dumps([sha(c.replace("-", "")) for c in plain]), a["id"]))
                codes = plain
                audit(a, "2fa_enrolled", "admin", a["id"], {}, ip)
        else:
            fail_("adm-2fa:" + a["id"])
            audit(a, "2fa_failed", "admin", a["id"], {"method": "totp"}, ip)
            raise HTTPException(401, "That code did not work, try again")
        token = new_session(a, request)
        audit(a, "login", "admin", a["id"], {}, ip)
        return {"token": token, "admin": public_admin(a), "backup_codes": codes}

    @app.post("/api/admin/auth/logout")
    def admin_logout(a=Depends(current_admin)):
        db.run("UPDATE admin_sessions SET revoked = 1 WHERE id = ?", (a["session_id"],))
        return {"ok": True}

    @app.post("/api/admin/auth/forgot")
    async def admin_forgot(request: Request):
        body = await request.json()
        email = str(body.get("email", "")).strip().lower()
        throttle("adm-forgot:" + client_ip(request))
        fail_("adm-forgot:" + client_ip(request))
        a = db.one("SELECT * FROM admins WHERE email = ?", (email,))
        if a and not a["disabled"]:
            token = secrets.token_urlsafe(32)
            db.run("INSERT INTO admin_resets (token_hash, admin_id, expires, used) VALUES (?, ?, ?, 0)", (sha(token), a["id"], db.now() + 3600))
            link = E("WEB_URL", "http://localhost:3001").rstrip("/") + "/admin/reset?token=" + token
            try:
                mail.send(email, "Reset your FastBet admin password", f"Use this link within one hour to choose a new password:\n{link}\n\nIf you did not ask for this, ignore it.")
            except Exception as e:                                 # the same answer either way: no account probing
                print(f"[admin] reset mail failed: {type(e).__name__}", flush=True)
        return {"ok": True}                                        # never says whether the address is an admin

    @app.post("/api/admin/auth/reset")
    async def admin_reset(request: Request):
        body = await request.json()
        pw = str(body.get("password", ""))
        if len(pw) < MIN_PASSWORD:
            raise HTTPException(400, f"Use at least {MIN_PASSWORD} characters")
        r = db.one("SELECT * FROM admin_resets WHERE token_hash = ?", (sha(str(body.get("token", ""))),))
        if not r or r["used"] or r["expires"] < db.now():
            raise HTTPException(400, "This reset link is no longer valid")
        n = db.run("UPDATE admin_resets SET used = 1 WHERE token_hash = ? AND used = 0 RETURNING token_hash", (r["token_hash"],))
        if not n:
            raise HTTPException(400, "This reset link is no longer valid")
        salt = sec.new_salt()
        db.run("UPDATE admins SET pw_salt = ?, pw_hash = ? WHERE id = ?", (salt, sec.hash_secret(pw, salt), r["admin_id"]))
        db.run("UPDATE admin_sessions SET revoked = 1 WHERE admin_id = ?", (r["admin_id"],))     # every old session ends
        audit({"id": r["admin_id"], "email": ""}, "password_reset", "admin", r["admin_id"], {}, client_ip(request))
        return {"ok": True}

    # ------------------------------------------------ my account ---------------------------------------------------------
    @app.get("/api/admin/me")
    def admin_me(a=Depends(current_admin)):
        return {**public_admin(a), "notif_prefs": json.loads(a["notif_prefs"] or "{}"), "badges": badges()}

    @app.put("/api/admin/me")
    async def admin_me_put(request: Request, a=Depends(current_admin)):
        body = await request.json()
        db.run("UPDATE admins SET name = ? WHERE id = ?", (str(body.get("name", ""))[:60].strip(), a["id"]))
        audit(a, "profile_updated", "admin", a["id"], {}, client_ip(request))
        return admin_me(db.one("SELECT * FROM admins WHERE id = ?", (a["id"],)) | {"session_id": a["session_id"]})

    @app.post("/api/admin/me/password")
    async def admin_password(request: Request, a=Depends(current_admin)):
        body = await request.json()
        throttle("adm-pw:" + a["id"])
        if not sec.check_secret(str(body.get("current", "")), a["pw_salt"], a["pw_hash"]):
            fail_("adm-pw:" + a["id"])
            raise HTTPException(400, "Your current password is not right")
        new = str(body.get("new", ""))
        if len(new) < MIN_PASSWORD:
            raise HTTPException(400, f"Use at least {MIN_PASSWORD} characters")
        salt = sec.new_salt()
        db.run("UPDATE admins SET pw_salt = ?, pw_hash = ? WHERE id = ?", (salt, sec.hash_secret(new, salt), a["id"]))
        db.run("UPDATE admin_sessions SET revoked = 1 WHERE admin_id = ? AND id <> ?", (a["id"], a["session_id"]))
        audit(a, "password_changed", "admin", a["id"], {}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/me/sessions")
    def admin_sessions(a=Depends(current_admin)):
        rows = db.run("SELECT * FROM admin_sessions WHERE admin_id = ? AND revoked = 0 AND expires > ? ORDER BY last_seen DESC", (a["id"], db.now()))
        return {"two_factor": bool(a["totp_enabled"]), "items": [
            {"id": r["id"], "agent": r["agent"], "ip": r["ip"], "created": r["created"], "last_seen": r["last_seen"],
             "this_device": r["id"] == a["session_id"]} for r in rows]}

    @app.post("/api/admin/me/sessions/{sid}/revoke")
    def admin_revoke(sid: str, request: Request, a=Depends(current_admin)):
        db.run("UPDATE admin_sessions SET revoked = 1 WHERE id = ? AND admin_id = ?", (sid, a["id"]))
        audit(a, "session_revoked", "session", sid, {}, client_ip(request))
        return {"ok": True}

    @app.post("/api/admin/me/sessions/revoke-others")
    def admin_revoke_others(request: Request, a=Depends(current_admin)):
        db.run("UPDATE admin_sessions SET revoked = 1 WHERE admin_id = ? AND id <> ?", (a["id"], a["session_id"]))
        audit(a, "sessions_revoked_all", "admin", a["id"], {}, client_ip(request))
        return {"ok": True}

    @app.put("/api/admin/me/notifications")
    async def admin_notifs(request: Request, a=Depends(current_admin)):
        body = await request.json()
        keys = ("withdrawals", "flagged", "support", "kyc", "disputes", "devices", "in_app", "email")
        prefs = {k: bool(body.get(k)) for k in keys if k in body}
        old = json.loads(a["notif_prefs"] or "{}")
        old.update(prefs)
        db.run("UPDATE admins SET notif_prefs = ? WHERE id = ?", (json.dumps(old), a["id"]))
        return {"notif_prefs": old}

    # ------------------------------------------------ dashboard ------------------------------------------------------------
    def one_n(q, args=()):
        return int((db.one(q, args) or {"n": 0})["n"] or 0)

    def badges():
        return {"withdrawals": one_n("SELECT COUNT(*) AS n FROM withdrawals WHERE status = 'pending'"),
                "flags": one_n("SELECT COUNT(*) AS n FROM account_flags WHERE status = 'pending'"),
                "kyc": one_n("SELECT COUNT(*) AS n FROM kyc WHERE status = 'submitted'"),
                "disputes": one_n("SELECT COUNT(*) AS n FROM disputes WHERE status = 'pending'"),
                "support": one_n("SELECT COUNT(*) AS n FROM support_messages WHERE status = 'open'")}

    def day_start(ts=None):
        t = time.localtime(ts or time.time())
        return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))

    @app.get("/api/admin/dashboard")
    def dashboard(a=Depends(current_admin)):
        now = db.now()
        users = one_n("SELECT COUNT(*) AS n FROM users")
        new30 = one_n("SELECT COUNT(*) AS n FROM users WHERE created >= ?", (now - 30 * 86400,))
        prev30 = one_n("SELECT COUNT(*) AS n FROM users WHERE created >= ? AND created < ?", (now - 60 * 86400, now - 30 * 86400))
        today = day_start()
        wag = {r["currency"]: int(r["s"]) for r in db.run(
            "SELECT currency, COALESCE(SUM(stake), 0) AS s FROM bets WHERE placed_at >= ? AND status <> 'void' GROUP BY currency", (today,))}
        yest = {r["currency"]: int(r["s"]) for r in db.run(
            "SELECT currency, COALESCE(SUM(stake), 0) AS s FROM bets WHERE placed_at >= ? AND placed_at < ? AND status <> 'void' GROUP BY currency",
            (today - 86400, today))}
        oldest = db.one("SELECT MIN(created) AS t FROM withdrawals WHERE status = 'pending'")
        unit = "NGN" if cash.enabled() else "PLAY"
        days = []
        for i in range(6, -1, -1):
            s = day_start(now - i * 86400)
            v = one_n("SELECT COALESCE(SUM(stake), 0) AS n FROM bets WHERE placed_at >= ? AND placed_at < ? AND status <> 'void' AND currency = ?", (s, s + 86400, unit))
            days.append({"label": time.strftime("%a", time.localtime(s)), "value": v})
        disputes = db.run("SELECT d.*, u.email, u.username, u.name FROM disputes d JOIN users u ON u.id = d.user_id WHERE d.status = 'pending' "
                          "ORDER BY d.created LIMIT 3")
        b = badges()
        solved = one_n("SELECT COUNT(*) AS n FROM disputes WHERE status <> 'pending'") + one_n("SELECT COUNT(*) AS n FROM support_messages WHERE status <> 'open'")
        total = solved + b["disputes"] + b["support"]
        recent = db.run("SELECT * FROM audit_log WHERE action NOT IN ('login', 'login_failed', '2fa_failed', '2fa_enrolled', 'session_revoked', "
                      "'sessions_revoked_all', 'password_changed', 'password_reset', 'profile_updated') ORDER BY seq DESC LIMIT 4")
        live = one_n("SELECT COUNT(*) AS n FROM devices WHERE live_until > ? AND last_seen > ?", (now, now - 90))
        bettors = one_n("SELECT COUNT(DISTINCT user_id) AS n FROM bets WHERE status = 'open'")
        return {
            "total_users": users, "users_change_pct": round(100 * (new30 - prev30) / prev30) if prev30 else None, "new_users_30d": new30,
            "wagered_today": {"NGN": wag.get("NGN", 0), "PLAY": wag.get("PLAY", 0)},
            "wagered_change_pct": round(100 * (wag.get(unit, 0) - yest.get(unit, 0)) / yest[unit]) if yest.get(unit) else None,
            "unit": unit, "pending_withdrawals": b["withdrawals"], "oldest_withdrawal": oldest["t"] if oldest else None,
            "flagged_accounts": b["flags"], "activity": days,
            "disputes": [{"id": x["id"], "bettor": x["username"] or x["name"] or x["email"].split("@")[0], "ref": x["ref_id"][:10],
                          "kind": x["kind"]} for x in disputes],
            "needs_review": {"withdrawals": b["withdrawals"], "flagged": b["flags"], "kyc": b["kyc"], "support": b["support"]},
            "recent": [{"id": r["id"], "admin": r["admin_email"].split("@")[0] if r["admin_email"] else "system", "action": r["action"],
                        "target": r["target_type"] + (" " + r["target_id"][:12] if r["target_id"] else ""), "ts": r["ts"]} for r in recent],
            "tickets": {"resolved": solved, "total": total, "pct": round(100 * solved / total) if total else 100},
            "live_now": {"streams": live, "bettors": bettors}, "badges": b,
        }

    # ------------------------------------------------ users -------------------------------------------------------------
    def user_row_status(u, flagged, kyc_submitted):
        if u.get("status") == "suspended":
            return "Suspended"
        if u.get("deactivated"):
            return "Closed"
        return "Under review" if (flagged or kyc_submitted) else "Approved"

    def bet_totals(ids):
        if not ids:
            return {}
        ph = ",".join("?" * len(ids))
        out = defaultdict(lambda: {"PLAY": {"wagered": 0, "won": 0, "lost": 0, "bets": 0}, "NGN": {"wagered": 0, "won": 0, "lost": 0, "bets": 0}})
        for r in db.run(f"SELECT user_id, currency, COUNT(*) AS n, COALESCE(SUM(stake), 0) AS wagered, "
                        f"COALESCE(SUM(CASE WHEN status = 'won' THEN payout - stake ELSE 0 END), 0) AS won, "
                        f"COALESCE(SUM(CASE WHEN status = 'lost' THEN stake ELSE 0 END), 0) AS lost FROM bets "
                        f"WHERE user_id IN ({ph}) AND status <> 'void' GROUP BY user_id, currency", ids):
            out[r["user_id"]][r["currency"]] = {"wagered": int(r["wagered"]), "won": int(r["won"]), "lost": int(r["lost"]), "bets": int(r["n"])}
        return out

    @app.get("/api/admin/users")
    def users(role: str = "all", q: str = "", limit: int = 50, offset: int = 0, a=Depends(need("read"))):
        sql, args = "SELECT u.* FROM users u WHERE 1=1", []
        q = q.strip().lower()[:60]
        if q:
            sql += " AND (lower(u.email) LIKE ? OR lower(COALESCE(u.username, '')) LIKE ? OR lower(u.name) LIKE ? OR u.id = ?)"
            args += [f"%{q}%", f"%{q}%", f"%{q}%", q]
        if role == "streamer":
            sql += " AND EXISTS (SELECT 1 FROM devices d WHERE d.owner_id = u.id)"
        elif role == "bettor":
            sql += " AND NOT EXISTS (SELECT 1 FROM devices d WHERE d.owner_id = u.id)"
        total = one_n("SELECT COUNT(*) AS n FROM (" + sql + ") x", args)
        rows = db.run(sql + " ORDER BY u.created DESC LIMIT ? OFFSET ?", args + [min(max(limit, 1), 200), max(offset, 0)])
        ids = [r["id"] for r in rows]
        stream = {r["owner_id"] for r in db.run("SELECT DISTINCT owner_id FROM devices WHERE owner_id IS NOT NULL")}
        flagged = {r["user_id"] for r in db.run("SELECT DISTINCT user_id FROM account_flags WHERE status = 'pending'")}
        kycs = {r["user_id"] for r in db.run("SELECT user_id FROM kyc WHERE status = 'submitted'")}
        tot = bet_totals(ids)
        return {"total": total, "items": [{
            "id": r["id"], "name": r["name"] or "", "username": r["username"] or r["email"].split("@")[0], "email": r["email"],
            "role": "Streamer" if r["id"] in stream else "Bettor", "status": user_row_status(r, r["id"] in flagged, r["id"] in kycs),
            "joined": r["created"], "totals": tot[r["id"]]} for r in rows]}

    @app.get("/api/admin/users/{uid}")
    def user_detail(uid: str, a=Depends(need("read"))):
        u = db.user_by_id(uid)
        if not u:
            raise HTTPException(404, "no such user")
        tot = bet_totals([uid])[uid]
        bets = db.run("SELECT id, game, market, pick, odds, stake, status, payout, currency, placed_at FROM bets WHERE user_id = ? ORDER BY placed_at DESC LIMIT 10", (uid,))
        k = cash.kyc_of(uid)
        ex = cash.active_exclusion(uid)
        return {"id": uid, "email": u["email"], "name": u["name"], "username": u["username"], "created": u["created"], "status": u.get("status") or "active",
                "has_photo": bool(db.one("SELECT user_id FROM avatars WHERE user_id = ?", (uid,))),
                "deactivated": bool(u.get("deactivated")), "dob": u.get("dob"), "totals": tot, "balance_kobo": ledger.balance(uid),
                "play_balance": db.wallet_balance(uid), "kyc": {"status": k["status"], "full_name": k.get("full_name", ""), "id_type": k.get("id_type", ""),
                                                                "id_last4": k.get("id_last4", ""), "note": k.get("note", "")},
                "limits": cash.limits_of(uid), "excluded_until": ex["until"] if ex else None,
                "devices": [{"id": x["id"], "name": x["name"], "last_seen": x["last_seen"]} for x in db.run("SELECT * FROM devices WHERE owner_id = ?", (uid,))],
                "flags": db.run("SELECT id, reason, status, created FROM account_flags WHERE user_id = ? ORDER BY created DESC LIMIT 10", (uid,)),
                "bets": bets, "withdrawals": [cash.withdrawal_view(w) for w in db.run("SELECT * FROM withdrawals WHERE user_id = ? ORDER BY created DESC LIMIT 5", (uid,))]}

    @app.post("/api/admin/users/{uid}/status")
    async def user_status(uid: str, request: Request, a=Depends(need("users.suspend"))):
        body = await request.json()
        to = str(body.get("status", ""))
        reason = str(body.get("reason", "")).strip()[:200]
        if to not in ("active", "suspended") or (to == "suspended" and not reason):
            raise HTTPException(400, "give a status and, to suspend, a reason")
        u = db.user_by_id(uid)
        if not u:
            raise HTTPException(404, "no such user")
        db.run("UPDATE users SET status = ? WHERE id = ?", (to, uid))
        if to == "suspended":
            db.bump_epoch(uid)                                       # their sessions end now
        audit(a, "user_" + ("suspended" if to == "suspended" else "restored"), "user", uid, {"reason": reason}, client_ip(request))
        return {"status": to}

    # ------------------------------------------------ streams & devices ----------------------------------------------------
    def person(u_email, u_username, u_name):
        h = u_username or (u_email or "").split("@")[0]
        return {"name": u_name or h, "handle": h}

    @app.get("/api/admin/streams")
    def streams(state: str = "live", q: str = "", a=Depends(need("read"))):
        now, q = db.now(), q.strip().lower()[:60]
        if state == "live":
            rows = db.run("SELECT d.*, u.email, u.username, u.name AS uname FROM devices d JOIN users u ON u.id = d.owner_id "
                          "WHERE d.live_until > ? AND d.last_seen > ? ORDER BY d.live_since DESC", (now, now - 90))
            items = []
            for r in rows:
                t = db.device_bet_totals(r["id"], r["live_since"] or 0)
                items.append({"stream_id": "STR-" + r["id"][-6:].upper(), "device_id": r["id"], **person(r["email"], r["username"], r["uname"]),
                              "game": "Football", "viewers": t["bettors"], "started": r["live_since"], "wagered": t["wagered"]})
        else:
            rows = db.run("SELECT m.id, m.device_id, m.created, m.score, d.owner_id, u.email, u.username, u.name AS uname FROM matches m "
                          "LEFT JOIN devices d ON d.id = m.device_id LEFT JOIN users u ON u.id = m.owner_id ORDER BY m.created DESC LIMIT 100")
            items = [{"stream_id": "STR-" + r["id"][-6:].upper(), "device_id": r["device_id"], **person(r["email"], r["username"], r["uname"]),
                      "game": "Football", "viewers": None, "started": r["created"], "score": r["score"]} for r in rows]
        if q:
            items = [i for i in items if q in (i["name"] + i["handle"] + i["game"] + i["stream_id"]).lower()]
        return {"items": items}

    @app.get("/api/admin/devices")
    def devices(q: str = "", a=Depends(need("read"))):
        now, q = db.now(), q.strip().lower()[:60]
        rows = db.run("SELECT d.*, u.email, u.username, u.name AS uname FROM devices d LEFT JOIN users u ON u.id = d.owner_id ORDER BY d.last_seen DESC, d.created DESC LIMIT 300")
        items = [{"id": r["id"], "serial": r["id"], "owner_id": r["owner_id"], **person(r["email"] or "unclaimed@", r["username"], r["uname"] or ("Unclaimed" if not r["owner_id"] else "")),
                  "claimed": bool(r["owner_id"]), "last_seen": r["last_seen"], "online": now - r["last_seen"] < 60, "signal": bool(r["signal"]),
                  "pod_id": r["pod_id"], "created": r["created"]} for r in rows]
        if q:
            items = [i for i in items if q in (i["name"] + i["handle"] + i["serial"]).lower()]
        return {"items": items}

    # Making boxes: the id and secret exist here first and on a printed label. The box itself is blank; it is given them
    # over Bluetooth when its owner sets it up, so nobody has to open a new Pi. Secrets are stored hashed: shown once.
    @app.post("/api/admin/boxes")
    def add_boxes(request: Request, body: dict = Body(...), a=Depends(need("devices.write"))):
        """{"boxes": [{"id", "secret"}]} for codes you choose (an empty one is made up), or {"count": n} for random ones."""
        if isinstance(body.get("boxes"), list):
            want = [(str((b or {}).get("id") or "").strip(), str((b or {}).get("secret") or "").strip())
                    for b in body["boxes"] if isinstance(b, dict)]
        else:
            try:
                want = [("", "")] * int(body.get("count") or 0)
            except (TypeError, ValueError):
                raise HTTPException(400, "count must be a number")
        if not 1 <= len(want) <= MAX_BATCH:
            raise HTTPException(400, f"add between 1 and {MAX_BATCH} boxes at a time")
        made, seen = [], set()
        for did, secret in want:                          # check them all before storing any
            while not did:
                new = "FB-" + label_code(6)
                did = "" if new.lower() in seen or db.device_any_case(new) else new
            secret = secret or label_code(10)
            if not BOX_ID_RE.match(did):
                raise HTTPException(400, f"box ID {did[:40]!r}: use 3 to 40 letters, numbers, - or _")
            if not BOX_SECRET_RE.match(secret):
                raise HTTPException(400, f"secret for {did}: use 8 to 40 letters, numbers, - or _")
            if len(set(secret)) < 4 or secret.lower() == did.lower() or secret in "01234567890123456789":
                raise HTTPException(400, f"secret for {did} is too easy to guess")
            if did.lower() in seen or db.device_any_case(did):
                raise HTTPException(409, f"box ID {did} already exists")
            seen.add(did.lower())
            made.append({"id": did, "secret": secret})
        rows = []
        for m in made:
            salt = sec.new_salt()
            rows.append((m["id"], salt, sec.hash_secret(m["secret"], salt), db.now()))
        with db.transaction() as t:
            for r in rows:
                t.run("INSERT INTO devices (id, secret_salt, secret_hash, owner_id, name, pod_id, created) "
                      "VALUES (?, ?, ?, NULL, '', NULL, ?)", r)
        audit(a, "boxes_added", "device", made[0]["id"], {"ids": [m["id"] for m in made]}, client_ip(request))
        return {"boxes": made}

    @app.post("/api/admin/boxes/{did}/secret")
    def new_box_secret(did: str, request: Request, a=Depends(need("devices.write"))):
        """A lost label: make a new secret. A box already set up is refused by the API after this, which puts it back
        into set-up mode by itself, so it can be registered again with the new label."""
        dev = db.device(did)
        if not dev:
            raise HTTPException(404, "no such box")
        if dev["owner_id"]:
            raise HTTPException(409, "unpair the box from its owner first")
        secret, salt = label_code(10), sec.new_salt()
        db.run("UPDATE devices SET secret_salt = ?, secret_hash = ? WHERE id = ?", (salt, sec.hash_secret(secret, salt), did))
        audit(a, "box_secret_reset", "device", did, {}, client_ip(request))
        return {"boxes": [{"id": did, "secret": secret}]}

    @app.delete("/api/admin/boxes/{did}")
    def delete_box(did: str, request: Request, a=Depends(need("devices.write"))):
        """Only for a mistake: a box that was never registered and never switched on."""
        dev = db.device(did)
        if not dev:
            raise HTTPException(404, "no such box")
        if dev["owner_id"] or dev["last_seen"]:
            raise HTTPException(409, "this box has been used, so it cannot be deleted")
        db.run("DELETE FROM devices WHERE id = ? AND owner_id IS NULL AND last_seen = 0", (did,))
        audit(a, "box_deleted", "device", did, {}, client_ip(request))
        return {"ok": True}

    @app.post("/api/admin/devices/{did}/unpair")
    async def unpair(did: str, request: Request, a=Depends(need("devices.write"))):
        body = await request.json()
        reason = str(body.get("reason", "")).strip()[:200]
        dev = db.device(did)
        if not dev:
            raise HTTPException(404, "no such device")
        if not reason:
            raise HTTPException(400, "give a reason")
        db.run("UPDATE devices SET owner_id = NULL, live_until = 0 WHERE id = ?", (did,))
        audit(a, "device_unpaired", "device", did, {"owner": dev["owner_id"], "reason": reason}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/streamers")
    def streamers(a=Depends(need("read"))):
        rows = db.run("SELECT DISTINCT u.* FROM users u JOIN devices d ON d.owner_id = u.id ORDER BY u.created DESC LIMIT 200")
        kycs = {r["user_id"]: r for r in db.run("SELECT * FROM kyc")}
        return {"items": [{"id": u["id"], **person(u["email"], u["username"], u["name"]), "email": u["email"], "kyc": (kycs.get(u["id"]) or {"status": "none"})["status"],
                           "joined": u["created"]} for u in rows]}

    # ------------------------------------------------ bets & settlements --------------------------------------------------
    def bet_item(r):
        return {"id": r["id"], "bettor": r.get("username") or (r.get("email") or "").split("@")[0], "bettor_id": r["user_id"],
                "game": r["game"], "stream_id": "STR-" + r["device_id"][-6:].upper(), "device_id": r["device_id"], "market": r["market"], "pick": r["pick"],
                "stake": int(r["stake"]), "odds": r["odds"], "currency": r["currency"], "status": r["status"], "payout": int(r["payout"]), "placed_at": r["placed_at"]}

    @app.get("/api/admin/bets")
    def admin_bets(state: str = "live", q: str = "", a=Depends(need("read"))):
        sql = "SELECT b.*, u.username, u.email FROM bets b JOIN users u ON u.id = b.user_id WHERE 1=1"
        args = []
        if state == "live":
            sql += " AND b.status = 'open'"
        elif state == "settled":
            sql += " AND b.status <> 'open'"
        q = q.strip().lower()[:60]
        if q:
            sql += " AND (lower(u.email) LIKE ? OR lower(COALESCE(u.username, '')) LIKE ? OR b.id = ? OR lower(b.device_id) LIKE ?)"
            args += [f"%{q}%", f"%{q}%", q, f"%{q}%"]
        rows = db.run(sql + " ORDER BY b.placed_at DESC LIMIT 200", args)
        return {"items": [bet_item(r) for r in rows]}

    @app.post("/api/admin/bets/{bid}/void")
    async def void_bet(bid: str, request: Request, a=Depends(need("bets.write"))):
        body = await request.json()
        reason = str(body.get("reason", "")).strip()[:200]
        b = db.bet(bid)
        if not b:
            raise HTTPException(404, "no such bet")
        if b["status"] != "open":
            raise HTTPException(409, f"this bet is already {b['status']}")
        if not reason:
            raise HTTPException(400, "give a reason: the bettor is told")
        why = "Voided by FastBet: " + reason
        if b["currency"] == "NGN":
            closed = cash.settle_bet(b, "void", b["stake"], why)
        else:
            closed = db.settle_bet(bid, "void", b["stake"], why)
            if closed:
                db.wallet_add(b["user_id"], "bet_refund", b["stake"], ref=bid, note="Bet refunded")
        if not closed:
            raise HTTPException(409, "this bet changed while you were voiding it")
        db.add_notification(b["user_id"], "bet_void", "Bet Refunded", why, None if b["currency"] == "NGN" else b["stake"], bid)
        audit(a, "bet_voided", "bet", bid, {"reason": reason, "stake": int(b["stake"]), "currency": b["currency"]}, client_ip(request))
        return {"ok": True}

    # ------------------------------------------------ disputes (settlement + payments) -------------------------------------
    def dispute_item(x):
        return {"id": x["id"], "kind": x["kind"], "ref_type": x["ref_type"], "ref_id": x["ref_id"], "claim": x["claim"], "amount_kobo": int(x["amount_kobo"]),
                "status": x["status"], "resolution": x["resolution"], "created": x["created"], "user_id": x["user_id"],
                **person(x.get("email") or "", x.get("username"), x.get("name"))}

    @app.get("/api/admin/disputes")
    def disputes(kind: str = "all", status: str = "all", a=Depends(need("read"))):
        sql, args = "SELECT d.*, u.email, u.username, u.name FROM disputes d JOIN users u ON u.id = d.user_id WHERE 1=1", []
        if kind == "bet":
            sql += " AND d.kind = 'bet_settlement'"
        elif kind == "payment":
            sql += " AND d.kind <> 'bet_settlement'"
        if status == "pending":
            sql += " AND d.status = 'pending'"
        return {"items": [dispute_item(x) for x in db.run(sql + " ORDER BY d.created DESC LIMIT 200", args)]}

    @app.post("/api/admin/disputes/{did}/resolve")
    async def resolve_dispute(did: str, request: Request, a=Depends(need("disputes.resolve"))):
        body = await request.json()
        action, note = str(body.get("action", "")), str(body.get("note", "")).strip()[:200]
        x = db.one("SELECT * FROM disputes WHERE id = ?", (did,))
        if not x:
            raise HTTPException(404, "no such dispute")
        if x["status"] != "pending":
            raise HTTPException(409, "this dispute is already " + x["status"])
        if action not in ("uphold", "refund", "escalate"):
            raise HTTPException(400, "choose uphold, refund or escalate")
        if action == "refund":
            if a["role"] not in PERMS["finance.write"]:
                raise HTTPException(403, "only finance can refund money")
            if not note:
                raise HTTPException(400, "write a short note for the audit trail")
            amt = int(x["amount_kobo"])
            if amt <= 0 and x["ref_type"] == "bet":
                b = db.bet(x["ref_id"])
                amt = int(b["stake"]) if b and b["currency"] == "NGN" else 0
            if amt <= 0:
                raise HTTPException(400, "there is no cash amount to refund on this dispute")
            with db.transaction() as t:
                _, n = t.execute("UPDATE disputes SET status = 'resolved', resolution = 'refund', note = ?, resolved_by = ?, resolved_at = ? WHERE id = ? AND status = 'pending'",
                                 (note, a["id"], db.now(), did))
                if n != 1:
                    raise HTTPException(409, "this dispute changed while you were resolving it")
                ledger.adjust(t, x["user_id"], amt, f"dispute-refund:{did}", f"Dispute refund: {note}"[:200], a["id"])
        else:
            n = db.run("UPDATE disputes SET status = ?, resolution = ?, note = ?, resolved_by = ?, resolved_at = ? WHERE id = ? AND status = 'pending' RETURNING id",
                       ("escalated" if action == "escalate" else "resolved", action, note, a["id"], db.now(), did))
            if not n:
                raise HTTPException(409, "this dispute changed while you were resolving it")
            if action == "escalate":
                db.run("INSERT INTO account_flags (id, user_id, reason, source, status, created) VALUES (?, ?, ?, 'dispute', 'pending', ?)",
                       (db.new_id(), x["user_id"], f"Escalated dispute {did[:8]}: {x['claim'][:120]}", db.now()))
        audit(a, "dispute_" + action, "dispute", did, {"note": note, "amount_kobo": int(x["amount_kobo"])}, client_ip(request))
        return {"ok": True}

    # ------------------------------------------------ financial operations -------------------------------------------------
    @app.get("/api/admin/withdrawals")
    def admin_withdrawals(status: str = "all", a=Depends(need("finance.read"))):
        sql, args = "SELECT w.*, u.email, u.username, u.name FROM withdrawals w JOIN users u ON u.id = w.user_id", []
        if status != "all":
            sql += " WHERE w.status = ?"
            args.append(status)
        rows = db.run(sql + " ORDER BY CASE w.status WHEN 'pending' THEN 0 ELSE 1 END, w.created DESC LIMIT 200", args)
        return {"items": [{**cash.withdrawal_view(w), "user_id": w["user_id"], **person(w["email"], w["username"], w["name"]),
                           "kyc": cash.kyc_of(w["user_id"])["status"]} for w in rows]}

    @app.post("/api/admin/withdrawals/{wid}/approve")
    def approve(wid: str, request: Request, a=Depends(need("finance.write"))):
        try:
            w = cash.approve_withdrawal(wid, a["id"])
        except cash.CashError as e:
            raise HTTPException(e.status, e.message)
        except pay.PaymentError as e:
            raise HTTPException(503, "the payment provider is not available: " + str(e))
        audit(a, "withdrawal_approved", "withdrawal", wid, {"amount_kobo": int(w["amount_kobo"]), "user": w["user_id"]}, client_ip(request))
        return cash.withdrawal_view(w)

    @app.post("/api/admin/withdrawals/{wid}/reject")
    async def reject(wid: str, request: Request, a=Depends(need("finance.write"))):
        body = await request.json()
        reason = str(body.get("reason", "")).strip()
        if reason == "Other":
            reason = "Other: " + str(body.get("other", "")).strip()
        try:
            w = cash.reject_withdrawal(wid, a["id"], reason)
        except cash.CashError as e:
            raise HTTPException(e.status, e.message)
        db.add_notification(w["user_id"], "wallet", "Withdrawal Rejected", f"Your withdrawal was not approved: {reason[:120]}. The money is back in your wallet.", None, wid)
        audit(a, "withdrawal_rejected", "withdrawal", wid, {"reason": reason, "amount_kobo": int(w["amount_kobo"])}, client_ip(request))
        return cash.withdrawal_view(w)

    @app.get("/api/admin/deposits")
    def admin_deposits(a=Depends(need("finance.read"))):
        rows = db.run("SELECT d.*, u.email, u.username, u.name FROM deposits d JOIN users u ON u.id = d.user_id ORDER BY d.created DESC LIMIT 200")
        return {"items": [{"id": r["id"], "reference": r["provider_ref"] or r["id"], "provider": r["provider"], "user_id": r["user_id"],
                           **person(r["email"], r["username"], r["name"]), "amount_kobo": int(r["amount_kobo"]), "status": r["status"],
                           "created": r["created"]} for r in rows]}

    @app.post("/api/admin/deposits/{dep}/flag")
    async def flag_deposit(dep: str, request: Request, a=Depends(need("finance.write"))):
        r = db.one("SELECT * FROM deposits WHERE id = ?", (dep,))
        if not r:
            raise HTTPException(404, "no such deposit")
        db.run("INSERT INTO account_flags (id, user_id, reason, source, status, created) VALUES (?, ?, ?, 'finance', 'pending', ?)",
               (db.new_id(), r["user_id"], f"Deposit {r['provider_ref'] or dep} needs checking", db.now()))
        audit(a, "deposit_flagged", "deposit", dep, {}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/ledger/health")
    def ledger_health(a=Depends(need("finance.read"))):
        r = ledger.reconcile()
        return {**r, "house_kobo": ledger.system_balance("house"), "escrow_kobo": ledger.system_balance("escrow"),
                "withdrawal_hold_kobo": ledger.system_balance("withdrawal_hold"), "external_kobo": ledger.system_balance("external"),
                "audit": verify_audit()}

    @app.post("/api/admin/sandbox/withdrawals/{wid}/complete")
    async def sandbox_payout(wid: str, request: Request, a=Depends(need("finance.write"))):
        """Sandbox provider only: act as the bank and report the payout done (or failed), through the real webhook path."""
        if E("PAYMENT_PROVIDER", "sandbox") != "sandbox":
            raise HTTPException(404, "not found")
        body = await request.json() if (await request.body()) else {}
        w = db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,))
        if not w or w["status"] != "processing":
            raise HTTPException(409, "only a withdrawal being processed can be completed")
        ev = {"event_id": f"sbx-{wid}-{int(time.time() * 1000)}", "type": "payout.failed" if body.get("fail") else "payout.succeeded",
              "provider_ref": w["provider_ref"], "amount_kobo": int(w["amount_kobo"]), "currency": "NGN"}
        out = cash.apply_event("sandbox", ev)
        audit(a, "sandbox_payout_" + ("failed" if body.get("fail") else "completed"), "withdrawal", wid, {"outcome": out}, client_ip(request))
        return {"outcome": out}

    # ------------------------------------------------ compliance & responsible gambling -------------------------------------
    @app.get("/api/admin/compliance/flags")
    def flags(status: str = "pending", a=Depends(need("read"))):
        sql = "SELECT f.*, u.email, u.username, u.name FROM account_flags f JOIN users u ON u.id = f.user_id"
        args = []
        if status != "all":
            sql += " WHERE f.status = ?"
            args.append(status)
        return {"items": [{"id": f["id"], "user_id": f["user_id"], **person(f["email"], f["username"], f["name"]), "reason": f["reason"], "source": f["source"],
                           "status": f["status"], "created": f["created"], "resolution": f["resolution"]}
                          for f in db.run(sql + " ORDER BY f.created DESC LIMIT 200", args)]}

    @app.post("/api/admin/compliance/flags/{fid}/resolve")
    async def resolve_flag(fid: str, request: Request, a=Depends(need("compliance"))):
        body = await request.json()
        action, note = str(body.get("action", "")), str(body.get("note", "")).strip()[:200]
        f = db.one("SELECT * FROM account_flags WHERE id = ?", (fid,))
        if not f:
            raise HTTPException(404, "no such flag")
        if action not in ("dismiss", "suspend", "limit"):
            raise HTTPException(400, "choose dismiss, suspend or limit")
        if not note:
            raise HTTPException(400, "write a short note")
        n = db.run("UPDATE account_flags SET status = 'resolved', resolution = ?, resolved_by = ?, resolved_at = ? WHERE id = ? AND status = 'pending' RETURNING id",
                   (action + ": " + note, a["id"], db.now(), fid))
        if not n:
            raise HTTPException(409, "this flag was already handled")
        if action == "suspend":
            db.run("UPDATE users SET status = 'suspended' WHERE id = ?", (f["user_id"],))
            db.bump_epoch(f["user_id"])
        elif action == "limit":
            cash.set_limits(f["user_id"], daily_deposit=int(body.get("daily_deposit_kobo") or 1_000_000))
        audit(a, "flag_" + action, "user", f["user_id"], {"flag": fid, "note": note}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/compliance/limits")
    def limit_requests(a=Depends(need("read"))):
        rows = db.run("SELECT r.*, u.email, u.username, u.name FROM rg_limits r JOIN users u ON u.id = r.user_id WHERE r.pending_json <> '' ORDER BY r.pending_effective")
        return {"items": [{"user_id": r["user_id"], **person(r["email"], r["username"], r["name"]), "pending": json.loads(r["pending_json"]),
                           "effective": r["pending_effective"], "current": cash.limits_of(r["user_id"])} for r in rows]}

    @app.post("/api/admin/compliance/limits/{uid}/decide")
    async def decide_limit(uid: str, request: Request, a=Depends(need("compliance"))):
        body = await request.json()
        action = str(body.get("action", ""))
        r = db.one("SELECT * FROM rg_limits WHERE user_id = ?", (uid,))
        if not r or not r["pending_json"]:
            raise HTTPException(404, "no pending limit change")
        if action == "approve":
            p = json.loads(r["pending_json"])
            sets = ", ".join(f"{k} = ?" for k in p if k in ("daily_deposit_kobo", "weekly_deposit_kobo", "daily_stake_kobo"))
            db.run(f"UPDATE rg_limits SET {sets}, pending_json = '', pending_effective = 0, updated = ? WHERE user_id = ?",
                   [v for k, v in p.items() if k in ("daily_deposit_kobo", "weekly_deposit_kobo", "daily_stake_kobo")] + [db.now(), uid])
        elif action == "deny":
            db.run("UPDATE rg_limits SET pending_json = '', pending_effective = 0, updated = ? WHERE user_id = ?", (db.now(), uid))
        else:
            raise HTTPException(400, "choose approve or deny")
        audit(a, "limit_" + action, "user", uid, {"pending": r["pending_json"]}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/compliance/kyc")
    def kyc_queue(status: str = "submitted", a=Depends(need("read"))):
        sql = "SELECT k.*, u.email, u.username, u.name AS uname, u.dob FROM kyc k JOIN users u ON u.id = k.user_id"
        args = []
        if status != "all":
            sql += " WHERE k.status = ?"
            args.append(status)
        return {"items": [{"user_id": k["user_id"], **person(k["email"], k["username"], k["uname"]), "full_name": k["full_name"], "id_type": k["id_type"],
                           "id_last4": k["id_last4"], "dob": k["dob"], "status": k["status"], "submitted": k["submitted"], "note": k["note"]}
                          for k in db.run(sql + " ORDER BY k.submitted DESC LIMIT 200", args)]}

    @app.post("/api/admin/compliance/kyc/{uid}/decide")
    async def decide_kyc(uid: str, request: Request, a=Depends(need("compliance"))):
        body = await request.json()
        action, note = str(body.get("action", "")), str(body.get("note", "")).strip()[:200]
        k = db.one("SELECT * FROM kyc WHERE user_id = ?", (uid,))
        if not k or k["status"] != "submitted":
            raise HTTPException(409, "there is no pending verification for this user")
        if action not in ("approve", "reject") or (action == "reject" and not note):
            raise HTTPException(400, "choose approve, or reject with a note")
        status = "verified" if action == "approve" else "rejected"
        db.run("UPDATE kyc SET status = ?, note = ?, reviewed_by = ?, reviewed_at = ?, updated = ? WHERE user_id = ? AND status = 'submitted'",
               (status, note, a["id"], db.now(), db.now(), uid))
        db.add_notification(uid, "wallet", "Identity " + ("Verified" if action == "approve" else "Not Verified"),
                            "You can now withdraw without the ID limit." if action == "approve" else f"We could not verify your ID: {note}", None, None)
        audit(a, "kyc_" + status, "user", uid, {"note": note}, client_ip(request))
        return {"status": status}

    # ------------------------------------------------ help, support, audit, search ---------------------------------------
    @app.post("/api/admin/support")
    async def support(request: Request, a=Depends(current_admin)):
        body = await request.json()
        topic, msg = str(body.get("topic", "")).strip()[:60], str(body.get("message", "")).strip()[:1000]
        if not topic or len(msg) < 5:
            raise HTTPException(400, "choose a topic and write a message")
        sid = db.new_id()
        db.run("INSERT INTO support_messages (id, admin_id, topic, message, status, created) VALUES (?, ?, ?, ?, 'open', ?)", (sid, a["id"], topic, msg, db.now()))
        audit(a, "support_message", "support", sid, {"topic": topic}, client_ip(request))
        return {"id": sid}

    @app.get("/api/admin/messages")
    def user_messages(a=Depends(need("read"))):
        """What bettors and streamers sent from Help -> Contact Support, open ones first."""
        rows = db.run("SELECT m.*, u.username, u.name, u.email FROM user_messages m LEFT JOIN users u ON u.id = m.user_id "
                      "ORDER BY CASE WHEN m.status = 'open' THEN 0 ELSE 1 END, m.created DESC LIMIT 200")
        files = people.files_of([r["id"] for r in rows])
        return {"items": [{"id": r["id"], "topic": r["topic"], "body": r["body"], "status": r["status"], "created": r["created"],
                           "username": r["username"] or "", "email": r["email"] or "", "files": files.get(r["id"], [])} for r in rows]}

    @app.get("/api/admin/messages/{mid}/files/{fid}")
    def message_file(mid: str, fid: str, a=Depends(need("read"))):
        return people.download(mid, fid)

    @app.delete("/api/admin/users/{uid}/avatar")
    def remove_photo(uid: str, request: Request, a=Depends(need("users.suspend"))):
        """A profile photo that should not be there."""
        if not db.one("SELECT user_id FROM avatars WHERE user_id = ?", (uid,)):
            raise HTTPException(404, "this user has no photo")
        people.drop_avatar(uid)
        audit(a, "photo_removed", "user", uid, {}, client_ip(request))
        return {"ok": True}

    @app.post("/api/admin/messages/{mid}/close")
    def close_message(mid: str, request: Request, a=Depends(need("users.suspend"))):
        if not db.run("UPDATE user_messages SET status = 'closed' WHERE id = ? AND status = 'open' RETURNING id", (mid,)):
            raise HTTPException(404, "no such open message")
        audit(a, "message_closed", "message", mid, {}, client_ip(request))
        return {"ok": True}

    @app.post("/api/admin/notes")
    async def admin_note(request: Request, a=Depends(current_admin)):
        body = await request.json()
        note = str(body.get("note", "")).strip()[:500]
        if len(note) < 3:
            raise HTTPException(400, "write a note")
        audit(a, "admin_note", "note", "", {"note": note}, client_ip(request))
        return {"ok": True}

    @app.get("/api/admin/audit")
    def audit_list(limit: int = 100, offset: int = 0, a=Depends(need("read"))):
        rows = db.run("SELECT seq, id, ts, admin_email, action, target_type, target_id, detail, ip FROM audit_log ORDER BY seq DESC LIMIT ? OFFSET ?",
                      (min(max(limit, 1), 300), max(offset, 0)))
        return {"total": one_n("SELECT COUNT(*) AS n FROM audit_log"), "chain": verify_audit() if a["role"] == "super" else None,
                "items": [{**r, "detail": json.loads(r["detail"] or "{}")} for r in rows]}

    @app.get("/api/admin/search")
    def search(q: str = "", a=Depends(need("read"))):
        q = q.strip().lower()[:60]
        if len(q) < 2:
            return {"users": [], "bets": [], "devices": []}
        u = db.run("SELECT id, email, username, name FROM users WHERE lower(email) LIKE ? OR lower(COALESCE(username, '')) LIKE ? OR lower(name) LIKE ? LIMIT 5",
                   (f"%{q}%", f"%{q}%", f"%{q}%"))
        b = db.run("SELECT id, market, status FROM bets WHERE id LIKE ? LIMIT 5", (f"{q}%",))
        dv = db.run("SELECT id, name FROM devices WHERE lower(id) LIKE ? LIMIT 5", (f"%{q}%",))
        return {"users": u, "bets": b, "devices": dv}

    @app.get("/api/admin/admins")
    def admins(a=Depends(need("admins"))):
        return {"items": [{"id": x["id"], "email": x["email"], "name": x["name"], "role": x["role"], "two_factor": bool(x["totp_enabled"]),
                           "disabled": bool(x["disabled"]), "created": x["created"]} for x in db.run("SELECT * FROM admins ORDER BY created")]}
