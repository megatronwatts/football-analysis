"""Matchboard API (Vercel Python function; also runs locally with uvicorn).

Public:  POST /api/waitlist (landing page early-access email)
Users:   POST /api/signup, /api/login -> session token;  GET/PUT /api/me
         POST /api/password/forgot, /api/password/reset  (emailed one-hour link)
Devices: POST /api/devices/claim (device id + secret from the box), DELETE /api/devices/{id}
Live:    POST /api/devices/{id}/golive -> starts this user's pod;  GET /api/devices/{id}/session -> short-lived
         URLs on the pod;  POST /api/devices/{id}/stop -> the worker saves the summary, then the pod stops
History: GET /api/devices/{id}/matches, GET /api/matches/{id}
Pi:      POST /api/device/heartbeat (headers X-Device-Id, X-Device-Secret) every ~20 s: online + picture seen
         GET  /api/device/endpoint -> the pod's ws URL once Go Live was pressed (otherwise status "idle")
Pod:     POST /api/device/results, /api/device/done (header X-Worker-Token, one token per device)
Admin:   POST /api/admin/devices     (header X-Admin-Token) -> new device id + secret for a box
Betting (play coins; real Naira only with CASH_ENABLED=1, see _routes_cash.py / _cash.py / _ledger.py): GET /api/games, /api/games/{id}, POST /api/games/{id}/bets,
         GET /api/bets, /api/bets/{id}, /api/wallet, POST /api/wallet/claim, GET /api/wallet/transactions,
         GET /api/leaderboard, /api/leaderboard/users/{name}, /api/notifications, POST /api/notifications/read,
         GET/PUT /api/me/prefs, POST /api/me/password, /api/me/email/start, /api/me/email/confirm,
         /api/me/logout-others, /api/me/deactivate, DELETE /api/me

Env (Vercel -> Settings -> Environment Variables):
  DATABASE_URL     Supabase Postgres connection string (transaction pooler); unset = local SQLite
  SESSION_SECRET, VIEW_SECRET, WORKER_TOKEN_SECRET, ADMIN_TOKEN   long random strings (see site/README.md).
                   Each pod gets its own token derived from WORKER_TOKEN_SECRET + the device id.
  RUNPOD_API_KEY, POD_IMAGE, GPU_TYPE (default RTX 4090), CLOUD_TYPE, DATA_CENTER_IDS, MAX_PODS, WORKER_ENV
                   The RunPod key stays here. Pods are never given it: they ask this API to stop them.
  PUBLIC_URL       this API's https URL (pods call PUBLIC_URL/api/device/results and /done)
  WEB_URL          the front end's URL (links in emails); LIVE_HOURS how long Go Live allows a pod (default 4)
  REGISTRY_AUTH_ID RunPod's id for the registry login, when POD_IMAGE is private
  LOCAL_PODS=1     demo: "pods" are worker subprocesses on this machine (see _localpods.py)
  LOCAL_WORKER_URL testing: no RunPod, every device uses this one running worker
  LAPTOP_WORKER_DEVICES  comma list of box ids whose Go Live uses a worker running on someone's laptop (it registers
                   its public https tunnel address, see demo/run_demo.py --api) instead of starting a RunPod pod.
                   Other boxes still get RunPod pods. Empty (default) = feature off.
  LAPTOP_WORKER_HOSTS    host names a laptop worker may register (default trycloudflare.com)
  SESSION_HOURS    default 72;  mail options: see _mail.py
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests  # noqa: E402
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request  # noqa: E402

import _mail as mail  # noqa: E402
import _routes_bets as rb  # noqa: E402
import _routes_people as people  # noqa: E402
import _routes_stream as rs  # noqa: E402
import _security as sec  # noqa: E402
import _store as db  # noqa: E402

E = os.environ.get
SESSION_SECRET = E("SESSION_SECRET", "")
VIEW_SECRET = E("VIEW_SECRET", "")
WORKER_TOKEN_SECRET = E("WORKER_TOKEN_SECRET", "") or E("WORKER_TOKEN", "")   # WORKER_TOKEN = old name
ADMIN_TOKEN = E("ADMIN_TOKEN", "")
RUNPOD_API = "https://rest.runpod.io/v1"
RUNPOD_KEY = E("RUNPOD_API_KEY", "")
POD_IMAGE = E("POD_IMAGE", "")
GPU_TYPE = E("GPU_TYPE", "NVIDIA GeForce RTX 4090")
CLOUD_TYPE = E("CLOUD_TYPE", "SECURE")
DATA_CENTER_IDS = [d for d in E("DATA_CENTER_IDS", "").split(",") if d]
MAX_PODS = int(E("MAX_PODS", "3"))
WORKER_ENV = json.loads(E("WORKER_ENV", "{}") or "{}")
WORKER_PORT = E("WORKER_PORT", "8000")
LOCAL_WORKER_URL = E("LOCAL_WORKER_URL", "").rstrip("/")
LOCAL_PODS = E("LOCAL_PODS") == "1"
LAPTOP_DEVICES = {x for x in E("LAPTOP_WORKER_DEVICES", "").replace(" ", "").split(",") if x}
LAPTOP_HOSTS = [x.lower() for x in E("LAPTOP_WORKER_HOSTS", "trycloudflare.com").replace(" ", "").split(",") if x]
LAPTOP_TTL = 90          # seconds a laptop worker's address stays valid without being refreshed
WEB_URL = E("WEB_URL", "http://localhost:3001").rstrip("/")
LIVE_HOURS = float(E("LIVE_HOURS", "4"))
PUBLIC_URL = E("PUBLIC_URL", "").rstrip("/")
SESSION_HOURS = float(E("SESSION_HOURS", "72"))
VIEW_MINUTES = 30
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")

if not (SESSION_SECRET and VIEW_SECRET and WORKER_TOKEN_SECRET):
    raise RuntimeError("set SESSION_SECRET, VIEW_SECRET and WORKER_TOKEN_SECRET (see site/README.md)")
if LOCAL_PODS:
    import _localpods as localpods  # noqa: E402

app = FastAPI(title="Matchboard API", docs_url=None, redoc_url=None)
limiter = sec.Limiter()


def client_ip(request: Request):
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


# ---- auth dependencies -----------------------------------------------------------------------------
def current_user(authorization: str = Header("")):
    p = sec.verify(authorization.removeprefix("Bearer ").strip(), SESSION_SECRET)
    if not p or p.get("kind") != "session":
        raise HTTPException(401, "please log in")
    u = db.user_by_id(p["uid"])
    if not u or p.get("ep", 0) != u.get("token_epoch", 0):      # "log out everywhere" / password change ends old sessions
        raise HTTPException(401, "please log in")
    if p.get("sid"):                                            # sessions from before this existed have no id and stay valid
        s = db.one("SELECT last_seen, revoked FROM user_sessions WHERE id = ? AND user_id = ?", (p["sid"], u["id"]))
        if not s or s["revoked"]:
            raise HTTPException(401, "please log in")
        if db.now() - s["last_seen"] > 300:
            db.run("UPDATE user_sessions SET last_seen = ? WHERE id = ?", (db.now(), p["sid"]))
        u["_sid"] = p["sid"]
    return u


def owned_device(device_id: str, user=Depends(current_user)):
    d = db.device(device_id)
    if not d or d["owner_id"] != user["id"]:
        raise HTTPException(404, "no such device on your account")
    return d


def device_auth(request: Request, x_device_id: str = Header(""), x_device_secret: str = Header("")):
    key = "dev:" + x_device_id
    if limiter.blocked(key):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    d = db.device(x_device_id) if DEVICE_RE.match(x_device_id or "") else None
    if not d or not sec.check_secret(x_device_secret, d and d["secret_salt"], d and d["secret_hash"]):
        limiter.failed(key)
        raise HTTPException(401, "bad device id or secret")
    return d


def worker_token_for(did):
    """One token per device: a leaked pod token can only act for that device, never for another user's."""
    return sec.b64(hmac.new(WORKER_TOKEN_SECRET.encode(), b"worker:" + did.encode(), hashlib.sha256).digest())


