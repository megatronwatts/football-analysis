"""Corners, throw-ins, free kicks and offsides: find each stoppage for free, then ask a cheap OpenAI image model only when needed.

1. When is the ball dead?  The game clock runs several times faster than real time in open play and at normal speed
   (or is hidden) when play stops. The scoreboard OCR already reads that clock, so stoppages cost nothing to find.
2. Was it a goal?  If the score went up around the stoppage it is a goal or its kick-off: nothing to ask.
3. Does the minimap settle it?  A ball lying in the corner arc just before play restarts is a corner. A ball held beyond a
   side line is a throw-in, and the player standing at it says whose. No API call.
4. Otherwise a few screenshots of the stoppage go to the image model, and its answer is checked against where the
   ball was (a corner needs the ball to have been near a goal line).

Events added to the match: {"event": "corner" | "throw_in" | "free_kick" | "offside", "team", "minute", "clock", "score",
"source", "confidence"}. People bet on the first three, so anything doubtful is said out loud: `maybe` lists the kinds this
stoppage could also have been (a bet on one of them is refunded, never guessed), team is None when it is not certain whose it
was, and {"event": "set_piece_unknown", "maybe": [...]} marks a stoppage nobody could name. `status()` tells the website when
betting on set pieces must wait.
They are reported when play restarts. The score and the match periods are never touched, so an OpenAI outage only means
that some corners and all offsides are missing. Without a key, step 3 still works.

  OPENAI_API_KEY      the key (sent in the header only, never logged). When the variable is not set, the key in
                      gpu/openai_key.py is used (git ignores that file); set it to an empty value to switch OpenAI off
  OPENAI_MODEL        default gpt-6-luna (the cheapest OpenAI model with image input, December 2026)
  OPENAI_BASE_URL     default https://api.openai.com  (tests point it at a fake)
  OPENAI_MAX_CALLS    most requests one worker may make (default 150; a long match needs about 15)
"""
import base64
import json
import math
import os
import queue
import threading
import time
import urllib.error
import urllib.request

import cv2

from scoreboard_ocr import clock_seconds

DEFAULT_MODEL = "gpt-6-luna"
LIVE_RATE = 1.8            # game seconds per real second: open play is ~6, a dead ball ~1
RATE_WINDOW_S = 2.0
MIN_STOP_S = 4.0           # shorter stops have nothing to look at
MAX_STOP_S = 180.0         # longer = pause menu
SHOT_EVERY_S = 1.0
GOAL_LOOKBACK_S = 6.0      # the score changes a moment before the clock slows down
MIN_CONFIDENCE = 0.6
SURE = 0.8                 # below this an answer is shown but no bet is decided by it
BETS = ("corner", "throw_in", "free_kick")      # what people can bet on
OUT_HOLD_S = 1.5           # the ball this long beyond a side line = a throw-in
PITCH_M = (105.0, 68.0)
KINDS = ["corner", "offside", "goal_kick", "throw_in", "free_kick", "penalty", "goal", "substitution", "other", "unclear"]

PROMPT = (
    "These {n} screenshots are in time order and cover one {dur:.0f}-second stoppage in a football (soccer) video game. "
    "Decide why play stopped and how it restarts.\n"
    "corner: a player places or stands over the ball beside a corner flag; or, in the wide view, players are packed in "
    "the penalty area while one or two stand at the corner of the pitch, often small at the bottom left or bottom right "
    "of the picture next to the assistant referee.\n"
    "offside: the offside-line graphic is shown (part of the pitch shaded dark up to a straight line across it), the "
    "word OFFSIDE is on screen, or an assistant referee holds the flag up for offside.\n"
    "goal_kick: the goalkeeper restarts from the goal area. throw_in: a player throws the ball in from the side line. "
    "free_kick: a foul, a card or a defensive wall.\n"
    "Replays of a shot or a save do not decide it by themselves; look at how play restarts. A player walking away, or a "
    "free kick with no offside sign, is not offside. If the pictures do not show it, answer unclear.\n"
    "Also say which team takes the restart. The scoreboard at the top names both teams: first is the team named on the left "
    "of the score, second the one on the right. Judge by the shirt of the player who takes it. If you cannot see who takes "
    "it, answer unknown.{hint}"
)
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["kind", "team", "confidence", "reason"],
    "properties": {"kind": {"type": "string", "enum": KINDS},
                   "team": {"type": "string", "enum": ["first", "second", "unknown"]},
                   "confidence": {"type": "number", "description": "0 to 1"},
                   "reason": {"type": "string", "description": "one short sentence"}},
}


def _log(msg):
    print(f"set pieces: {msg}", flush=True)


