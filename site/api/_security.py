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


# ---- small authenticated encryption for secrets kept in the database (bank account numbers, TOTP seeds) -------------
def _keys(key):
    k = key.encode() if isinstance(key, str) else key
    return hashlib.sha256(b"enc|" + k).digest(), hashlib.sha256(b"mac|" + k).digest()


def _stream(enc, nonce, n):
    out, i = b"", 0
    while len(out) < n:
        out += hmac.new(enc, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        i += 1
    return out[:n]


def seal(plain, key):
    """Encrypt + authenticate a short string (HMAC-SHA256 keystream, random nonce, 128-bit tag). Standard library only;
    for production at scale keep the key in a secret manager and rotate it."""
    enc, mac = _keys(key)
    nonce = secrets.token_bytes(12)
    data = plain.encode()
    ct = bytes(a ^ b for a, b in zip(data, _stream(enc, nonce, len(data))))
    return "v1." + b64(nonce + ct + hmac.new(mac, nonce + ct, hashlib.sha256).digest()[:16])


def unseal(token, key):
    """-> the original string, or None if it was tampered with or the key is wrong."""
    try:
        enc, mac = _keys(key)
        raw = unb64(token.removeprefix("v1."))
        nonce, ct, tag = raw[:12], raw[12:-16], raw[-16:]
        if not hmac.compare_digest(tag, hmac.new(mac, nonce + ct, hashlib.sha256).digest()[:16]):
            return None
        return bytes(a ^ b for a, b in zip(ct, _stream(enc, nonce, len(ct)))).decode()
    except (ValueError, TypeError, AttributeError):
        return None


# ---- TOTP (RFC 6238, SHA-1, 6 digits, 30 s) for admin two-factor ------------------------------------------------------
def totp_new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp_code(secret_b32, at=None, step=30):
    import struct
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    counter = int((time.time() if at is None else at) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def totp_ok(secret_b32, code, window=1):
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return False
    now = time.time()
    return any(hmac.compare_digest(totp_code(secret_b32, now + d * 30), code) for d in range(-window, window + 1))