def worker_auth(token, did):
    return bool(did) and secrets.compare_digest(token or "", worker_token_for(did))


# ---- the software on the boxes ---------------------------------------------------------------------
COMMAND_TTL = 600        # a restart or update the box did not pick up by then is forgotten


def release():
    """The newest signed box software (site/tools/make_release.py), or {} when none was made yet."""
    try:
        return json.loads((Path(__file__).resolve().parent / "_release.json").read_text())
    except (OSError, ValueError):
        return {}


RELEASE = release()


def version_of(v):
    return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d{1,4}(\.\d{1,4}){2}", v or "") else (0, 0, 0)


def box_software(d):
    can = [x for x in (d.get("can") or "").split(",") if x]
    waiting = d.get("command") if d.get("command") and time.time() - d.get("command_at", 0) <= COMMAND_TTL else None
    return {"version": d.get("version") or None, "can_restart": "restart" in can, "can_update": "update" in can, "latest": RELEASE.get("version"),
            "update_available": bool(d.get("version")) and version_of(RELEASE.get("version")) > version_of(d["version"]),
            "command": waiting, "note": d.get("box_note") or ""}


def public_device(d):
    now = time.time()
    online = now - d.get("last_seen", 0) < 60
    return {"id": d["id"], "name": d["name"], "pod_id": d.get("pod_id"), "created": d["created"],
            "online": online, "signal": online and bool(d.get("signal")), "live": d.get("live_until", 0) > now, **box_software(d)}


def my_devices(uid):
    return [public_device(d) for d in db.devices_of(uid)]


