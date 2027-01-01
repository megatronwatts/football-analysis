"""Checks for corners and offsides (gpu/set_pieces.py):  python site/tools/test_set_pieces.py

A fake OpenAI server answers. The full reference match is replayed from cached signals (made by set_piece_probe.py), and the
real worker is started with the match clip as its picture. Parts whose video is missing are skipped. About 5 minutes.
"""
import base64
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
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import set_piece_probe as probe  # noqa: E402
from gpu.set_pieces import OpenAIVision, SetPieces  # noqa: E402

ok = []


def named(events):
    return [e for e in events if e["event"] != "set_piece_unknown"]


def unknown(events):
    return [e for e in events if e["event"] == "set_piece_unknown"]


def check(name, cond):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


CALLS, ANSWER, FAIL = [], {"kind": "corner", "confidence": 0.9, "reason": "ball at the flag"}, {"code": 0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        CALLS.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        if FAIL["code"]:
            raw = json.dumps({"error": {"code": "invalid_api_key", "message": "Incorrect API key provided: sk-secret"}}).encode()
            self.send_response(FAIL["code"])
        else:
            raw = json.dumps({"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(ANSWER)}]}],
                              "usage": {"input_tokens": 1000, "output_tokens": 30}}).encode()
            self.send_response(200)
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


class Quiet(HTTPServer):
    daemon_threads = True


srv = Quiet(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
ENV = {"OPENAI_API_KEY": "sk-secret", "OPENAI_BASE_URL": BASE}
frame = np.full((720, 1280, 3), 90, np.uint8)


def match(env, stop_s=12, ball_out=(0.99, 0.6), arc=None, goal=False, period=False, restart=None, throw=None, gap=False):
    """20 s of open play, a stoppage, then open play again. Returns (events, log, detector)."""
    events, log = [], io.StringIO()
    with contextlib.redirect_stdout(log):
        sp = SetPieces.from_env(events.append, env)
        t, game, score = 0.0, 600.0, [1, 0]
        while t < 20 + stop_s + 6:
            dead = 20 <= t < 20 + stop_s
            game += 0.5 * (1 if dead else 6)
            if goal and t >= 21:
                score = [2, 0]
            if gap and t == 30:
                t = 38.0
            if t == 19.5 and not throw:
                sp.ball(t, ball_out)
            if throw and 19 <= t <= 23:
                sp.ball(t, (0.5, -0.02), throw)
            if restart and dead and t >= 20 + stop_s - 1:
                sp.ball(t, (0.6, 0.5), restart)
            if arc and t == 20 + stop_s - 1:
                sp.ball(t, arc)
            clock = f"{int(game) // 60:02d}:{int(game) % 60:02d}"
            sp.update(t, {"visible": True, "clock": clock, "added_clock": None},
                      {"phase": "playing", "score": score, "clock": clock, "minute": f"{int(game) // 60 + 1}'"},
                      frame, skip=period and t == 25, home_attacks_right=True)
            t += 0.5
        if sp.vision:
            sp.wait()
    return events, log.getvalue(), sp


# ---- without a key --------------------------------------------------------------------------------------------
ev, log, sp = match({})
check("no key: logs why, no event for an unsettled stoppage", "no OpenAI key" in log and not named(ev) and not CALLS)
check("no key: says that it may have been a set piece, and offers no set-piece betting", len(unknown(ev)) == 1 and sp.status()["markets"] == [])
ev, _, _ = match({}, arc=(0.985, 0.02))
check("no key: a ball in the corner arc is still a corner, for the attacking team",
      len(ev) == 1 and ev[0]["event"] == "corner" and ev[0]["team"] == "home" and ev[0]["source"] == "minimap")
check("the event has the minute, clock and score of the stoppage", ev[0]["minute"] and ev[0]["clock"] and ev[0]["score"] == "1-0")

# ---- with a key -----------------------------------------------------------------------------------------------
ev, log, sp = match(ENV)
req = CALLS[-1]
pics = [c for c in req["body"]["input"][0]["content"] if c["type"] == "input_image"]
check("the image model's corner is reported", len(ev) == 1 and ev[0]["event"] == "corner" and ev[0]["source"] == "image_model" and ev[0]["team"] == "home")
check("request: responses endpoint, gpt-6-luna, strict JSON schema", req["path"] == "/v1/responses" and req["body"]["model"] == "gpt-6-luna"
      and req["body"]["text"]["format"]["strict"] is True)
img = cv2.imdecode(np.frombuffer(base64.b64decode(pics[0]["image_url"].split(",")[1]), np.uint8), 1)
check("request: 3 to 12 screenshots, 960 px wide", 3 <= len(pics) <= 12 and img.shape[:2] == (540, 960))
check("request: says where the ball went out", "right goal line" in req["body"]["input"][0]["content"][0]["text"])
check("the key goes in the header only and is never logged", req["auth"] == "Bearer sk-secret"
      and "sk-secret" not in json.dumps(req["body"]) and "sk-secret" not in log)
n = len(CALLS)
ev, _, _ = match(ENV, arc=(0.015, 0.98))
check("a corner the minimap settles costs no request", len(ev) == 1 and ev[0]["team"] == "away" and len(CALLS) == n)
ev, _, _ = match(ENV, goal=True)
check("score went up: a goal, not asked", not ev and len(CALLS) == n)
ev, _, _ = match(ENV, period=True)
check("half time: not asked", not ev and len(CALLS) == n)
ev, _, _ = match(ENV, stop_s=2)
check("a very short stop is not asked", not named(ev) and len(CALLS) == n)
check("'corner' with the ball in midfield is not believed", not named(match(ENV, ball_out=(0.5, 0.5))[0]))
ANSWER.update(kind="offside", confidence=0.9)
ev, _, _ = match(ENV, ball_out=(0.3, 0.6))
check("offside is reported against the attacking team", len(ev) == 1 and ev[0]["event"] == "offside" and ev[0]["team"] == "away")
ANSWER.update(confidence=0.4)
ev, _, _ = match(ENV)
check("an unsure answer is dropped, and refunds bets instead", not named(ev) and unknown(ev)[0]["maybe"] == ["corner", "throw_in", "free_kick"])
NEAR_HOME = {"home": [(0.6, 0.5)], "away": [(0.9, 0.9)]}
ANSWER.update(kind="free_kick", confidence=0.95, team="first")
ev, _, _ = match(ENV)
check("a free kick whose taker the minimap did not see has no team", ev[0]["event"] == "free_kick" and ev[0]["team"] is None)
ev, _, _ = match(ENV, restart=NEAR_HOME)
check("a free kick: image model and minimap agree on the team", ev[0]["event"] == "free_kick" and ev[0]["team"] == "home" and "maybe" not in ev[0])
ANSWER.update(team="second")
check("a free kick: they disagree, so no team", match(ENV, restart=NEAR_HOME)[0][0]["team"] is None)
ANSWER.update(kind="substitution", confidence=0.99)
check("a substitution hides the restart: unknown", not named(match(ENV)[0]) and len(unknown(match(ENV)[0])) == 1)
ANSWER.update(kind="goal_kick")
check("a goal kick is nothing anybody bets on", not match(ENV)[0])
ANSWER.update(kind="corner", confidence=0.7)
check("a doubtful corner is shown but decides no bet", "corner" in match(ENV)[0][0]["maybe"])

# ---- throw-ins from the minimap ---------------------------------------------------------------------------------
n = len(CALLS)
ev, _, sp = match(ENV, throw={"home": [(0.5, 0.0)], "away": [(0.9, 0.9)]})
check("a ball held over the side line is a throw-in for the player at it, without a request",
      [(e["event"], e["team"], e["source"]) for e in ev] == [("throw_in", "home", "minimap")] and len(CALLS) == n)
check("status: nothing left open", sp.status() == {"markets": ["corner", "throw_in", "free_kick"], "busy": False, "waiting": None})
ev, _, _ = match(ENV, stop_s=0, throw={"home": [(0.9, 0.9)], "away": [(0.5, 0.0)]})
check("a throw-in that never slows the clock counts too", [(e["event"], e["team"]) for e in ev] == [("throw_in", "away")])
ev, _, _ = match(ENV, gap=True)
check("a lost picture may have hidden a set piece", any(len(e["maybe"]) == 3 for e in unknown(ev)))
ANSWER.update(kind="corner", confidence=0.9)
FAIL["code"] = 401
ev, log, sp = match(ENV)
check("a bad key: logged without the key, nothing breaks", not named(ev) and len(unknown(ev)) == 1 and "HTTP 401 invalid_api_key" in log and "sk-secret" not in log and sp.errors == 1)
FAIL["code"] = 0
v = OpenAIVision("k", base=BASE, max_calls=0)
try:
    v.classify([(0, b"x")], 5); limited = False
except RuntimeError as e:
    limited = "limit" in str(e)
check("the request limit holds", limited)

# ---- the whole reference match, with an image model that answers correctly ------------------------------------
if (ROOT / "output_videos" / "set_piece_signals_videoplayback.jsonl").exists():
    class Oracle:
        """Answers what a person saw, so this checks everything except the real model's eyesight."""
        tokens_in = tokens_out = calls = 0

        def classify(self, shots, duration, hint=""):
            self.calls += 1
            start = shots[0][0]
            kind, team = next(((k, w) for t, k, w in probe.REFERENCE if abs(t - start) < 6), ("goal_kick", None))
            return {"kind": kind, "team": team, "confidence": 0.9, "reason": ""}

    events = []
    with contextlib.redirect_stdout(io.StringIO()):
        sp = SetPieces(Oracle(), events.append)
        rows = probe.signals("videoplayback.mp4")

        def grab(t):
            while sp._q.qsize() > 10:
                time.sleep(0.01)
            return frame
        probe.replay(rows, sp, grab)
        sp.wait()
    found, missed, wrong = probe.compare(events)
    print(f"     reference match: {found}/{len(probe.REFERENCE)}, {sp.vision.calls} requests, missed {missed}, wrong {wrong}")
    check("reference match: all 10 corners, 3 throw-ins, 3 free kicks and the offside, no wrong team, nothing extra", found == len(probe.REFERENCE) and not wrong)
else:
    print("SKIP reference match (run set_piece_probe.py videoplayback.mp4 --dry first)")

# ---- the real worker, fed the match clip (3:40 to 8:40 of the match: three corners) ----------------------------
clip = ROOT / "input_videos" / "reference" / "live_220_520.mp4"
if clip.exists():
    import websockets.sync.client as wsc
    ANSWER.update(kind="corner", confidence=0.9, reason="ball at the flag")
    CALLS.clear()
    port = 8766
    env = dict(os.environ, **ENV, YOLO_ENABLED="0", YOLO_DEVICE="cpu", ANNOTATED_STREAM="0", PYTHONUNBUFFERED="1", IDLE_STOP_SECONDS="0")
    env.pop("GEMINI_API_KEY", None)
    w = subprocess.Popen([sys.executable, "-m", "uvicorn", "gpu.worker:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env)

    def get(path):
        return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5).read())
    try:
        for _ in range(60):
            try:
                if get("/health")["ready"]:
                    break
            except Exception:
                time.sleep(1)
        cap, n, t0 = cv2.VideoCapture(str(clip)), 0, time.time()
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        step = max(1, round(fps / 10))
        with wsc.connect(f"ws://127.0.0.1:{port}/ingest") as ws:
            while cap.grab() and n / fps < 270:
                n += 1
                if n % step:
                    continue
                f = cap.retrieve()[1]
                ws.send(cv2.imencode(".jpg", cv2.resize(f, (1280, 720)))[1].tobytes())
                time.sleep(max(0, t0 + n / fps - time.time()))          # real time
            time.sleep(3)
            got = get("/state")["events"]
        print("     ", [(e["event"], e.get("team"), e.get("minute"), e.get("source")) for e in got])
        corners = [e for e in got if e["event"] == "corner"]
        check("worker: the two corners in the 13th minute, from the minimap",
              [e["team"] for e in corners if e["source"] == "minimap"] == ["away", "away"])
        check("worker: home corner in the 20th minute, from the image model",
              any(e["source"] == "image_model" and e["team"] == "home" and e["minute"] == "20'" for e in corners))
        check("worker: the goal is still detected", any(e["event"] == "goal" for e in got))
    finally:
        w.terminate()
else:
    print("SKIP worker run (no match clip)")

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
