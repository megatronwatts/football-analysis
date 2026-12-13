"""API server (runs on the laptop for now, behind a tunnel; later any small always-on host).

Devices (Pi / streaming laptop) and viewers (the Vercel website) only know this server.
  * a device logs in with its device id + password and asks where to stream; this server creates/starts that
    device's RunPod GPU pod and returns the pod's ingest URL;
  * a viewer logs in on the website with the same device id + password and gets a session token, then
    short-lived "view tokens" that let the browser read the live data, video and events straight from the pod
    (video never flows through this server or the laptop's upload);
  * pods post the match summary here before they stop; viewers list past matches.

Accounts:  python -m backend.devices add <device_id>       (see backend/devices.py)
Run:       uvicorn backend.app:app --host 0.0.0.0 --port 8080

Env:
  RUNPOD_API_KEY     RunPod API key (stays here and in the pod; never on the device or the website)
  POD_IMAGE          Docker image of the GPU worker (built from the Dockerfile, pushed to a registry)
  GPU_TYPE           default "NVIDIA GeForce RTX 4090"
  CLOUD_TYPE         "SECURE" (default) or "COMMUNITY"
  DATA_CENTER_IDS    optional, comma-separated
  WORKER_ENV         optional JSON of extra pod env, e.g. {"YOLO_ENABLED":"1"}
  MAX_PODS           safety cap on pods at once (default 3)
  PUBLIC_URL         this server's public https URL (pods post summaries to PUBLIC_URL/api/results)
  LOCAL_WORKER_URL   testing: skip RunPod, every device uses this worker (e.g. http://localhost:8000)
  ALLOWED_ORIGINS    comma-separated website origins for CORS (default *)
  SESSION_HOURS      website login lifetime (default 12)
Secrets (SESSION_SECRET, VIEW_SECRET, WORKER_TOKEN) are generated once into backend/secrets.json unless set.
"""
import json
import os
import re
import secrets
import time
from pathlib import Path

import requests
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from backend import auth

HERE = Path(__file__).resolve().parent
RUNPOD_API = "https://rest.runpod.io/v1"
API_KEY = os.environ.get("RUNPOD_API_KEY", "")
POD_IMAGE = os.environ.get("POD_IMAGE", "")
GPU_TYPE = os.environ.get("GPU_TYPE", "NVIDIA GeForce RTX 4090")
CLOUD_TYPE = os.environ.get("CLOUD_TYPE", "SECURE")
DATA_CENTER_IDS = [d for d in os.environ.get("DATA_CENTER_IDS", "").split(",") if d]
WORKER_ENV = json.loads(os.environ.get("WORKER_ENV", "{}") or "{}")
WORKER_PORT = os.environ.get("WORKER_PORT", "8000")
MAX_PODS = int(os.environ.get("MAX_PODS", "3"))
LOCAL_WORKER_URL = os.environ.get("LOCAL_WORKER_URL", "").rstrip("/")
SESSIONS_FILE = Path(os.environ.get("SESSIONS_FILE", HERE / "pods.json"))
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", HERE / "results"))
SESSION_HOURS = float(os.environ.get("SESSION_HOURS", "12"))
VIEW_MINUTES = 30


def _secrets():
    f = HERE / "secrets.json"
    try:
        s = json.loads(f.read_text())
    except (OSError, ValueError):
        s = {}
    changed = False
    for k in ("SESSION_SECRET", "VIEW_SECRET", "WORKER_TOKEN"):
        if os.environ.get(k):
            s[k] = os.environ[k]
        elif not s.get(k):
            s[k] = secrets.token_urlsafe(32)
            changed = True
    if changed:
        f.write_text(json.dumps(s, indent=2))
    return s


SECRETS = _secrets()
SESSION_SECRET, VIEW_SECRET, WORKER_TOKEN = SECRETS["SESSION_SECRET"], SECRETS["VIEW_SECRET"], SECRETS["WORKER_TOKEN"]

app = FastAPI(title="Football live API")
origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
limiter = auth.LoginLimiter()


# ---- RunPod -------------------------------------------------------------------------------------

class PodGone(Exception):
    pass