def agent_name(request):
    """"Chrome on Windows", from the browser's User-Agent header."""
    ua = request.headers.get("user-agent", "")
    app_ = next((n for k, n in (("Edg", "Edge"), ("OPR", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"),
                                ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari")) if k in ua), "Browser")
    os_ = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS", "macOS"),
                               ("CrOS", "ChromeOS"), ("Linux", "Linux")) if k in ua), "unknown device")
    return f"{app_} on {os_}"


def session_for(user, request):
    exp, ep, sid = int(time.time() + SESSION_HOURS * 3600), user.get("token_epoch", 0), db.new_id()
    db.run("INSERT INTO user_sessions (id, user_id, agent, epoch, created, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
           (sid, user["id"], agent_name(request), ep, db.now(), db.now()))
    return {"token": sec.sign({"kind": "session", "uid": user["id"], "exp": exp, "ep": ep, "sid": sid}, SESSION_SECRET),
            "email": user["email"], "expires": exp}


# ---- users -------------------------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"ok": True, "db": "postgres" if db.DATABASE_URL else "sqlite",
            "pods": "local-worker" if LOCAL_WORKER_URL else "runpod"}


@app.post("/api/signup")
async def signup(request: Request):
    body = await request.json()
    email, pw = str(body.get("email", "")).strip().lower(), str(body.get("password", ""))
    if not EMAIL_RE.match(email) or len(email) > 200:
        raise HTTPException(400, "enter a valid email address")
    if len(pw) < 8:
        raise HTTPException(400, "password must be at least 8 characters")
    if limiter.blocked("signup:" + client_ip(request)):
        raise HTTPException(429, "too many sign-ups from here; wait a few minutes")
    if db.user_by_email(email):
        limiter.failed("signup:" + client_ip(request))
        raise HTTPException(409, "an account with this email already exists")
    inviter = None
    if str(body.get("ref") or "").strip():
        inviter = people.owner_of_code(body["ref"])
        if not inviter:
            limiter.failed("signup:" + client_ip(request))
            raise HTTPException(400, {"code": "bad_ref", "message": "We do not know that referral code. Check it, or leave it empty."})
    salt = sec.new_salt()
    uid = db.create_user(email, salt, sec.hash_secret(pw, salt))
    if inviter:
        db.run("UPDATE users SET referred_by = ? WHERE id = ?", (inviter["id"], uid))
    if str(body.get("name", "")).strip():
        db.set_name(uid, str(body["name"]).strip()[:60])
    limiter.failed("signup:" + client_ip(request))   # counts sign-ups too: max 8 per 5 min per address
    if body.get("role") in ("bettor", "streamer"):
        db.set_prefs(uid, {"role": body["role"]})
    return session_for(db.user_by_id(uid), request)


@app.post("/api/waitlist")
async def waitlist(request: Request):
    """Landing page: leave an email to hear when FastBet opens. Public, rate limited, stores the address once."""
    body = await request.json()
    email = str(body.get("email", "")).strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 200:
        raise HTTPException(400, "enter a valid email address")
    if body.get("adult") is False:
        raise HTTPException(400, "FastBet is for adults only")
    key = "waitlist:" + client_ip(request)
    if limiter.blocked(key):
        raise HTTPException(429, "too many tries from here; wait a few minutes")
    limiter.failed(key)                               # counts every try: max 8 per 5 min per address
    added = db.waitlist_add(email, str(body.get("source", "landing")), hashlib.sha256(client_ip(request).encode()).hexdigest())
    return {"ok": True, "new": added}


@app.post("/api/login")
async def login(request: Request):
    body = await request.json()
    email, pw = str(body.get("email", "")).strip().lower(), str(body.get("password", ""))
    ip = client_ip(request)
    if limiter.blocked("login:" + email) or limiter.blocked("ip:" + ip):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    u = db.user_by_email(email)
    if not sec.check_secret(pw, u and u["pw_salt"], u and u["pw_hash"]):
        limiter.failed("login:" + email)
        limiter.failed("ip:" + ip)
        raise HTTPException(401, "wrong email or password")
    if u.get("deactivated"):                       # logging back in reactivates a deactivated account
        db.set_deactivated(u["id"], False)
    if rb.prefs_of(u)["email_2fa"] and mail.ready():
        return {"needs_code": True, **send_code(u, "login")}
    return session_for(u, request)


# ---- six-digit codes by email: confirming an address, and the optional second sign-in step ---------------------------
def code_hash(kind, uid, code):
    return hmac.new(SESSION_SECRET.encode(), f"{kind}:{uid}:{code}".encode(), hashlib.sha256).hexdigest()[:32]


