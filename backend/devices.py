"""Manage device accounts (each Pi / streaming laptop has a device id + password).

    python -m backend.devices add pitch-01 --name "Living room PS5"   # prints a generated password
    python -m backend.devices add pitch-02 --password "my own pass"
    python -m backend.devices reset pitch-01                          # new password
    python -m backend.devices list
    python -m backend.devices remove pitch-01

The same id + password goes in the device's pi/config.json and is what viewers type on the website.
"""
import argparse
import re
import time

from backend import auth


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("device_id")
    a.add_argument("--name", default="")
    a.add_argument("--password")
    r = sub.add_parser("reset")
    r.add_argument("device_id")
    r.add_argument("--password")
    sub.add_parser("list")
    d = sub.add_parser("remove")
    d.add_argument("device_id")
    args = ap.parse_args()

    if args.cmd in ("add", "reset"):
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", args.device_id):
            raise SystemExit("device id: 3-40 letters, digits, - or _")
        exists = args.device_id in auth.load_devices()
        if args.cmd == "add" and exists:
            raise SystemExit(f"{args.device_id} exists; use reset to change its password")
        if args.cmd == "reset" and not exists:
            raise SystemExit(f"no device {args.device_id}")
        if args.password and len(args.password) < 8:
            raise SystemExit("password: at least 8 characters")
        pw = auth.set_device(args.device_id, args.password, getattr(args, "name", ""))
        print(f"device id: {args.device_id}\npassword:  {pw}\n(stored hashed in {auth.DEVICES_FILE}; this is the only time it is shown)")
    elif args.cmd == "list":
        for k, v in auth.load_devices().items():
            print(f"{k:20s} {v.get('name', ''):30s} created {time.strftime('%Y-%m-%d', time.localtime(v['created']))}")
    elif args.cmd == "remove":
        print("removed" if auth.remove_device(args.device_id) else "not found")


if __name__ == "__main__":
    main()