def _game_seconds(reading):
    """Clock including added time, or None when it cannot be read."""
    if not reading or not reading.get("visible") or not reading.get("clock"):
        return None
    s = clock_seconds(reading["clock"])
    if s is None:
        return None
    return s + ((clock_seconds(reading["added_clock"]) or 0) if reading.get("added_clock") else 0)


def in_corner_arc(ball):
    x, y = ball
    return (x < 0.03 or x > 0.97) and (y < 0.06 or y > 0.94)


def over_side_line(ball):
    x, y = ball
    return 0.02 < x < 0.98 and (y < -0.003 or y > 1.003)


def nearest_team(ball, players):
    """'home' | 'away' when one team's player is clearly the one at the ball, else None."""
    d = {t: min((math.hypot((p[0] - ball[0]) * PITCH_M[0], (p[1] - ball[1]) * PITCH_M[1]) for p in (players or {}).get(t) or []),
                default=None) for t in ("home", "away")}
    if None in d.values():
        return None
    near = min(d, key=d.get)
    return near if d[near] <= 8 and max(d.values()) >= 1.25 * d[near] else None


def vote(samples, least=2):
    """The team at the ball over several looks: at least `least` of them, and nearly all agreeing."""
    v = [s for s in samples if s]
    top = max(set(v), key=v.count) if v else None
    return top if top and v.count(top) >= max(least, 0.8 * len(v)) else None


class StoppageFinder:
    """Clock readings + minimap ball -> finished stoppages. No network, no threads of its own."""

    def __init__(self):
        self._lock = threading.Lock()          # ball() and update() are called from different threads
        self._clock, self._ball, self._scores = [], [], []
        self._stop = None
        self._last_t = None
        self._near = []                        # (t, team whose player is at the ball or None)
        self._out = None                       # the ball is beyond a side line: {"start", "end", "x"}
        self._throws = []                      # finished ones, waiting for update()
        self.gap = None                        # the picture was lost from here (read and cleared by SetPieces)

    def ball(self, t, xy, players=None):
        xy = (float(xy[0]), float(xy[1]))
        with self._lock:
            self._near.append((t, nearest_team(xy, players)))
            while t - self._near[0][0] > 60:
                self._near.pop(0)
            if self._out and t - self._out["end"] > 1.0:
                self._close_out()
            if over_side_line(xy):
                self._out = self._out or {"start": t, "x": xy[0]}
                self._out["end"] = t
            self._ball.append((t, xy))
            while self._ball and t - self._ball[0][0] > MAX_STOP_S + 30:
                self._ball.pop(0)

    def _close_out(self):
        o, self._out = self._out, None
        if o["end"] - o["start"] >= OUT_HOLD_S:
            o["team"] = vote([w for at, w in self._near if o["end"] - 2.5 <= at <= o["end"]], 3)
            self._throws.append(o)

    def throw_during(self, start, end):
        """Take the throw-in that belongs to the stoppage start..end (the clock slows a little after the ball goes out)."""
        with self._lock:
            if self._out and self._out["end"] <= end:
                self._close_out()
            mine = [o for o in self._throws if o["start"] <= end and o["end"] >= start - 2]
            self._throws = [o for o in self._throws if o not in mine]
        return mine[-1] if mine else None

    def loose_throws(self, t):
        """Throw-ins taken so quickly that the clock never slowed."""
        with self._lock:
            if self._out and t - self._out["end"] > 1.0:
                self._close_out()
            if self._stop is not None:
                return []
            done = [o for o in self._throws if t - o["end"] >= 2.5]
            self._throws = [o for o in self._throws if o not in done]
        return done

    def busy(self):
        return self._stop is not None or self._out is not None or bool(self._throws)

    def update(self, t, reading, snap, frame=None, skip=False):
        """snap: MatchTracker.snapshot(). skip: a period just ended or started, so this stop is not a set piece.
        Returns a finished stoppage dict, or None."""
        if self._last_t is not None and t - self._last_t > 5:      # the stream dropped out: start over
            self._clock, self._stop, self.gap = [], None, self._last_t
        self._last_t = t
        secs = _game_seconds(reading)
        if secs is not None:
            self._clock.append((t, secs))
        self._clock = [c for c in self._clock if t - c[0] <= RATE_WINDOW_S]
        live = False
        if secs is not None and t - self._clock[0][0] >= 1.4:
            live = (secs - self._clock[0][1]) / (t - self._clock[0][0]) >= LIVE_RATE
        score = tuple(snap["score"]) if snap.get("score") else None
        self._scores.append((t, score))
        while len(self._scores) > 1 and t - self._scores[1][0] >= GOAL_LOOKBACK_S:
            self._scores.pop(0)

        if snap.get("phase") in ("pre_match", "full_time") or score is None:
            self._stop = None
            return None
        if not live:
            if self._stop is None:
                self._stop = {"start": t, "score_before": self._scores[0][1] or score, "clock": snap.get("clock"),
                              "minute": snap.get("minute"), "skip": False, "shots": [],
                              "warming": secs is not None and t - self._clock[0][0] < 1.4}      # the clock was only just found
            s = self._stop
            s["skip"] = s["skip"] or skip
            if frame is not None and not s["skip"] and t - s["start"] <= MAX_STOP_S and \
                    (not s["shots"] or t - s["shots"][-1][0] >= SHOT_EVERY_S):
                s["shots"].append((t, _jpeg(frame)))
            return None
        s, self._stop = self._stop, None
        if s is None:
            return None
        s.update(end=t, duration=t - s["start"], score=score, skip=s["skip"] or skip)
        with self._lock:
            balls = list(self._ball)
        before = [b for bt, b in balls if s["start"] - 10 <= bt <= s["start"]]
        after = [b for bt, b in balls if max(s["start"] + 1, t - 4) <= bt <= t]
        s["ball_before"] = before[-1] if before else None
        s["ball_restart"] = after[0] if after else None
        s["arc"] = next((b for b in after if in_corner_arc(b)), None)
        s["throw"] = self.throw_during(s["start"], t)
        first = next((bt for bt, _ in balls if max(s["start"] + 1, t - 4) <= bt <= t), None)
        with self._lock:                                # who stands at the ball as the picture comes back
            s["taker"] = None if first is None else vote([w for at, w in self._near if first <= at <= min(first + 0.8, t)])
        return s