def send_code(u, kind):
    key = f"sendcode:{kind}:{u['id']}"
    if limiter.blocked(key):
        raise HTTPException(429, "too many codes sent; wait a few minutes")
    limiter.failed(key)
    code = f"{secrets.randbelow(1_000_000):06d}"
    try:
        sent = mail.send(u["email"], "Your FastBet code", f"Your code is {code}. It works for 10 minutes.\n\nIf this was not you, change your password.")
    except Exception as e:
        print("code email not sent:", type(e).__name__, flush=True)
        sent = False
    if not sent:
        raise HTTPException(503, "we could not send the email just now; try again in a minute")
    a, _, dom = u["email"].partition("@")
    return {"ticket": sec.sign({"kind": "code:" + kind, "uid": u["id"], "h": code_hash(kind, u["id"], code), "pw": pw_tag(u),
                                "exp": int(time.time() + 600)}, SESSION_SECRET), "masked": f"{a[:2]}{'*' * max(len(a) - 2, 3)}@{dom}"}


def check_code(kind, body, uid=None):
    """-> the user the code belongs to. Eight wrong codes in five minutes lock it for a while."""
    p = sec.verify(str(body.get("ticket", "")), SESSION_SECRET)
    if not p or p.get("kind") != "code:" + kind or (uid and p["uid"] != uid):
        raise HTTPException(400, "that code has expired; ask for a new one")
    key = f"code:{kind}:{p['uid']}"
    if limiter.blocked(key):
        raise HTTPException(429, "too many wrong codes; wait a few minutes")
    u = db.user_by_id(p["uid"])
    if not u or p["pw"] != pw_tag(u) or not hmac.compare_digest(p["h"], code_hash(kind, p["uid"], str(body.get("code", "")).strip())):
        limiter.failed(key)
        raise HTTPException(400, "that code is wrong or has expired")
    return u


@app.post("/api/login/code")
async def login_code(request: Request):
    return session_for(check_code("login", await request.json()), request)


@app.post("/api/me/verify/start")
def verify_start(user=Depends(current_user)):
    return send_code(user, "verify")


@app.post("/api/me/verify/confirm")
async def verify_confirm(request: Request, user=Depends(current_user)):
    check_code("verify", await request.json(), user["id"])
    db.run("UPDATE users SET email_verified = 1 WHERE id = ?", (user["id"],))
    return {"ok": True}


@app.put("/api/me/two-factor")
async def two_factor(request: Request, user=Depends(current_user)):
    on = bool((await request.json()).get("on"))
    if on and not (user.get("email_verified") and mail.ready()):
        raise HTTPException(409, "confirm your email address first")     # proves codes reach them, so nobody locks themselves out
    db.set_prefs(user["id"], {**rb.prefs_of(user), "email_2fa": on})
    return {"on": on}


@app.get("/api/me/sessions")
def sessions(user=Depends(current_user)):
    rows = db.run("SELECT * FROM user_sessions WHERE user_id = ? AND epoch = ? AND revoked = 0 AND created > ? ORDER BY last_seen DESC LIMIT 30",
                  (user["id"], user.get("token_epoch", 0), int(db.now() - SESSION_HOURS * 3600)))
    return {"items": [{"id": r["id"], "agent": r["agent"], "last_seen": r["last_seen"], "current": r["id"] == user.get("_sid")} for r in rows]}


@app.delete("/api/me/sessions/{sid}")
def end_session(sid: str, user=Depends(current_user)):
    db.run("UPDATE user_sessions SET revoked = 1 WHERE id = ? AND user_id = ?", (sid, user["id"]))
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"email": user["email"], "name": user.get("name", ""), "username": rb.ensure_username(user),
            "bio": user.get("bio", ""), "email_verified": bool(user.get("email_verified")), "mail_ready": mail.ready(), "devices": my_devices(user["id"])}


@app.put("/api/me")
async def update_me(request: Request, user=Depends(current_user)):
    body = await request.json()
    fields = {}
    if "name" in body:
        fields["name"] = str(body.get("name", "")).strip()[:60]
    if "bio" in body:
        fields["bio"] = str(body.get("bio", "")).strip()[:240]
    if "username" in body:
        name = str(body.get("username", "")).strip().lstrip("@")
        if not rb.USERNAME_RE.match(name):
            raise HTTPException(400, "usernames are 3 to 20 letters, numbers or underscores")
        if db.username_taken(name, user["id"]):
            raise HTTPException(409, "that username is taken")
        fields["username"] = name
    db.update_profile(user["id"], **fields)
    return {"ok": True}


def pw_tag(u):
    """Ties a reset link to the current password, so using it once (or changing the password) kills it."""
    return hashlib.sha256((SESSION_SECRET + u["pw_hash"]).encode()).hexdigest()[:16]


@app.post("/api/password/forgot")
async def forgot(request: Request):
    """Always answers ok, so it cannot be used to find out who has an account."""
    body = await request.json()
    email, ip = str(body.get("email", "")).strip().lower(), client_ip(request)
    if limiter.blocked("forgot:" + ip):
        raise HTTPException(429, "too many requests; wait a few minutes")
    limiter.failed("forgot:" + ip)                    # counts every request: 8 per 5 minutes per address
    u = db.user_by_email(email) if EMAIL_RE.match(email) else None
    if u:
        token = sec.sign({"kind": "reset", "uid": u["id"], "tag": pw_tag(u), "exp": int(time.time() + 3600)}, SESSION_SECRET)
        try:
            mail.send(email, "Reset your FastBet password",
                      f"Use this link within one hour to choose a new password:\n\n{WEB_URL}/reset?token={token}\n\n"
                      "If you did not ask for this, ignore this email. Your password has not changed.")
        except Exception as e:                        # a mail outage must not reveal whether the account exists
            print("could not send reset email:", e, flush=True)
    return {"ok": True}


