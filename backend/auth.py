"""Device accounts (device id + password) and signed tokens. No external dependencies.

devices.json:  {"<device_id>": {"name": "...", "salt": hex, "hash": hex, "created": ts}}
Passwords are stored as PBKDF2-SHA256 hashes, never in clear.

Two kinds of signed token (HMAC-SHA256, "payload.signature", url-safe):
  session token - given to the website after login; the backend accepts it on /api/*.
  view token    - short-lived, lets the browser read one device's live data straight from its GPU pod
                  (the pod knows VIEW_SECRET and checks it), so video never flows through this server.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

DEVICES_FILE = Path(os.environ.get("DEVICES_FILE", Path(__file__).resolve().parent / "devices.json"))
_lock = threading.Lock()
ITERATIONS = 200_000


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---- devices -------------------------------------------------------------------------------------

def load_devices():
    try:
        return json.loads(DEVICES_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_devices(d):
    tmp = DEVICES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2))
    tmp.replace(DEVICES_FILE)


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()


def set_device(device_id, password=None, name=""):
    """Create a device or reset its password. Returns the (new) password."""
    password = password or secrets.token_urlsafe(9)
    salt = secrets.token_hex(16)
    with _lock:
        d = load_devices()
        prev = d.get(device_id, {})
        d[device_id] = {"name": name or prev.get("name", ""), "salt": salt, "hash": _hash(password, salt),
                        "created": prev.get("created", int(time.time()))}
        save_devices(d)
    return password


def remove_device(device_id):
    with _lock:
        d = load_devices()
        found = d.pop(device_id, None) is not None
        save_devices(d)
    return found


def check_password(device_id, password):
    dev = load_devices().get(device_id or "")
    if not dev or not password:
        # same work either way, so timing does not reveal which device ids exist
        _hash(password or "x", "00" * 16)
        return False
    return hmac.compare_digest(_hash(password, dev["salt"]), dev["hash"])


# ---- tokens --------------------------------------------------------------------------------------

def sign(payload: dict, secret: str) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token: str, secret: str):
    """-> payload dict, or None if the token is malformed, forged or expired."""
    try:
        body, sig = token.split(".")
        good = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, AttributeError):
        return None
    if payload.get("exp", 0) < time.time():
        return None
    return payload


class LoginLimiter:
    """At most `limit` failed logins per device id / client per `window` seconds."""

    def __init__(self, limit=8, window=300):
        self.limit, self.window, self.fails = limit, window, {}

    def blocked(self, key):
        now = time.time()
        recent = [t for t in self.fails.get(key, []) if now - t < self.window]
        self.fails[key] = recent
        return len(recent) >= self.limit

    def failed(self, key):
        self.fails.setdefault(key, []).append(time.time())
