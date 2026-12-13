#!/usr/bin/env bash
# RunPod entrypoint: install deps, start worker. No AI image model: the scoreboard is read with template OCR.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${SKIP_PIP_INSTALL:-0}" != "1" ]; then
  pip install -q -r gpu/requirements.txt
fi

# YOLO weights: use best.pt shipped with the code, or fetch from YOLO_URL
if [ ! -f best.pt ] && [ -n "${YOLO_URL:-}" ]; then
  python -c "import urllib.request,os; urllib.request.urlretrieve(os.environ['YOLO_URL'], 'best.pt')"
fi

exec uvicorn gpu.worker:app --host 0.0.0.0 --port "${PORT:-8000}"