@app.post("/api/password/reset")
async def reset_password(request: Request):
    body = await request.json()
    pw = str(body.get("password", ""))
    if len(pw) < 8:
        raise HTTPException(400, "password must be at least 8 characters")
    p = sec.verify(str(body.get("token", "")), SESSION_SECRET)
    u = db.user_by_id(p["uid"]) if p and p.get("kind") == "reset" else None
    if not u or not secrets.compare_digest(p["tag"], pw_tag(u)):
        raise HTTPException(400, "this link has expired or was already used; ask for a new one")
    salt = sec.new_salt()
    db.set_password(u["id"], salt, sec.hash_secret(pw, salt))
    return session_for(db.user_by_id(u["id"]), request)


# ---- devices -----------------------------------------------------------------------------------------
@app.post("/api/devices/claim")
async def claim(request: Request, user=Depends(current_user)):
    body = await request.json()
    did, secret = str(body.get("device_id", "")).strip(), str(body.get("secret", "")).strip()
    name = str(body.get("name", "")).strip()[:60]
    keys = ["claim:" + user["id"], "claimip:" + client_ip(request), "claimbox:" + did.lower()[:40]]
    if any(limiter.blocked(k) for k in keys):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    d = db.device_any_case(did) if DEVICE_RE.match(did) else None
    if not d or not sec.check_secret(secret, d and d["secret_salt"], d and d["secret_hash"]):
        for k in keys:
            limiter.failed(k)
        raise HTTPException(400, "device id or pairing code is wrong")
    if d["owner_id"] and d["owner_id"] != user["id"]:
        raise HTTPException(409, "this device is registered to another account")
    did = d["id"]                                      # as we stored it: the box is given exactly this id
    db.set_owner(did, user["id"], name or d["name"] or did)
    return {"ok": True, "device_id": did, "devices": my_devices(user["id"])}


@app.delete("/api/devices/{device_id}")
def unclaim(d=Depends(owned_device)):
    db.set_owner(d["id"], None, d["name"])
    return {"ok": True}


def ask_box(d, command):
    if time.time() - d.get("last_seen", 0) > 60:
        raise HTTPException(409, "your FastBox is not online right now")
    if command not in (d.get("can") or "").split(","):
        raise HTTPException(409, "this FastBox runs older software that cannot do this yet")
    db.set_command(d["id"], command)
    return public_device(db.device(d["id"]))


@app.post("/api/devices/{device_id}/restart")
def restart_box(d=Depends(owned_device)):
    return ask_box(d, "restart")


@app.post("/api/devices/{device_id}/update")
def update_box(d=Depends(owned_device)):
    if not public_device(d)["update_available"]:
        raise HTTPException(409, "your FastBox already has the latest software")
    if d.get("live_until", 0) > time.time():
        raise HTTPException(409, "end your live stream first")
    return ask_box(d, "update")


# ---- RunPod --------------------------------------------------------------------------------------------
class PodGone(Exception):
    pass


def runpod(method, path, body=None):
    if not RUNPOD_KEY:
        raise HTTPException(500, "RUNPOD_API_KEY is not set")
    r = requests.request(method, RUNPOD_API + path, json=body, timeout=20,
                         headers={"Authorization": f"Bearer {RUNPOD_KEY}"})
    if r.status_code == 404:
        raise PodGone(path)
    if not r.ok:
        raise HTTPException(502, f"RunPod {r.status_code}: {r.text[:200]}")
    return r.json() if r.content else {}


def worker_env(did):
    """Everything a pod is told. No RunPod key: it asks this API to stop it (/api/device/done)."""
    return {"WORKER_TOKEN": worker_token_for(did), "VIEW_SECRET": VIEW_SECRET, "DEVICE_ID": did,
            "PORT": WORKER_PORT, "RESULTS_URL": f"{PUBLIC_URL}/api/device/results",
            "DONE_URL": f"{PUBLIC_URL}/api/device/done"}


