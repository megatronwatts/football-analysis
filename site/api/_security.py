"""Password hashing and signed tokens (no external dependencies)."""
import base64
import hashlib
import hmac
import json
import secrets
import time

ITERATIONS = 200_000


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def new_salt():
    return secrets.token_hex(16)


def hash_secret(secret, salt):
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), bytes.fromhex(salt), ITERATIONS).hex()


def check_secret(secret, salt, expected):
    if not salt or not expected:
        hash_secret(secret or "x", "00" * 16)          # same work either way (no timing hint)
        return False
    return hmac.compare_digest(hash_secret(secret, salt), expected)


def sign(payload, key):
    body = b64(json.dumps(payload, separators=(",", ":")).encode())
    return body + "." + b64(hmac.new(key.encode(), body.encode(), hashlib.sha256).digest())


def verify(token, key):
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, b64(hmac.new(key.encode(), body.encode(), hashlib.sha256).digest())):
            return None
        p = json.loads(unb64(body))
    except (ValueError, AttributeError):
        return None
    return p if p.get("exp", 0) > time.time() else None


class Limiter:
    """Failed-attempt limiter. In-memory, so on Vercel it is per instance: a speed bump, not a wall
    (the PBKDF2 cost per guess is the real brake)."""

    def __init__(self, limit=8, window=300):
        self.limit, self.window, self.fails = limit, window, {}

    def blocked(self, key):
        now = time.time()
        self.fails[key] = [t for t in self.fails.get(key, []) if now - t < self.window]
        return len(self.fails[key]) >= self.limit

    def failed(self, key):
        self.fails.setdefault(key, []).append(time.time())
