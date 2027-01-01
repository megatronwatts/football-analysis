"""Sign a new version of the box software, which owners then install from Streamer Settings -> Manage Device.

    python site/tools/make_release.py keygen        once: makes your signing key (asks for a passphrase)
    python site/tools/make_release.py build         after changing pi/ and raising pi/VERSION: writes site/api/_release.json

The private key stays on this computer, outside the project (FASTBOX_RELEASE_KEY, default ~/.fastbox/release_key). Back it up
somewhere safe: boxes only ever accept updates signed with it. keygen also writes pi/release_signers, the public half, which
setup.sh puts on every box; commit that file. After `build`, commit _release.json and deploy the API.
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PI, OUT = Path(os.environ.get("FASTBOX_PI_DIR", ROOT / "pi")), Path(os.environ.get("FASTBOX_RELEASE_OUT", ROOT / "site" / "api" / "_release.json"))
KEY = Path(os.environ.get("FASTBOX_RELEASE_KEY", Path.home() / ".fastbox" / "release_key"))
os.environ.setdefault("FASTBOX_STATE", tempfile.gettempdir())
sys.path.insert(0, str(ROOT / "pi"))
import update  # noqa: E402


def keygen():
    if KEY.exists():
        sys.exit(f"{KEY} exists already. Boxes trust that key; making another one would lock them out of updates.")
    KEY.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ssh-keygen", "-t", "ed25519", "-C", "fastbox-release", "-f", str(KEY)], check=True)
    typ, key = Path(str(KEY) + ".pub").read_text().split()[:2]
    (PI / "release_signers").write_text(f'{update.WHO} namespaces="{update.WHAT}" {typ} {key}\n', newline="\n")
    print(f"\nPrivate key: {KEY}  (back it up, never share it)\nPublic half: {PI / 'release_signers'}  (commit this one)")


def build():
    files = {n: (PI / n).read_text(encoding="utf-8").replace("\r\n", "\n") for n in update.FILES}
    version = files["VERSION"].strip()
    if not update.parse(version):
        sys.exit("pi/VERSION must look like 1.2.0")
    if OUT.exists() and update.parse(json.loads(OUT.read_text())["version"]) >= update.parse(version):
        sys.exit(f"{version} is not newer than the last release; raise pi/VERSION first")
    for n, text in files.items():
        if n.endswith(".py"):
            compile(text, n, "exec")
    payload = json.dumps({"version": version, "files": files}).encode()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "release"
        p.write_bytes(payload)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(KEY), "-n", update.WHAT, str(p)], check=True)
        sig = Path(str(p) + ".sig").read_text()
    OUT.write_text(json.dumps({"version": version, "payload": base64.b64encode(payload).decode(), "sig": sig}), newline="\n")
    print(f"release {version} written to {OUT}. Commit it and deploy the API.")


if __name__ == "__main__":
    {"keygen": keygen, "build": build}.get(sys.argv[1] if len(sys.argv) == 2 else "", lambda: sys.exit(__doc__))()