def create_pod(did):
    if not POD_IMAGE:
        raise HTTPException(500, "POD_IMAGE is not set")
    if db.count_pods() >= MAX_PODS:
        raise HTTPException(429, f"pod limit reached ({MAX_PODS})")
    env = {**worker_env(did), **WORKER_ENV}
    body = {"name": f"matchboard-{did[:24]}", "imageName": POD_IMAGE, "gpuTypeIds": [GPU_TYPE],
            "gpuTypePriority": "custom", "gpuCount": 1, "cloudType": CLOUD_TYPE, "containerDiskInGb": 30,
            "volumeInGb": 0, "ports": [f"{WORKER_PORT}/http"], "env": env}
    if DATA_CENTER_IDS:
        body["dataCenterIds"] = DATA_CENTER_IDS
    if E("REGISTRY_AUTH_ID"):                      # id of the registry login saved in RunPod, for a private image
        body["containerRegistryAuthId"] = E("REGISTRY_AUTH_ID")
    try:
        pod = runpod("POST", "/pods", body)
    except HTTPException as e:
        if any(w in str(e.detail).lower() for w in ("no instances", "unavailable", "not available", "capacity")):
            raise HTTPException(503, f"no {GPU_TYPE} free right now; retrying")
        raise
    db.set_pod(did, pod["id"])
    return pod["id"]


# ---- a worker on a laptop instead of a RunPod pod (demo: LAPTOP_WORKER_DEVICES) ------------------------------------
_laptop = {}             # box id -> {"url", "seen"}: where this box's laptop worker answers (refreshed every ~20 s)
_laptop_restart = set()  # boxes whose stream ended: the laptop should start a fresh worker, like a fresh pod


def laptop_url_ok(url):
    """Only an https address on an allowed host (the tunnel), nothing else: the API will call this address."""
    try:
        p = urllib.parse.urlparse(str(url or ""))
        host = (p.hostname or "").lower()
    except ValueError:
        return None
    named = any(host == h or host.endswith("." + h) for h in LAPTOP_HOSTS)
    scheme_ok = p.scheme == "https" or (p.scheme == "http" and host in ("127.0.0.1", "localhost") and named)
    if not (named and scheme_ok) or p.username or p.path.strip("/") or p.query:
        return None
    return f"{p.scheme}://{p.netloc}"


def laptop_url(did):
    e = _laptop.get(did)
    return e["url"] if e and time.time() - e["seen"] < LAPTOP_TTL else None


def worker_base(d):
    if d["id"] in LAPTOP_DEVICES:
        return laptop_url(d["id"])
    if LOCAL_PODS:
        return localpods.base(d["id"])
    if LOCAL_WORKER_URL:
        return LOCAL_WORKER_URL
    return f"https://{d['pod_id']}-{WORKER_PORT}.proxy.runpod.net" if d.get("pod_id") else None


def health_of(base):
    try:
        return "ready" if requests.get(base + "/health", timeout=4).json().get("ready") else "starting"
    except Exception:
        return "starting"


def pod_status(d, start=False):
    """-> none | stopped | starting | ready.  start=True: create or start the pod (the Pi asks for this)."""
    if d["id"] in LAPTOP_DEVICES:                      # the laptop is the pod: nothing to create, just wait for it
        base = laptop_url(d["id"])
        return health_of(base) if base else ("starting" if start else "none")
    if LOCAL_PODS:
        if not localpods.alive(d["id"]):
            if not start:
                return "none"
            localpods.start(d["id"], worker_env(d["id"]))
            return "starting"
        return health_of(localpods.base(d["id"]))
    if LOCAL_WORKER_URL:
        return health_of(LOCAL_WORKER_URL)
    pod_id = d.get("pod_id")
    info = None
    if pod_id:
        try:
            info = runpod("GET", f"/pods/{pod_id}")
        except PodGone:
            db.set_pod(d["id"], None)
            pod_id = d["pod_id"] = None
    if not pod_id:
        if not start:
            return "none"
        d["pod_id"] = create_pod(d["id"])
        return "starting"
    if info.get("desiredStatus") != "RUNNING":
        if not start:
            return "stopped"
        try:
            runpod("POST", f"/pods/{pod_id}/start")
        except HTTPException as e:
            # the machine's GPU was taken while the pod was stopped: replace the pod (new id, new URL)
            if "gpu" in str(e.detail).lower() or "not enough" in str(e.detail).lower():
                try:
                    runpod("DELETE", f"/pods/{pod_id}")
                except (HTTPException, PodGone):
                    pass
                db.set_pod(d["id"], None)
                d["pod_id"] = create_pod(d["id"])
            else:
                raise
        return "starting"
    return health_of(worker_base(d))


@app.get("/api/devices/{device_id}/session")
def live_session(d=Depends(owned_device)):
    """Where the browser reads this device's live data (URLs carry a 30-minute view pass)."""
    status = pod_status(d)
    out = {"device_id": d["id"], "name": d["name"], "status": status, **{k: v for k, v in public_device(d).items()
           if k in ("online", "signal", "live")}}
    if status == "ready":
        exp = int(time.time() + VIEW_MINUTES * 60)
        vt = sec.sign({"kind": "view", "dev": d["id"], "exp": exp}, VIEW_SECRET)
        base, q = worker_base(d), f"?vt={vt}"
        out.update(view_expires=exp, state_url=f"{base}/state{q}", summary_url=f"{base}/summary{q}",
                   stream_url=f"{base}/stream.mjpg{q}")
    return out


