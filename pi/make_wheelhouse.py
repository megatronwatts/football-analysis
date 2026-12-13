"""Run this on your laptop (any OS) while online. It downloads Raspberry Pi 5 (aarch64, Python 3.11,
Raspberry Pi OS Bookworm) wheels into pi/wheels/ so the Pi can install fully offline:

    python pi/make_wheelhouse.py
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
    "--python-version", "3.11",
    "--implementation", "cp",
])
print("wheelhouse ready:", here / "wheels")
