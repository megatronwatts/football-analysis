"""Matchboard API (Vercel Python function; also runs locally with uvicorn).

Users:   POST /api/signup, /api/login -> session token;  GET /api/me
Devices: POST /api/devices/claim (device id + secret from the box), DELETE /api/devices/{id}
Live:    GET /api/devices/{id}/session -> short-lived URLs on that device's GPU pod; POST /api/devices/{id}/stop
History: GET /api/devices/{id}/matches, GET /api/matches/{id}
Pi:      GET /api/device/endpoint   (headers X-Device-Id, X-Device-Secret) -> starts the pod, returns ws URL
Pod:     POST /api/device/results   (header X-Worker-Token) -> stores the final match summary
Admin:   POST /api/admin/devices     (header X-Admin-Token) -> new device id + secret for a box

Env (Vercel -> Settings -> Environment Variables):
  DATABASE_URL     Supabase Postgres connection string (transaction pooler); unset = local SQLite
  SESSION_SECRET, VIEW_SECRET, WORKER_TOKEN, ADMIN_TOKEN   long random strings (see site/README.md)
  RUNPOD_API_KEY, POD_IMAGE, GPU_TYPE (default RTX 4090), CLOUD_TYPE, DATA_CENTER_IDS, MAX_PODS, WORKER_ENV
  PUBLIC_URL       this site's https URL (pods post results to PUBLIC_URL/api/device/results)
  LOCAL_WORKER_URL testing: no RunPod, every device uses this worker
  SESSION_HOURS    default 72
"""
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests  # noqa: E402
from fastapi import Depends, FastAPI, Header, HTTPException, Request  # noqa: E402

import _security as sec  # noqa: E402
import _store as db  # noqa: E402

E = os.environ.get
SESSION_SECRET = E("SESSION_SECRET", "")
VIEW_SECRET = E("VIEW_SECRET", "")
WORKER_TOKEN = E("WORKER_TOKEN", "")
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
PUBLIC_URL = E("PUBLIC_URL", "").rstrip("/")
SESSION_HOURS = float(E("SESSION_HOURS", "72"))
VIEW_MINUTES = 30
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")

if not (SESSION_SECRET and VIEW_SECRET and WORKER_TOKEN):
    raise RuntimeError("set SESSION_SECRET, VIEW_SECRET and WORKER_TOKEN (see site/README.md)")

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
    if not u:
        raise HTTPException(401, "please log in")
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


def session_for(user):
    exp = int(time.time() + SESSION_HOURS * 3600)
    return {"token": sec.sign({"kind": "session", "uid": user["id"], "exp": exp}, SESSION_SECRET),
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
    salt = sec.new_salt()
    uid = db.create_user(email, salt, sec.hash_secret(pw, salt))
    limiter.failed("signup:" + client_ip(request))   # counts sign-ups too: max 8 per 5 min per address
    return session_for(db.user_by_id(uid))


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
    return session_for(u)


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"email": user["email"], "devices": db.devices_of(user["id"])}


# ---- devices -----------------------------------------------------------------------------------------
@app.post("/api/devices/claim")
async def claim(request: Request, user=Depends(current_user)):
    body = await request.json()
    did, secret = str(body.get("device_id", "")).strip(), str(body.get("secret", "")).strip()
    name = str(body.get("name", "")).strip()[:60]
    key = "claim:" + user["id"]
    if limiter.blocked(key):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    d = db.device(did) if DEVICE_RE.match(did) else None
    if not d or not sec.check_secret(secret, d and d["secret_salt"], d and d["secret_hash"]):
        limiter.failed(key)
        raise HTTPException(400, "device id or pairing code is wrong")
    if d["owner_id"] and d["owner_id"] != user["id"]:
        raise HTTPException(409, "this device is registered to another account")
    db.set_owner(did, user["id"], name or d["name"] or did)
    return {"ok": True, "devices": db.devices_of(user["id"])}


@app.delete("/api/devices/{device_id}")
def unclaim(d=Depends(owned_device)):
    db.set_owner(d["id"], None, d["name"])
    return {"ok": True}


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


def create_pod(did):
    if not POD_IMAGE:
        raise HTTPException(500, "POD_IMAGE is not set")
    if db.count_pods() >= MAX_PODS:
        raise HTTPException(429, f"pod limit reached ({MAX_PODS})")
    env = {"WORKER_TOKEN": WORKER_TOKEN, "VIEW_SECRET": VIEW_SECRET, "DEVICE_ID": did,
           "RUNPOD_API_KEY": RUNPOD_KEY, "PORT": WORKER_PORT,
           "RESULTS_URL": f"{PUBLIC_URL}/api/device/results", **WORKER_ENV}
    body = {"name": f"matchboard-{did[:24]}", "imageName": POD_IMAGE, "gpuTypeIds": [GPU_TYPE],
            "gpuTypePriority": "custom", "gpuCount": 1, "cloudType": CLOUD_TYPE, "containerDiskInGb": 30,
            "volumeInGb": 0, "ports": [f"{WORKER_PORT}/http"], "env": env}
    if DATA_CENTER_IDS:
        body["dataCenterIds"] = DATA_CENTER_IDS
    try:
        pod = runpod("POST", "/pods", body)
    except HTTPException as e:
        if any(w in str(e.detail).lower() for w in ("no instances", "unavailable", "not available", "capacity")):
            raise HTTPException(503, f"no {GPU_TYPE} free right now; retrying")
        raise
    db.set_pod(did, pod["id"])
    return pod["id"]


def worker_base(d):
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
    out = {"device_id": d["id"], "name": d["name"], "status": status}
    if status == "ready":
        exp = int(time.time() + VIEW_MINUTES * 60)
        vt = sec.sign({"kind": "view", "dev": d["id"], "exp": exp}, VIEW_SECRET)
        base, q = worker_base(d), f"?vt={vt}"
        out.update(view_expires=exp, state_url=f"{base}/state{q}", summary_url=f"{base}/summary{q}",
                   stream_url=f"{base}/stream.mjpg{q}")
    return out


@app.post("/api/devices/{device_id}/stop")
def stop(d=Depends(owned_device)):
    if LOCAL_WORKER_URL or not d.get("pod_id"):
        return {"status": "nothing to stop"}
    runpod("POST", f"/pods/{d['pod_id']}/stop")
    return {"status": "stopping"}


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
    status = pod_status(d, start=True)
    if status != "ready":
        return {"status": status}
    ws = worker_base(d).replace("https://", "wss://").replace("http://", "ws://")
    return {"status": "ready", "ws_url": f"{ws}/ingest", "worker_token": WORKER_TOKEN}


@app.post("/api/device/results")
async def device_results(request: Request, x_worker_token: str = Header("")):
    if not secrets.compare_digest(x_worker_token, WORKER_TOKEN):
        raise HTTPException(401, "bad worker token")
    payload = await request.json()
    d = db.device(str(payload.get("device_id", "")))
    if not d:
        raise HTTPException(400, "unknown device")
    return {"saved": db.save_match(d["id"], d["owner_id"], payload)}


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


# ---- local development: serve the website from the same process ---------------------------------------------
if E("SERVE_STATIC"):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "public"), html=True), name="site")
