"""Create an admin-panel account (admins are never created through a public page).

    python site/tools/new_admin.py --email you@example.com --name "Your Name" --role super

Roles: super (everything), finance (withdrawals, deposits, bets, refunds), compliance (flags, KYC, limits, suspensions),
support (read-mostly: users, streams, devices, disputes).
The password is typed at a hidden prompt (or read from the ADMIN_PASSWORD environment variable for scripts): it is never an
argument, never printed and never written anywhere but as a salted PBKDF2 hash. The authenticator (2FA) is set up on the
first sign-in at /admin/login, where the 6-digit code and 8 one-time backup codes are shown.
Uses DATABASE_URL if set (Supabase), otherwise site/local.db.
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
import _routes_admin as radmin  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--email", required=True)
ap.add_argument("--name", default="")
ap.add_argument("--role", default="support", choices=radmin.ROLES)
a = ap.parse_args()
pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass(f"Password for {a.email} (at least {radmin.MIN_PASSWORD} characters): ")
if not os.environ.get("ADMIN_PASSWORD") and getpass.getpass("Again: ") != pw:
    raise SystemExit("The two passwords differ.")
try:
    radmin.create_admin(a.email, a.name or a.email.split("@")[0], a.role, pw)
except ValueError as e:
    raise SystemExit(str(e))
print(f"Admin {a.email} ({a.role}) created. Sign in at /admin/login; the authenticator is set up on first sign-in.")
