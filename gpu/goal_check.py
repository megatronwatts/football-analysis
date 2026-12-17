"""Goal re-check: ask a Gemini image model whether a goal the scoreboard reported really went in.

The scoreboard OCR (match_clock.py) decides goals. For each goal event this module grabs a few screenshots
around the moment, sends them to Gemini and writes the answer onto the event as  event["check"]:

    {"verdict": "confirmed" | "rejected" | "unclear" | "error", "confidence": 0..1, "reason": "...", "model": "..."}

It only ever annotates: it never changes the score or the events, so a Gemini outage cannot break a match.

Runs on RunPod only. It is on when GEMINI_API_KEY is set AND this is a RunPod pod (RunPod sets RUNPOD_POD_ID).
The key reaches pods through the API's WORKER_ENV setting, never through the laptop demo. Otherwise it logs one
line saying why it is off and does nothing.

  GEMINI_API_KEY        the key (header only, never logged or put in a URL)
  GEMINI_MODEL          default gemini-2.5-flash
  GEMINI_BASE_URL       default https://generativelanguage.googleapis.com  (tests point it at a fake)
  GEMINI_ALLOW_ANYWHERE 1 = also run outside RunPod (testing only)
  GOAL_CHECK_FRAMES     screenshots per goal (default 3), GOAL_CHECK_GAP seconds between them (default 1.5)
"""
import base64
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request

import cv2

PROMPT = (
    "These {n} screenshots are consecutive moments, about {gap:.1f} seconds apart, from the live broadcast of a "
    "football (soccer) video game match. The on-screen scoreboard says the {team} team just scored{score}. "
    "Did a goal really just go into the net? Goal celebrations, a replay, the ball crossing the line or the "
    "scoreboard changing together all point to yes; a save, a miss, the ball hitting the post or only a "
    "menu or graphics change point to no. Answer with JSON only: "
    '{{"goal": true or false, "team": "home" or "away" or "unknown", "confidence": a number from 0 to 1, '
    '"reason": "one short sentence"}}'
)


def _log(msg):
    print(f"goal re-check: {msg}", flush=True)


class GoalChecker:
    def __init__(self, key="", model="gemini-2.5-flash", base="https://generativelanguage.googleapis.com",
                 frames=3, gap=1.5, on_result=None, timeout=30, retries=2):
        self.key, self.model, self.base = key, model, base.rstrip("/")
        self.frames, self.gap, self.timeout, self.retries = max(1, frames), max(0.0, gap), timeout, retries
        self.on_result = on_result
        self.enabled = bool(key)
        self._q = queue.Queue(maxsize=20)
        if self.enabled:
            threading.Thread(target=self._run, daemon=True).start()

    @classmethod
    def from_env(cls, on_result=None, env=None):
        env = os.environ if env is None else env
        key = (env.get("GEMINI_API_KEY") or "").strip()
        if not key:
            _log("off (GEMINI_API_KEY is not set)")
            return cls("", on_result=on_result)
        if not env.get("RUNPOD_POD_ID") and env.get("GEMINI_ALLOW_ANYWHERE") != "1":
            _log("off (not running on RunPod: the Gemini key is only used by RunPod pods)")
            return cls("", on_result=on_result)
        model = env.get("GEMINI_MODEL") or "gemini-2.5-flash"
        self = cls(key, model=model, base=env.get("GEMINI_BASE_URL") or "https://generativelanguage.googleapis.com",
                   frames=int(env.get("GOAL_CHECK_FRAMES", "3")), gap=float(env.get("GOAL_CHECK_GAP", "1.5")),
                   on_result=on_result)
        _log(f"on (model {model}, {self.frames} screenshots per goal)")
        return self

    def submit(self, event, grab):
        """Queue a goal event. grab() returns the newest video frame (BGR array) or None. Never blocks."""
        if not self.enabled or event.get("event") != "goal":
            return
        if event.get("unseen"):
            _log("skipped a goal the stream missed (no picture of it)")
            return
        try:
            self._q.put_nowait((event, grab))
        except queue.Full:
            _log("busy, skipped one goal")

    # ---- worker thread -------------------------------------------------------------------------------------
    def _run(self):
        while True:
            event, grab = self._q.get()
            try:
                result = self.check(event, grab)
            except Exception as e:                     # a re-check must never take the worker down
                result = {"verdict": "error", "reason": (str(e) or type(e).__name__)[:100], "model": self.model}
            _log(f"{event.get('team')} goal {event.get('score') or ''} -> {result['verdict']}"
                 + (f" ({result.get('confidence')})" if result.get("confidence") is not None else "")
                 + (f": {result.get('reason')}" if result["verdict"] == "error" else ""))
            try:
                if self.on_result:
                    self.on_result(event, result)       # the worker stores it under its lock
                else:
                    event["check"] = result
            except Exception as e:
                _log(f"result handler failed: {e}")

    def check(self, event, grab):
        shots = []
        for i in range(self.frames):
            if i:
                time.sleep(self.gap)
            f = grab()
            if f is not None:
                shots.append(self._jpeg(f))
        if not shots:
            return {"verdict": "error", "reason": "no picture", "model": self.model}
        score = f" (score {event['score']})" if event.get("score") else ""
        prompt = PROMPT.format(n=len(shots), gap=self.gap, team=event.get("team") or "scoring", score=score)
        parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/jpeg", "data": s}} for s in shots]
        body = {"contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        data = self._post(body)
        return self.verdict(event, data)

    @staticmethod
    def _jpeg(frame):
        h, w = frame.shape[:2]
        if w > 960:
            frame = cv2.resize(frame, (960, int(h * 960 / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return base64.b64encode(buf.tobytes()).decode()

    def _post(self, body):
        url = f"{self.base}/v1beta/models/{self.model}:generateContent"
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        last = None
        for i in range(self.retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}"
                if e.code not in (429, 500, 502, 503, 504):
                    break
            except Exception as e:
                last = type(e).__name__
            time.sleep(2 * (i + 1))
        raise RuntimeError(last or "request failed")

    def verdict(self, event, data):
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            ans = json.loads(text.strip().strip("`").removeprefix("json").strip())
            goal = ans.get("goal")
            conf = max(0.0, min(1.0, float(ans.get("confidence", 0.5))))
        except Exception:
            return {"verdict": "unclear", "reason": "unreadable answer", "model": self.model}
        team = ans.get("team")
        reason = str(ans.get("reason", ""))[:200]
        if goal is True and team in (None, "unknown", event.get("team")):
            v = "confirmed"
        elif goal is False and conf >= 0.6:
            v = "rejected"
        else:
            v = "unclear"
        return {"verdict": v, "confidence": round(conf, 2), "reason": reason, "model": self.model}