@app.post("/api/devices/{device_id}/golive")
def golive(body: dict = Body(default=None), d=Depends(owned_device)):
    """Go Live on the website: allow a pod for LIVE_HOURS and start it now, so it is warm when the box streams.
    Optional body: {"game", "visibility"} as chosen in the Go Live pop-up."""
    was_live = d.get("live_until", 0) > time.time()
    if body and not was_live:
        p = rb.prefs_of(db.user_by_id(d["owner_id"]))
        if body.get("game") in rb.GAMES:
            p["stream_game"] = body["game"]
        if body.get("visibility") in ("public", "invite"):
            p["visibility"] = body["visibility"]
        db.set_prefs(d["owner_id"], p)
    db.set_live(d["id"], int(time.time() + LIVE_HOURS * 3600))
    if not was_live:
        db.set_live_since(d["id"], int(time.time()))
        rs.begin_stream(db.device_with_owner(d["id"]))
        rb.notify_went_live(db.device_with_owner(d["id"]))
    return {"status": pod_status(d, start=True), "live_hours": LIVE_HOURS}


def halt_pod(d):
    """Stop (not delete) this device's pod. The pod's memory is gone after this, so save the summary first."""
    db.set_live(d["id"], 0)
    if d["id"] in LAPTOP_DEVICES:
        _laptop.pop(d["id"], None)
        _laptop_restart.add(d["id"])                    # the laptop swaps in a fresh worker for the next Go Live
        return "stopped"
    if LOCAL_PODS:
        localpods.stop(d["id"])
        return "stopped"
    if LOCAL_WORKER_URL or not d.get("pod_id"):
        return "nothing to stop"
    try:
        runpod("POST", f"/pods/{d['pod_id']}/stop")
    except PodGone:
        db.set_pod(d["id"], None)
    return "stopping"


@app.post("/api/devices/{device_id}/stop")
def stop(d=Depends(owned_device)):
    """End stream: the worker saves the match summary (its memory is lost when the pod stops), then the pod stops."""
    saved = False
    if pod_status(d) == "ready":                       # a pod still starting has no match to save
        try:
            r = requests.post(worker_base(d) + "/finish", timeout=45, headers={"X-Worker-Token": worker_token_for(d["id"])})
            saved = bool(r.ok and r.json().get("saved"))
        except Exception as e:
            print("worker did not confirm saving:", e, flush=True)
    summary = rs.end_stream(d["id"])
    status = halt_pod(d)
    rb.void_open_bets(d["id"])                          # bets the results did not decide are refunded
    return {"status": status, "saved": saved, "summary": summary}


@app.get("/api/devices/{device_id}/matches")
def device_matches(d=Depends(owned_device)):
    return db.matches_of(d["id"], d["owner_id"])


@app.get("/api/matches/{match_id}")
def get_match(match_id: str, user=Depends(current_user)):
    m = db.match(match_id) if re.fullmatch(r"[0-9a-f]{32}", match_id) else None
    if not m or m["owner_id"] != user["id"]:
        raise HTTPException(404, "not found")
    return {"id": m["id"], "device_id": m["device_id"], "created": m["created"], **m["summary"]}


# ---- the Pi and the pod ----------------------------------------------------------------------------------
@app.get("/api/device/endpoint")
def device_endpoint(d=Depends(device_auth)):
    """The Pi calls this once it sees a picture, and polls until status == ready."""
    if not d["owner_id"]:
        return {"status": "unregistered", "detail": "register this device on the website first"}
    if d.get("live_until", 0) <= time.time():
        return {"status": "idle", "detail": "press Go Live on the website to start"}   # no GPU spend until then
    status = pod_status(d, start=True)
    if status != "ready":
        return {"status": status}
    ws = worker_base(d).replace("https://", "wss://").replace("http://", "ws://")
    return {"status": "ready", "ws_url": f"{ws}/ingest", "worker_token": worker_token_for(d["id"])}


@app.get("/api/device/laptop-worker")
def laptop_worker_env(d=Depends(device_auth)):
    """A laptop playing the pod asks how to start its worker (same settings a RunPod pod gets, no RunPod key)."""
    if d["id"] not in LAPTOP_DEVICES:
        raise HTTPException(403, "this API does not use a laptop worker for this box: set LAPTOP_WORKER_DEVICES="
                                 + d["id"] + " on the API's host")
    if not PUBLIC_URL:
        raise HTTPException(500, "PUBLIC_URL is not set on the API")
    return {"env": worker_env(d["id"]), "ttl": LAPTOP_TTL}


