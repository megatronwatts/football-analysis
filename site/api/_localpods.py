"""Local stand-in for RunPod, for the laptop demo (LOCAL_PODS=1).

A "pod" is the real worker (gpu/worker.py) started as a subprocess on a free local port and stopped by
terminating it. Same lifecycle as RunPod: nothing -> starting -> ready -> stopped. Not used in production.
"""
import atexit
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = Path(os.environ.get("LOCAL_POD_LOG_DIR", ROOT / "demo" / ".state"))

# Light by default: no YOLO, CPU only. The scoreboard + minimap statistics do not need it.
DEFAULT_WORKER_ENV = {"YOLO_ENABLED": "0", "YOLO_DEVICE": "cpu", "ANNOTATED_STREAM": "1",
                      "IDLE_STOP_SECONDS": "120", "FULL_TIME_STOP_SECONDS": "30"}

_pods = {}   # device id -> (Popen, port)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def alive(did):
    p = _pods.get(did)
    return bool(p and p[0].poll() is None)


def base(did):
    p = _pods.get(did)
    return f"http://127.0.0.1:{p[1]}" if p and p[0].poll() is None else None


def start(did, env):
    """Start this device's worker. `env` holds the secrets the API gives a pod (never the RunPod key)."""
    if alive(did):
        return
    port = _free_port()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    full = dict(os.environ, **DEFAULT_WORKER_ENV)
    full.update(json.loads(os.environ.get("LOCAL_WORKER_ENV", "{}") or "{}"))
    full.update(env)
    log = open(LOG_DIR / f"pod-{did}.log", "ab")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "gpu.worker:app", "--host", "127.0.0.1",
                             "--port", str(port), "--log-level", "warning"],
                            cwd=ROOT, env=full, stdout=log, stderr=log)
    _pods[did] = (proc, port)


def stop(did):
    p = _pods.pop(did, None)
    if p and p[0].poll() is None:
        p[0].terminate()
        try:
            p[0].wait(timeout=10)
        except subprocess.TimeoutExpired:
            p[0].kill()


def stop_all():
    for did in list(_pods):
        stop(did)


atexit.register(stop_all)
