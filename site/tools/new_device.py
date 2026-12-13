"""Make a device id + secret for a new box (writes straight to the database the API uses).

    python site/tools/new_device.py                     # random id like mb-3f9a1c2e
    python site/tools/new_device.py --id pitch-01 --name "Test rig"

Uses DATABASE_URL if set (Supabase), otherwise site/local.db. Prints the secret once: put both values in the
Pi's pi/config.json (device_id, device_secret) and on the card in the box (the user types them to register it).
On the live site you can do the same with:  curl -X POST https://<site>/api/admin/devices -H "X-Admin-Token: ..."
"""
import argparse
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
import _security as sec  # noqa: E402
import _store as db  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--id")
ap.add_argument("--name", default="")
ap.add_argument("--secret", help="choose the secret yourself (testing only)")
a = ap.parse_args()
did = a.id or "mb-" + secrets.token_hex(4)
if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", did):
    raise SystemExit("device id: 3-40 letters, digits, - or _")
if db.device(did):
    raise SystemExit(f"{did} already exists")
secret = a.secret or secrets.token_urlsafe(9)
salt = sec.new_salt()
db.create_device(did, salt, sec.hash_secret(secret, salt), a.name)
print(f"device id:    {did}\npairing code: {secret}\n(shown once; stored hashed)")
