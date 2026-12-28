"""Run this on your laptop (any OS) while online. It downloads Raspberry Pi 5 (aarch64) wheels into pi/wheels/ so setup.sh does not have to
fetch them on the Pi:

    python pi/make_wheelhouse.py            # Raspberry Pi OS Trixie (Python 3.13)
    python pi/make_wheelhouse.py 3.11       # Bookworm
    # copy the whole pi/ folder to the Pi, then on the Pi:
    bash pi/setup.sh
"""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
subprocess.check_call([
    sys.executable, "-m", "pip", "download",
    "-r", str(here / "requirements.txt"),
    "-d", str(here / "wheels"),
    "--only-binary=:all:",
    "--platform", "manylinux2014_aarch64",
    "--platform", "manylinux_2_28_aarch64",
    "--python-version", sys.argv[1] if len(sys.argv) > 1 else "3.13",
    "--implementation", "cp",
])
print("wheelhouse ready:", here / "wheels")