@app.post("/api/device/laptop-worker")
async def laptop_worker_register(request: Request, d=Depends(device_auth)):
    """The laptop says where its worker answers. Repeat every ~20 s. restart=true: the stream ended, start a new worker."""
    if d["id"] not in LAPTOP_DEVICES:
        raise HTTPException(403, "this API does not use a laptop worker for this box")
    if d["id"] in _laptop_restart:
        _laptop_restart.discard(d["id"])
        return {"ok": True, "restart": True}
    body = await request.json()
    url = laptop_url_ok(body.get("url"))
    if not url:
        raise HTTPException(400, "worker address must be https on an allowed host (LAPTOP_WORKER_HOSTS), no path")
    _laptop[d["id"]] = {"url": url, "seen": time.time()}
    return {"ok": True, "restart": False}


@app.post("/api/device/heartbeat")
async def heartbeat(request: Request, d=Depends(device_auth)):
    """The box reports in every ~20 s: it is online, and whether it sees a picture. Drives the set-up page."""
    raw = await request.body()
    body = json.loads(raw) if raw else {}
    # version, can and note come from newer boxes only; older ones are never sent a command
    can = [x for x in body["can"] if x in ("restart", "update")] if isinstance(body.get("can"), list) else None
    db.box_says(d["id"], bool(body["signal"]) if "signal" in body else (None if "version" in body else False),
                str(body["version"])[:20] if "version" in body else None, None if can is None else ",".join(can),
                str(body["note"])[:200] if "note" in body else None)
    command = db.take_command(d["id"], COMMAND_TTL) if can else ""
    if rs.should_auto_start(d):                         # d is the box as it was before this heartbeat
        try:
            golive(None, d)
            d = db.device(d["id"])
        except Exception as e:                          # the box must always get its answer
            print("auto-start failed:", type(e).__name__, flush=True)
    return {"ok": True, "registered": bool(d["owner_id"]), "live": d.get("live_until", 0) > time.time(), **({"command": command} if command else {})}


@app.get("/api/device/release")
def device_release(d=Depends(device_auth)):
    """The newest signed software. The box checks the signature itself and trusts nothing else this server says about it."""
    if not RELEASE:
        raise HTTPException(404, "no release yet")
    return RELEASE


@app.post("/api/device/results")
async def device_results(request: Request, x_worker_token: str = Header("")):
    payload = await request.json()
    d = db.device(str(payload.get("device_id", "")))
    if not d or not worker_auth(x_worker_token, d["id"]):     # the token only works for its own device
        raise HTTPException(401, "bad worker token")
    saved = db.save_match(d["id"], d["owner_id"], payload)
    if payload.get("score"):                           # the final score decides the game's open bets
        rb.settle_device(d["id"], payload["score"], payload.get("events") or [], final=True, sp=payload.get("set_pieces"))
    return {"saved": saved}


@app.post("/api/device/done")
async def device_done(request: Request, x_worker_token: str = Header("")):
    """A pod asks to be stopped (full time or no stream). The RunPod key stays on this server."""
    payload = await request.json()
    d = db.device(str(payload.get("device_id", "")))
    if not d or not worker_auth(x_worker_token, d["id"]):
        raise HTTPException(401, "bad worker token")
    rs.end_stream(d["id"])
    status = halt_pod(d)
    rb.void_open_bets(d["id"])
    return {"status": status}


# ---- provisioning ------------------------------------------------------------------------------------------
@app.post("/api/admin/devices")
async def admin_new_device(request: Request, x_admin_token: str = Header("")):
    """Make a new device id + secret (print it on the box's card, put it in the Pi's config)."""
    if not ADMIN_TOKEN or not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "bad admin token")
    body = await request.json() if (await request.body()) else {}
    did = str(body.get("device_id") or "mb-" + secrets.token_hex(4))
    if not DEVICE_RE.match(did) or db.device(did):
        raise HTTPException(400, "bad or existing device id")
    secret = secrets.token_urlsafe(9)
    salt = sec.new_salt()
    db.create_device(did, salt, sec.hash_secret(secret, salt), str(body.get("name", ""))[:60])
    return {"device_id": did, "secret": secret}


# ---- betting, wallet, leaderboard, notifications, account settings (play coins only) ----------------------------
import types  # noqa: E402

rb.setup(app, types.SimpleNamespace(current_user=current_user, limiter=limiter, session_for=session_for, worker_base=worker_base,
                                    view_secret=VIEW_SECRET, session_secret=SESSION_SECRET, email_re=EMAIL_RE))

rs.setup(app, types.SimpleNamespace(current_user=current_user))
people.setup(app, types.SimpleNamespace(current_user=current_user, limiter=limiter, client_ip=client_ip))
import _routes_cash as rcash  # noqa: E402

rcash.setup(app, types.SimpleNamespace(current_user=current_user, limiter=limiter))      # real-money wallet (off unless CASH_ENABLED=1)
import _routes_admin as radmin  # noqa: E402

radmin.setup(app, types.SimpleNamespace(limiter=limiter))                                   # admin panel API (/api/admin/...)



# ---- local development: serve the website from the same process ---------------------------------------------
if E("SERVE_STATIC"):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "public"), html=True), name="site")