def _jpeg(frame):
    h, w = frame.shape[:2]
    if w > 960:
        frame = cv2.resize(frame, (960, int(h * 960 / w)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()


def attacking_team(x, home_attacks_right):
    """Both a corner and an offside belong to the team attacking the half of the pitch they happen in."""
    if x is None or home_attacks_right is None:
        return None
    return "home" if (x > 0.5) == home_attacks_right else "away"


def ball_hint(ball):
    if ball is None:
        return ""
    x, y = ball
    if x < 0.05 or x > 0.95:
        where = f"at the {'left' if x < 0.5 else 'right'} goal line"
    elif y < 0.03 or y > 0.97:
        where = "at a side line"
    else:
        where = "inside the pitch, away from the lines"
    return f" The ball was last tracked {where} before play stopped."


class OpenAIVision:
    def __init__(self, key, model=DEFAULT_MODEL, base="https://api.openai.com", timeout=40, retries=2, max_calls=150):
        self.key, self.model, self.base = key, model, base.rstrip("/")
        self.timeout, self.retries, self.max_calls = timeout, retries, max_calls
        self.calls = self.tokens_in = self.tokens_out = 0

    @staticmethod
    def pick(shots, duration):
        """About one picture every 3 seconds, 3 to 12 of them, always with the first and the last."""
        n = min(len(shots), max(3, min(12, math.ceil(duration / 3))))
        if n < 2:
            return [j for _, j in shots[:n]]
        return [shots[round(i * (len(shots) - 1) / (n - 1))][1] for i in range(n)]

    def classify(self, shots, duration, hint=""):
        """-> {"kind", "team" ("home" | "away" | None), "confidence", "reason"}; raises RuntimeError when there is no usable answer."""
        if self.calls >= self.max_calls:
            raise RuntimeError(f"request limit reached ({self.max_calls})")
        self.calls += 1
        pics = self.pick(shots, duration)
        content = [{"type": "input_text", "text": PROMPT.format(n=len(pics), dur=duration, hint=hint)}]
        content += [{"type": "input_image", "detail": "auto",
                     "image_url": "data:image/jpeg;base64," + base64.b64encode(p).decode()} for p in pics]
        data = self._post({"model": self.model, "store": False, "input": [{"role": "user", "content": content}],
                           "reasoning": {"effort": "none"}, "max_output_tokens": 300,
                           "text": {"format": {"type": "json_schema", "name": "stoppage", "schema": SCHEMA, "strict": True}}})
        usage = data.get("usage") or {}
        self.tokens_in += usage.get("input_tokens", 0)
        self.tokens_out += usage.get("output_tokens", 0)
        try:
            text = next(c["text"] for o in data["output"] if o.get("type") == "message"
                        for c in o["content"] if c.get("type") == "output_text")
            ans = json.loads(text)
            kind = ans["kind"] if ans["kind"] in KINDS else "unclear"
            return {"kind": kind, "team": {"first": "home", "second": "away"}.get(ans.get("team")), "confidence": round(max(0.0, min(1.0, float(ans["confidence"]))), 2),
                    "reason": str(ans.get("reason", ""))[:200]}
        except Exception:
            raise RuntimeError("unreadable answer") from None

    def _post(self, body):
        req = urllib.request.Request(self.base + "/v1/responses", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        last = "request failed"
        for i in range(self.retries + 1):
            if i:
                time.sleep(2 * i)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}"
                try:                                    # the error code only: messages can repeat part of the key
                    last += f" {json.loads(e.read())['error'].get('code') or ''}".rstrip()
                except Exception:
                    pass
                if e.code not in (408, 429, 500, 502, 503, 504) or "insufficient_quota" in last:
                    break
            except Exception as e:
                last = type(e).__name__
        raise RuntimeError(last)


class SetPieces:
    """Feed it from the worker loops; on_event(event) is called from a background thread or from update()."""

    def __init__(self, vision=None, on_event=None):
        self.finder, self.vision, self.on_event = StoppageFinder(), vision, on_event
        self._q = queue.Queue(maxsize=20)
        self.errors = 0
        self._waiting = {}                      # id -> start of each stoppage the image model still has to name
        self._wlock = threading.Lock()
        if vision:
            threading.Thread(target=self._run, daemon=True).start()

    @classmethod
    def from_env(cls, on_event=None, env=None):
        key = None
        if env is None:
            env = os.environ
            if "OPENAI_API_KEY" not in env:
                try:
                    from gpu.openai_key import OPENAI_API_KEY as key
                except ImportError:
                    pass
        key = (key or env.get("OPENAI_API_KEY") or "").strip()
        if not key:
            _log("no OpenAI key: corners from the minimap only, no offsides")
            return cls(None, on_event)
        v = OpenAIVision(key, env.get("OPENAI_MODEL") or DEFAULT_MODEL, env.get("OPENAI_BASE_URL") or "https://api.openai.com",
                         max_calls=int(env.get("OPENAI_MAX_CALLS") or "150"))
        _log(f"on (model {v.model})")
        return cls(v, on_event)

    def wait(self):
        """Until every queued stoppage has been answered (recordings and tests)."""
        self._q.join()

    def wait_briefly(self, seconds):
        """At the end of a match: give the last answers a moment to arrive."""
        end = time.monotonic() + seconds
        while self._waiting and time.monotonic() < end:
            time.sleep(0.2)

    def status(self):
        """For the website: what can be bet on, whether a set piece is going on right now, and from which moment on the
        event list is still incomplete (`waiting`, same clock as the event times passed to on_event)."""
        with self._wlock:
            waiting = min(self._waiting.values(), default=None)
        v = self.vision
        usable = v is not None and v.calls < getattr(v, "max_calls", 1e9) - 5
        return {"markets": list(BETS) if usable else [], "busy": waiting is not None or self.finder.busy(), "waiting": waiting}

    def ball(self, t, xy, players=None):
        self.finder.ball(t, xy, players)

    def update(self, t, reading, snap, frame=None, skip=False, home_attacks_right=None):
        stop = self.finder.update(t, reading, snap, frame if self.vision else None, skip)
        here = {"minute": snap.get("minute"), "clock": snap.get("clock"), "score": tuple(snap.get("score") or (0, 0))}
        if self.finder.gap is not None:
            at, self.finder.gap = self.finder.gap, None
            if snap.get("phase") not in ("pre_match", "full_time"):
                self._unknown({**here, "start": at}, BETS, "the picture was lost")
        for o in self.finder.loose_throws(t):
            if snap.get("phase") not in ("pre_match", "full_time") and not skip:
                self._send({**here, "start": o["start"]}, "throw_in", o["team"], "minimap", 1.0)
        if stop is None:
            return None
        stop["home_attacks_right"] = home_attacks_right
        what = self.triage(stop)
        stop["triage"] = what
        if what == "corner":
            self._emit(stop, "corner", "minimap", 1.0)
        elif what == "throw_in":
            self._send(stop, "throw_in", stop["throw"]["team"], "minimap", 1.0)
        elif what == "ask" and self.vision:
            with self._wlock:
                self._waiting[id(stop)] = stop["start"]
            try:
                self._q.put_nowait(stop)
            except queue.Full:
                _log("busy, skipped one stoppage")
                self._unknown(stop, self.possible(stop), "too many at once")
                self._answered(stop)
        elif what == "ask":
            self._unknown(stop, self.possible(stop), "no image model")
        elif not stop["skip"] and not stop["warming"] and not self.goal_in(stop) and stop["duration"] >= 1.5:
            self._unknown(stop, BETS if stop["duration"] > MAX_STOP_S else ("throw_in", "free_kick"), "too short or too long to judge")
        return stop

    def _answered(self, stop):
        with self._wlock:
            self._waiting.pop(id(stop), None)

    @staticmethod
    def goal_in(s):
        return any(a > b for a, b in zip(s["score"], s["score_before"]))

    @staticmethod
    def possible(s):
        """What a stoppage that nobody could name may have been."""
        b = s["ball_before"]
        return ("throw_in", "free_kick") if b is not None and 0.25 < b[0] < 0.75 else BETS

    @staticmethod
    def triage(s):
        """'ignore' | 'corner' or 'throw_in' (sure, from the minimap) | 'ask' (send to the image model)"""
        if s["skip"] or s["duration"] > MAX_STOP_S or SetPieces.goal_in(s):
            return "ignore"
        if s["throw"] and not s["arc"] and (s["throw"]["team"] or s["duration"] < MIN_STOP_S):
            return "throw_in"                           # without a team the pictures are asked who took it
        if s["duration"] < MIN_STOP_S:
            return "ignore"
        return "corner" if s["arc"] else "ask"

    @staticmethod
    def accept(s, answer):
        """The image model's answer, checked against the ball. Returns 'corner', 'offside', 'throw_in', 'free_kick' or None."""
        if s["throw"]:
            return "throw_in"                           # the minimap showed it; the model is only asked whose it was
        kind = answer["kind"]
        if kind not in BETS + ("offside",) or answer["confidence"] < MIN_CONFIDENCE:
            return None
        b = s["ball_before"]
        if kind == "corner" and b is not None and 0.25 < b[0] < 0.75:
            return None                                 # the ball was nowhere near a goal line
        return kind

    def _run(self):
        while True:
            s = self._q.get()
            try:
                ans = self.vision.classify(s["shots"], s["duration"], ball_hint(s["ball_before"]))
                kind = self.accept(s, ans)
                _log(f"{s['minute']} stoppage -> {ans['kind']} ({ans['confidence']})"
                     + ("" if kind or ans["kind"] not in BETS + ("offside",) else ", not accepted")
                     + f" [{self.vision.tokens_in} tokens in, {self.vision.tokens_out} out so far]")
                self._decide(s, kind, ans)
            except Exception as e:                      # must never take the worker down
                self.errors += 1
                _log(f"{s['minute']} stoppage -> no answer ({e})")
                self._unknown(s, ("throw_in",) if s["throw"] else self.possible(s), "no answer")
            finally:
                self._answered(s)                       # after the event is in the list, never before
                self._q.task_done()

    def _decide(self, s, kind, ans):
        sure, said = ans["confidence"] >= SURE, ans.get("team")
        if kind in ("corner", "offside"):
            self._emit(s, kind, "image_model", ans["confidence"], ans["reason"], () if sure else self.possible(s))
        elif kind in ("throw_in", "free_kick"):
            # the model mixes the two teams up even when it is sure of itself, so the minimap has to agree
            self._send(s, kind, said if said and said == s["taker"] else None, "image_model", ans["confidence"], ans["reason"],
                       () if sure or s["throw"] else self.possible(s))
        elif ans["kind"] not in ("goal_kick", "penalty", "goal") or not sure:
            self._unknown(s, self.possible(s), ans["reason"])   # "substitution" hides how play restarted

    def _unknown(self, s, maybe, reason):
        self._send(s, "set_piece_unknown", None, "none", 0.0, reason, maybe)

    def _emit(self, s, kind, source, confidence, reason=None, maybe=()):
        # a corner: the end the ball went out at. An offside: the free kick is taken where the player was offside.
        order = (s["arc"], s["ball_before"], s["ball_restart"]) if kind == "corner" else (s["ball_restart"], s["ball_before"])
        spot = next((b for b in order if b is not None), None)
        team = attacking_team(spot[0] if spot else None, s["home_attacks_right"])
        self._send(s, kind, team, source, confidence, reason, maybe)

    def _send(self, s, kind, team, source, confidence, reason=None, maybe=()):
        ev = {"event": kind, "team": team,
              "minute": s["minute"], "clock": s["clock"], "score": f"{s['score'][0]}-{s['score'][1]}",
              "time": s["start"], "source": source, "confidence": confidence}
        if reason:
            ev["reason"] = reason
        if maybe:
            ev["maybe"] = list(maybe)
        if self.on_event:
            self.on_event(ev)
