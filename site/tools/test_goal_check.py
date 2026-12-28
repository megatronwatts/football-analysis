"""Checks for the Gemini goal re-check (gpu/goal_check.py):  python site/tools/test_goal_check.py

A fake Gemini server answers; then the real worker is started with the match clip as its picture and must
annotate the goals it detects. Needs demo/.venv packages (cv2, websockets) and input_videos/reference/live_220_520.mp4.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402

from gpu.goal_check import GoalChecker  # noqa: E402

ok = []


def check(name, cond):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


# ---- fake Gemini -------------------------------------------------------------------------------------------
CALLS, ANSWER = [], {"goal": True, "team": "home", "confidence": 0.93, "reason": "ball in the net"}
FAIL = {"code": 0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        CALLS.append({"path": self.path, "key": self.headers.get("x-goog-api-key"), "body": body})
        if FAIL["code"]:
            self.send_response(FAIL["code"]); self.end_headers(); return
        raw = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(ANSWER)}]}}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
frame = np.full((720, 1280, 3), 90, np.uint8)


def run(env, event=None):
    """from_env + one goal, returns (checker, event, log text)."""
    buf, got = io.StringIO(), threading.Event()
    with contextlib.redirect_stdout(buf):
        c = GoalChecker.from_env(on_result=lambda e, r: (e.update(check=r), got.set()), env=env)
        ev = event or {"event": "goal", "team": "home", "score": "1-0", "unseen": False}
        c.submit(ev, lambda: frame)
        got.wait(8) if c.enabled else time.sleep(0.2)
    return c, ev, buf.getvalue()


# ---- key missing / not on RunPod -> skipped with one log line -----------------------------------------------
c, ev, log = run({})
check("no key: off, logs why", not c.enabled and "GEMINI_API_KEY is not set" in log and "check" not in ev)
c, ev, log = run({"GEMINI_API_KEY": "k-secret", "GEMINI_BASE_URL": BASE})
check("key but not on RunPod: off, logs why", not c.enabled and "not running on RunPod" in log and not CALLS)

# ---- on RunPod ----------------------------------------------------------------------------------------------
ON = {"GEMINI_API_KEY": "k-secret", "RUNPOD_POD_ID": "abc", "GEMINI_BASE_URL": BASE, "GOAL_CHECK_GAP": "0.1", "GEMINI_MODEL": "gemini-test"}
c, ev, log = run(ON)
call = CALLS[-1]
parts = call["body"]["contents"][0]["parts"]
check("on RunPod with a key: enabled", c.enabled and "on (model gemini-test" in log)
check("goal confirmed and stored on the event", ev["check"]["verdict"] == "confirmed" and ev["check"]["confidence"] == 0.93)
check("request: right model path, key in header only", call["path"] == "/v1beta/models/gemini-test:generateContent" and call["key"] == "k-secret"
      and "k-secret" not in call["path"])
check("request: 3 screenshots + a prompt naming the team and score", sum("inline_data" in p for p in parts) == 3
      and "home team" in parts[0]["text"] and "score 1-0" in parts[0]["text"])
check("the key is never logged", "k-secret" not in log)

ANSWER.update(goal=False, confidence=0.9, reason="saved by the keeper")
check("not a goal -> rejected", run(ON)[1]["check"]["verdict"] == "rejected")
ANSWER.update(goal=False, confidence=0.3)
check("not sure -> unclear", run(ON)[1]["check"]["verdict"] == "unclear")
ANSWER.update(goal=True, team="away", confidence=0.9)
check("goal but for the other team -> unclear", run(ON)[1]["check"]["verdict"] == "unclear")
ANSWER.update(goal=True, team="home", confidence=0.9)
c, ev, log = run(ON, {"event": "goal", "team": "away", "score": None, "unseen": True})
check("a goal the stream missed is skipped", "check" not in ev and "skipped" in log)
n = len(CALLS)
c, ev, log = run(ON, {"event": "period_start"})
check("only goal events are checked", "check" not in ev and len(CALLS) == n)
FAIL["code"] = 400
c, ev, log = run(ON)
check("API error -> verdict error, worker unharmed", ev["check"]["verdict"] == "error" and "HTTP 400" in ev["check"]["reason"])
FAIL["code"] = 0
os.environ.pop("X", None)

# ---- the real worker, fed the match clip --------------------------------------------------------------------
clip = ROOT / "input_videos" / "reference" / "live_220_520.mp4"
if not clip.exists():
    print("SKIP worker run (no match clip)")
else:
    import cv2
    import websockets.sync.client as wsc
    ANSWER.update(goal=True, team="home", confidence=0.9, reason="ball in the net")
    CALLS.clear()
    port = 8765
    env = dict(os.environ, YOLO_ENABLED="0", YOLO_DEVICE="cpu", ANNOTATED_STREAM="0", PYTHONUNBUFFERED="1", IDLE_STOP_SECONDS="0",
               OPENAI_API_KEY="", GEMINI_API_KEY="k-secret", RUNPOD_POD_ID="pod-1", GEMINI_BASE_URL=BASE, GOAL_CHECK_GAP="0.3", GEMINI_MODEL="gemini-test")
    logf = open(ROOT / "demo" / ".state" / "goal-check-worker.log", "wb") if (ROOT / "demo" / ".state").exists() else subprocess.DEVNULL
    w = subprocess.Popen([sys.executable, "-m", "uvicorn", "gpu.worker:app", "--port", str(port), "--log-level", "warning"],
                         cwd=ROOT, env=env, stdout=logf, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                if json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).read())["ready"]:
                    break
            except Exception:
                time.sleep(1)
        cap = cv2.VideoCapture(str(clip))
        step = max(1, round((cap.get(cv2.CAP_PROP_FPS) or 30) / 10))          # real time: about 10 frames per second
        seen, n, t0, last_poll = [], 0, time.time(), 0
        with wsc.connect(f"ws://127.0.0.1:{port}/ingest") as ws:
            while time.time() - t0 < 330 and not seen:
                r, f = cap.read()
                if not r:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
                n += 1
                if n % step:
                    continue
                ws.send(cv2.imencode(".jpg", cv2.resize(f, (1280, 720)))[1].tobytes()); time.sleep(0.1)
                if time.time() - last_poll > 2:
                    last_poll = time.time()
                    st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/state", timeout=5).read())
                    seen = [e for e in st["events"] if e["event"] == "goal" and e.get("check")]
        goals = [e for e in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/state").read())["events"] if e["event"] == "goal"]
        check("worker detected a goal in the clip", bool(goals))
        check("worker asked Gemini about it and stored the verdict on the goal event", bool(seen) and seen[0]["check"]["verdict"] == "confirmed" and len(CALLS) >= 1)
        check("score untouched by the re-check", bool(goals) and goals[0].get("score"))
    finally:
        w.terminate()

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
