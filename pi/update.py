"""Software updates for the box. The owner presses the button on the website; the box then fetches the newest release itself.

A release is one JSON text with a version and the program files, signed on the maker's own computer
(site/tools/make_release.py). The box holds only the public half (SIGNERS, put there by setup.sh) and refuses anything that
is not signed with that key, is not newer than what it runs, names a file outside FILES, or does not compile. So nobody who
gets into the website can run their own code on people's boxes. guard.py undoes a version that does not start.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import guard

HERE, STATE = guard.HERE, guard.STATE
SIGNERS = Path(os.environ.get("FASTBOX_SIGNERS", "/etc/fastbox/release_signers"))
WHO, WHAT = "fastbox", "fastbox-release"                # names the signature is bound to
FILES = ("stream.py", "portal.py", "ble.py", "fastbox.py", "update.py", "VERSION")      # VERSION is written last
MAX_BYTES = 2_000_000


class Refused(Exception):
    """The message is shown to the owner on the website."""


def parse(v):
    return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d{1,4}(\.\d{1,4}){2}", str(v or "")) else None


def version():
    try:
        return (HERE / "VERSION").read_text().strip()
    except OSError:
        return "0.0.0"


def can():
    """What the website may offer for this box."""
    return ["restart"] + (["update"] if SIGNERS.exists() and shutil.which("ssh-keygen") else [])


def signed(payload, sig):
    with tempfile.TemporaryDirectory() as d:
        s = Path(d) / "release.sig"
        s.write_text(sig)
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(SIGNERS), "-I", WHO, "-n", WHAT, "-s", str(s)],
                           input=payload, capture_output=True, timeout=20)
        return r.returncode == 0


def fetch(api, ident):
    req = urllib.request.Request(api + "/api/device/release", headers={
        "User-Agent": "fastbox", "X-Device-Id": ident["device_id"], "X-Device-Secret": ident["device_secret"]})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise Refused("The update is too large.")
        return json.loads(raw)
    except (OSError, ValueError):
        raise Refused("The box could not download the update. Try again.") from None


def check(release):
    """-> (version, {name: bytes}) of a release that may be installed."""
    try:
        payload, sig = base64.b64decode(release["payload"], validate=True), str(release["sig"])
    except (KeyError, TypeError, ValueError):
        raise Refused("There is no update to install.") from None
    if not signed(payload, sig):                        # before anything in it is looked at
        raise Refused("The update is not signed by FastBet, so the box did not install it.")
    try:
        d = json.loads(payload)
        files = {str(k): str(v).encode() for k, v in d["files"].items()}
        new = parse(d["version"])
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Refused("The update is damaged.") from None
    if not new or new <= (parse(version()) or (0, 0, 0)):
        raise Refused("The box already has this version or a newer one.")
    if not set(files) <= set(FILES) or not {"fastbox.py", "stream.py", "VERSION"} <= set(files) or parse(files["VERSION"].decode().strip()) != new:
        raise Refused("The update is damaged.")
    for name, text in files.items():
        if name.endswith(".py"):
            try:
                compile(text, name, "exec")
            except (SyntaxError, ValueError):
                raise Refused("The update does not fit this box, so it was not installed.") from None
    return d["version"], files


def install(new, files):
    """Old files aside, new ones in. pending.json says what is going on at every moment the power could go."""
    old, pending = STATE / "previous", STATE / "pending.json"
    shutil.rmtree(old, ignore_errors=True)
    old.mkdir(parents=True)
    for name in FILES:
        if (HERE / name).exists():
            shutil.copy2(HERE / name, old / name)
    guard.save(pending, {"state": "copying", "version": new, "from": version(), "tries": 0})
    try:
        for name in FILES:
            if name not in files:
                continue
            tmp = HERE / (name + ".new")
            with open(tmp, "wb") as f:
                f.write(files[name])
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o755 if name == "fastbox.py" else 0o644)
            os.replace(tmp, HERE / name)
    except OSError:
        guard.put_back("The update could not be written. The box kept its old software.")
        raise Refused("The update could not be written. The box kept its old software.") from None
    guard.save(pending, {"state": "installed", "version": new, "from": (old / "VERSION").read_text().strip() if (old / "VERSION").exists() else "", "tries": 0})


def pending():
    return (STATE / "pending.json").exists()


def confirm():
    """The new version reached the website: keep it."""
    (STATE / "pending.json").unlink(missing_ok=True)
    (STATE / "update_note.json").unlink(missing_ok=True)


def note():
    """What the owner should know about the last update, "" when all is well."""
    try:
        return str(json.loads((STATE / "update_note.json").read_text())["note"])[:200]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