def runpod(method, path, body=None):
    if not API_KEY:
        raise HTTPException(500, "RUNPOD_API_KEY is not set on the API server")
    r = requests.request(method, RUNPOD_API + path, json=body, headers={"Authorization": f"Bearer {API_KEY}"}, timeout=30)
    if r.status_code == 404:
        raise PodGone(path)
    if not r.ok:
        raise HTTPException(502, f"RunPod {r.status_code}: {r.text[:300]}")
    return r.json() if r.content else {}


def load_pods():
    try:
        return json.loads(SESSIONS_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_pods(p):
    SESSIONS_FILE.write_text(json.dumps(p, indent=2))


def create_pod(device):
    if not POD_IMAGE:
        raise HTTPException(500, "POD_IMAGE is not set on the API server")
    if len(load_pods()) >= MAX_PODS:
        raise HTTPException(429, f"pod limit reached ({MAX_PODS})")
    env = {"WORKER_TOKEN": WORKER_TOKEN, "VIEW_SECRET": VIEW_SECRET, "DEVICE_ID": device,
           "RUNPOD_API_KEY": API_KEY, "PORT": WORKER_PORT,
           "RESULTS_URL": os.environ.get("PUBLIC_URL", "").rstrip("/") + "/api/results", **WORKER_ENV}
    body = {"name": f"football-{device[:20]}", "imageName": POD_IMAGE, "gpuTypeIds": [GPU_TYPE],
            "gpuTypePriority": "custom", "gpuCount": 1, "cloudType": CLOUD_TYPE, "containerDiskInGb": 30,
            "volumeInGb": 0, "ports": [f"{WORKER_PORT}/http"], "env": env}
    if DATA_CENTER_IDS:
        body["dataCenterIds"] = DATA_CENTER_IDS
    try:
        pod = runpod("POST", "/pods", body)
    except HTTPException as e:
        if any(w in str(e.detail).lower() for w in ("no instances", "unavailable", "not available", "capacity")):
            raise HTTPException(503, f"no {GPU_TYPE} available right now; retry")
        raise
    return pod["id"]


def pod_for(device, create=True):
    pods = load_pods()
    pod_id = pods.get(device)
    if pod_id:
        try:
            runpod("GET", f"/pods/{pod_id}")
            return pod_id
        except PodGone:
            pods.pop(device)
            save_pods(pods)
    if not create:
        return None
    pod_id = create_pod(device)
    pods[device] = pod_id
    save_pods(pods)
    return pod_id


def worker_base(device):
    """Public base URL of this device's worker, or None if it has none yet."""
    if LOCAL_WORKER_URL:
        return LOCAL_WORKER_URL
    pod_id = load_pods().get(device)
    return f"https://{pod_id}-{WORKER_PORT}.proxy.runpod.net" if pod_id else None


_status_cache = {}


def worker_status(device, start=False):
    """-> 'none' | 'stopped' | 'starting' | 'ready'.  start=True creates/starts the pod (device calls only)."""
    key = (device, start)
    hit = _status_cache.get(key)
    if hit and time.time() - hit[0] < 3:
        return hit[1]
    if LOCAL_WORKER_URL:
        status = _health(LOCAL_WORKER_URL)
    else:
        pod_id = pod_for(device, create=start)
        if not pod_id:
            status = "none"
        elif runpod("GET", f"/pods/{pod_id}").get("desiredStatus") != "RUNNING":
            if start:
                runpod("POST", f"/pods/{pod_id}/start")
                status = "starting"
            else:
                status = "stopped"
        else:
            status = _health(worker_base(device))
    _status_cache[key] = (time.time(), status)
    return status


def _health(base):
    try:
        h = requests.get(base + "/health", timeout=5).json()
        return "ready" if h.get("ready") else "starting"
    except Exception:
        return "starting"


# ---- auth helpers -------------------------------------------------------------------------------

def device_from_session(authorization: str = Header("")):
    token = authorization.removeprefix("Bearer ").strip()
    p = auth.verify(token, SESSION_SECRET)
    if not p or p.get("kind") != "session" or p.get("dev") not in auth.load_devices():
        raise HTTPException(401, "please log in again")
    return p["dev"]


def device_from_headers(x_device_id: str = Header(""), x_device_password: str = Header("")):
    if limiter.blocked("dev:" + x_device_id):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    if not auth.check_password(x_device_id, x_device_password):
        limiter.failed("dev:" + x_device_id)
        raise HTTPException(401, "bad device id or password")
    return x_device_id


# ---- API: website -------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"ok": True, "mode": "local-worker" if LOCAL_WORKER_URL else "runpod"}


@app.post("/api/login")
async def login(request: Request):
    body = await request.json()
    dev, pw = str(body.get("device_id", "")).strip(), str(body.get("password", ""))
    client = request.client.host if request.client else "?"
    if limiter.blocked("dev:" + dev) or limiter.blocked("ip:" + client):
        raise HTTPException(429, "too many failed attempts; wait a few minutes")
    if not auth.check_password(dev, pw):
        limiter.failed("dev:" + dev)
        limiter.failed("ip:" + client)
        raise HTTPException(401, "wrong device id or password")
    exp = int(time.time() + SESSION_HOURS * 3600)
    return {"token": auth.sign({"kind": "session", "dev": dev, "exp": exp}, SESSION_SECRET),
            "device_id": dev, "name": auth.load_devices()[dev].get("name", ""), "expires": exp}


@app.get("/api/session")
def session(device: str = Depends(device_from_session)):
    """Where the browser reads this device's live data. URLs carry a view token valid for VIEW_MINUTES;
    the website calls this again before it runs out."""
    status = worker_status(device)
    out = {"device_id": device, "status": status}
    if status == "ready":
        exp = int(time.time() + VIEW_MINUTES * 60)
        vt = auth.sign({"kind": "view", "dev": device, "exp": exp}, VIEW_SECRET)
        base = worker_base(device)
        q = f"?vt={vt}"
        out.update(view_expires=exp, state_url=f"{base}/state{q}", summary_url=f"{base}/summary{q}",
                   stream_url=f"{base}/stream.mjpg{q}",
                   events_ws=base.replace("https://", "wss://").replace("http://", "ws://") + f"/events{q}")
    return out


@app.get("/api/matches")
def matches(device: str = Depends(device_from_session)):
    d = RESULTS_DIR / device
    out = []
    for f in sorted(d.glob("*.json"), reverse=True)[:100] if d.exists() else []:
        try:
            m = json.loads(f.read_text())
        except ValueError:
            continue
        out.append({"id": f.stem, "saved": int(f.stem.split("-")[0]), "score": m.get("score"),
                    "minute": m.get("minute")})
    return out


@app.get("/api/matches/{match_id}")
def match(match_id: str, device: str = Depends(device_from_session)):
    if not re.fullmatch(r"[0-9]+(-[0-9]+)?", match_id):
        raise HTTPException(404, "not found")
    f = RESULTS_DIR / device / f"{match_id}.json"
    if not f.exists():
        raise HTTPException(404, "not found")
    return json.loads(f.read_text())


@app.post("/api/stop")
def stop(device: str = Depends(device_from_session)):
    """Stop this device's GPU now (it also stops itself when the stream ends)."""
    if LOCAL_WORKER_URL:
        return {"status": "local worker: nothing to stop"}
    pod_id = load_pods().get(device)
    if not pod_id:
        raise HTTPException(404, "no GPU for this device")
    runpod("POST", f"/pods/{pod_id}/stop")
    _status_cache.clear()
    return {"status": "stopping"}


# ---- API: devices and pods ----------------------------------------------------------------------

@app.get("/api/endpoint")
def endpoint(device: str = Depends(device_from_headers)):
    """The device calls this once it has a video signal; polls until status == 'ready', then streams to ws_url."""
    status = worker_status(device, start=True)
    if status != "ready":
        return {"status": status}
    base = worker_base(device)
    ws = base.replace("https://", "wss://").replace("http://", "ws://")
    return {"status": "ready", "ws_url": f"{ws}/ingest", "worker_token": WORKER_TOKEN}


@app.post("/api/results")
async def results(request: Request, x_worker_token: str = Header("")):
    """A pod posts its match summary here just before it stops."""
    if x_worker_token != WORKER_TOKEN:
        raise HTTPException(401, "bad worker token")
    payload = await request.json()
    dev = str(payload.get("device_id", "unknown"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", dev):
        raise HTTPException(400, "bad device id")
    d = RESULTS_DIR / dev
    d.mkdir(parents=True, exist_ok=True)
    name = f"{int(time.time())}-{secrets.randbelow(10**6)}"
    (d / f"{name}.json").write_text(json.dumps(payload, indent=2))
    return {"saved": name}
