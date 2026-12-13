"""Run the whole thing on this machine: website + API (port 3000) and a local analysis worker (port 8000)
standing in for the RunPod pod. Secrets come from site/.env.local.json.

    python site/tools/run_local.py site      # website + API
    python site/tools/run_local.py worker    # analysis worker (CPU, no YOLO)
Then start the "Pi":  python pi/stream.py --config pi/config.site-test.json
"""
import json
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
env = dict(os.environ, **json.load(open(root / "site/.env.local.json")))
what = sys.argv[1] if len(sys.argv) > 1 else "site"
if what == "site":
    env.update(SERVE_STATIC="1", LOCAL_WORKER_URL="http://localhost:8000", PUBLIC_URL="http://localhost:3000")
    cmd = [sys.executable, "-m", "uvicorn", "index:app", "--app-dir", str(root / "site/api"), "--port", "3000",
           "--log-level", "warning"]
else:
    env.update(DEVICE_ID="pitch-01", YOLO_ENABLED="0", YOLO_DEVICE="cpu", IDLE_STOP_SECONDS="0",
               FULL_TIME_STOP_SECONDS="0", ANNOTATED_STREAM="1", RESULTS_URL="http://localhost:3000/api/device/results")
    cmd = [sys.executable, "-m", "uvicorn", "gpu.worker:app", "--port", "8000", "--log-level", "warning"]
sys.exit(subprocess.call(cmd, cwd=root, env=env))
