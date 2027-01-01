#!/usr/bin/python3
"""Runs before every start of the FastBox service and undoes an update that does not work. Updates never replace this file.

update.py keeps the old files in STATE/previous and leaves STATE/pending.json until the new version has reached the website.
  half copied (the power went)      -> the old files go back at once
  started TRIES times without that  -> the old files go back
Only the standard library and nothing from the other files, so a broken update cannot break this too. It always exits 0.
"""
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(os.environ.get("FASTBOX_HOME") or Path(__file__).resolve().parent)
STATE = Path(os.environ.get("FASTBOX_STATE", "/var/lib/fastbox"))
TRIES = 3


def save(path, data):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def put_back(why):
    """-> True when the previous version is in place again. Files the update added stay; the old version ignores them."""
    old = STATE / "previous"
    if not (old / "VERSION").exists():
        return False
    for f in sorted(old.iterdir()):
        tmp = HERE / (f.name + ".new")
        shutil.copy2(f, tmp)
        os.replace(tmp, HERE / f.name)
    save(STATE / "update_note.json", {"note": why})
    (STATE / "pending.json").unlink(missing_ok=True)
    os.sync() if hasattr(os, "sync") else None
    print("guard: went back to", (HERE / "VERSION").read_text().strip(), "-", why, flush=True)
    return True


def main():
    pending = STATE / "pending.json"
    if not pending.exists():
        return
    try:
        p = json.loads(pending.read_text())
    except ValueError:
        p = {}
    if p.get("state") != "installed":
        put_back("The update was interrupted. The box kept its old software.")
        return
    p["tries"] = int(p.get("tries", 0)) + 1
    if p["tries"] > TRIES:
        put_back(f"Version {p.get('version', '?')} did not start. The box went back to its old software.")
    else:
        save(pending, p)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                       # the box must start whatever happens here
        print("guard:", repr(e), flush=True)
    sys.exit(0)
