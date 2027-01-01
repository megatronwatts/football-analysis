"""RunPod GPU worker.

Pi --(WebSocket, JPEG frames)--> /ingest
    -> YOLO tracking on every frame        -> annotated MJPEG at /stream.mjpg
    -> scoreboard OCR + minimap (no AI image model) -> goals / periods / full time at /events and /state
    -> corners and offsides: minimap first, a cheap OpenAI image model when that is not enough (gpu/set_pieces.py)
    -> each goal is re-checked by a Gemini image model (gpu/goal_check.py) when GEMINI_API_KEY is set on RunPod

Run:  uvicorn gpu.worker:app --host 0.0.0.0 --port 8000
"""
import asyncio
import os
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analytics import AttackDirection  # noqa: E402
from match_clock import MatchTracker  # noqa: E402
from match_stats import MatchStats  # noqa: E402
from minimap import read_minimap  # noqa: E402
from minimap_tracker import MinimapTracker  # noqa: E402
from scoreboard_ocr import ScoreboardReader  # noqa: E402
from team_ocr import TeamReader, TeamTracker  # noqa: E402
from gpu.goal_check import GoalChecker  # noqa: E402
from gpu.set_pieces import SetPieces  # noqa: E402

YOLO_PATH = os.environ.get("YOLO_PATH", str(ROOT / "best.pt"))
ANNOTATED_STREAM = os.environ.get("ANNOTATED_STREAM", "1") == "1"            # 0 = send data only, no video out of the pod
WORKER_TOKEN = os.environ.get("WORKER_TOKEN", "")            # this device's own token, derived by the API
RESULTS_URL = os.environ.get("RESULTS_URL", "")              # backend endpoint that stores the match summary before the pod stops
DONE_URL = os.environ.get("DONE_URL", "")                    # backend endpoint that stops this pod (the RunPod key never reaches the pod)
FULL_TIME_STOP_SECONDS = float(os.environ.get("FULL_TIME_STOP_SECONDS", "300"))  # stop the pod this long after full time; 0 disables
OCR_EVERY = float(os.environ.get("OCR_EVERY", "0.5"))        # seconds between scoreboard reads (~5 ms each on CPU)
JPEG_QUALITY = int(os.environ.get("OUT_JPEG_QUALITY", "75"))
OUT_WIDTH = int(os.environ.get("OUT_WIDTH", "0"))            # shrink the viewers' video to this width; 0 = as captured
OUT_FPS = float(os.environ.get("OUT_FPS", "0"))              # cap the viewers' video frame rate; 0 = every frame
YOLO_CONF = float(os.environ.get("YOLO_CONF", "0.3"))        # 0.1 picks up crowd/staff as referees on game footage
DEVICE = os.environ.get("YOLO_DEVICE", "0")                  # "0" = first CUDA GPU, "cpu" for testing
YOLO_ENABLED = os.environ.get("YOLO_ENABLED", "1") == "1"    # 0 = no YOLO: all stats still work (they come from the minimap)
ANALYTICS_HZ = float(os.environ.get("ANALYTICS_HZ", "10"))   # minimap tracking + stats updates per second
VIEW_SECRET = os.environ.get("VIEW_SECRET", "")              # set by the API server; empty = viewer URLs are open (local testing)
DEVICE_ID = os.environ.get("DEVICE_ID", "")                  # which device this pod serves (tags the saved summary)

RUN_ID = os.urandom(6).hex()

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Shared:
    """Latest-frame slots shared between the async server and the worker threads."""

    def __init__(self):
        self.lock = threading.Lock()
        self.raw = None            # latest decoded frame (BGR)
        self.raw_id = 0
        self.annotated = None      # latest annotated JPEG bytes
        self.last_frame_at = 0.0
        self.started_at = None     # monotonic time of first frame (video clock for events)
        self.event_queue = []      # events not yet pushed to websocket clients
        self.stats = None          # MatchStats (owned by analytics_loop)
        self.mm_tracker = None
        self.full_time_at = None
        self.results_sent = False
        self.hud = False           # minimap currently visible (set by the tracking loop)
        self.scoreboard = None     # latest scoreboard reading
        self.active = False        # match tracker says live play (analysis on)
        self.period_changes = 0    # bumped at each period start (attack direction resets)
        self.state = {"ready": False, "stream_live": False, "players": 0, "referees": 0,
                      "ball": None, "players_xy": [], "score": None, "home_team": None, "away_team": None, "clock": None,
                      "minute": None, "added": None, "events": [], "fps": 0.0,
                      "play_state": "stopped", "phase": "pre_match", "period": 0, "period_name": None, "analysis_active": False,
                      "possession": None, "pressure": 0.0, "shot_likelihood": None, "stats": None,
                      "minimap": {"home": [], "away": [], "ball": None}, "home_attacks_right": None}


S = Shared()
event_clients: set = set()
CHECKER = GoalChecker()          # replaced at startup by GoalChecker.from_env (off unless GEMINI_API_KEY is set on RunPod)
SET_PIECES = SetPieces()         # replaced at startup by SetPieces.from_env (offsides need OPENAI_API_KEY)


def latest_frame():
    with S.lock:
        return None if S.raw is None else S.raw.copy()


def store_goal_check(event, result):
    """Attach Gemini's answer to the goal event and tell the viewers. The score and events are never changed."""
    with S.lock:
        event["check"] = result
        S.event_queue.append({"event": "goal_check", "time": event.get("time"), "team": event.get("team"),
                              "score": event.get("score"), **result})


def add_set_piece(event):
    """A corner, throw-in, free kick or offside, reported when play restarts (or when the image model answers)."""
    event["time"] = round(event["time"] - (S.started_at or 0), 1)
    event["timestamp"] = fmt(event["time"])
    with S.lock:
        S.state["events"].append(event)
        S.event_queue.append(event)


def view_ok(vt):
    """Viewer token from the API server: base64url(json{dev, exp}).base64url(hmac-sha256) signed with VIEW_SECRET."""
    if not VIEW_SECRET:
        return True
    import base64
    import hashlib
    import hmac
    import json as _json
    try:
        body, sig = vt.split(".")
        good = base64.urlsafe_b64encode(hmac.new(VIEW_SECRET.encode(), body.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
        if not hmac.compare_digest(sig, good):
            return False
        p = _json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception:
        return False
    return p.get("kind") == "view" and p.get("exp", 0) > time.time() and (not DEVICE_ID or p.get("dev") == DEVICE_ID)


def need_view(vt):
    if not view_ok(vt):
        raise HTTPException(401, "view token missing or expired")


def fmt(t):
    return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}"


MATCH_KEYS = ("phase", "period", "period_name", "analysis_active", "score", "clock", "minute", "added")


def match_loop():
    """Scoreboard OCR + minimap -> goals, periods, full time. Own thread, so a slow YOLO never delays it."""
    match, reader = MatchTracker(), ScoreboardReader()
    team_reader, teams = TeamReader(), TeamTracker()      # team codes from the same scoreboard, smoothed across reads
    last_id = 0
    while True:
        time.sleep(OCR_EVERY)
        with S.lock:
            frame, fid = S.raw, S.raw_id
            live = time.time() - S.last_frame_at < 5
        if frame is None or fid == last_id or not live:
            continue
        last_id = fid
        hud = S.hud                                   # minimap visibility from analytics_loop (no second read)
        reading = reader.read(frame)
        try:
            if reading.get("visible"):
                teams.update(team_reader.read(frame))
            team_state = teams.state()
        except Exception as e:                          # team names are extra: never let them break goals / clock
            print(f"[teams] {type(e).__name__}: {e}", flush=True)
            team_state = None
        now = time.monotonic()
        new_events = match.update(now, hud, reading)
        for e in new_events:
            e["time"] = round(e["time"] - (S.started_at or 0), 1)   # seconds since the stream began
            e["timestamp"] = fmt(e["time"])
        snap = match.snapshot()
        with S.lock:
            S.scoreboard = reading
            S.active = snap["analysis_active"]
            if any(e["event"] == "period_start" for e in new_events):
                S.period_changes += 1                               # teams change ends every period
            S.state.update(**{k: snap[k] for k in MATCH_KEYS})
            if team_state:
                S.state["home_team"] = team_state["home"] if team_state["home"]["locked"] else None
                S.state["away_team"] = team_state["away"] if team_state["away"]["locked"] else None
            S.state["events"] += new_events
            S.event_queue += new_events
            if match.phase == "full_time" and S.full_time_at is None:
                S.full_time_at = time.time()
        for e in new_events:
            CHECKER.submit(e, latest_frame)        # no-op unless the re-check is on; never blocks this loop
        try:
            SET_PIECES.update(now, reading, snap, frame, home_attacks_right=S.state["home_attacks_right"],
                              skip=any(e["event"] in ("period_end", "period_start", "full_time") for e in new_events))
        except Exception as e:                          # extra too: goals and the clock must keep going
            print(f"set pieces: {type(e).__name__}: {e}", flush=True)


def analytics_loop():
    """Minimap -> tracked players (ids, velocities) -> possession, pressure, pressing, shape, passes, momentum.
    CPU only (~5-10 ms per update), independent of YOLO."""
    period = AttackDirection()
    track, stats = MinimapTracker(), MatchStats()
    S.mm_tracker, S.stats = track, stats
    seen_changes, last_id = 0, 0
    while True:
        time.sleep(1.0 / ANALYTICS_HZ)
        with S.lock:
            frame, fid, active, changes = S.raw, S.raw_id, S.active, S.period_changes
        if frame is None or fid == last_id:
            continue
        last_id = fid
        if changes != seen_changes:                  # new period: teams swap ends, track ids restart
            seen_changes = changes
            period.reset()
            track.reset()
        mm = read_minimap(frame)
        t = time.monotonic()
        if mm["visible"]:
            period.update(mm)
            if mm["ball"] is not None:
                SET_PIECES.ball(t, mm["ball"], mm)
        if not (active and mm["visible"]):
            with S.lock:
                S.hud = mm["visible"]
                S.state.update(play_state="playing" if mm["visible"] else "stopped")
            continue
        tr = track.update(t, mm)
        har = period.attacks_right("home")
        new = stats.update(t, tr, har)
        for e in new:
            e["time"] = round(e["time"] - (S.started_at or 0), 1)
            e["timestamp"] = fmt(e["time"])
        snap = stats.snapshot
        public = [e for e in new if e["event"] not in ("pass", "turnover")]   # frequent ones go into the totals only
        with S.lock:
            S.hud = True
            S.state.update(play_state="playing", possession=snap["possession"], pressure=snap["pressure_on_ball"],
                           shot_likelihood=snap["shot_likelihood"], home_attacks_right=har,
                           stats={k: snap[k] for k in ("ball_zone", "nearest_defender_m", "pressing", "shape",
                                                       "momentum", "players_tracked", "carrier_id")},
                           minimap={team: [{"id": p["id"], "x": round(float(p["pos"][0]), 1), "y": round(float(p["pos"][1]), 1),
                                            "vx": round(float(p["vel"][0]), 1), "vy": round(float(p["vel"][1]), 1)}
                                           for p in tr[team]] for team in ("home", "away")}
                           | {"ball": None if tr["ball"] is None else [round(float(v), 1) for v in tr["ball"]],
                              "units": "metres"})
            S.state["events"] += public
            S.event_queue += public


def tracking_loop():
    """YOLO boxes on the broadcast picture, only for the annotated video stream (stats do not need it)."""
    tracker = None
    if YOLO_ENABLED:
        from trackers import Tracker
        device = DEVICE if DEVICE == "cpu" else int(DEVICE)
        tracker = Tracker(YOLO_PATH, device=device, conf=YOLO_CONF)
    S.state["ready"] = True
    last_id, frames, t0, next_out = 0, 0, time.time(), 0.0
    while True:
        with S.lock:
            frame, fid, active = S.raw, S.raw_id, S.active and S.hud
        if frame is None or fid == last_id:
            time.sleep(0.005)
            continue
        last_id = fid
        ball, players_xy, tracks = None, [], None
        if active and tracker is not None:
            tracks = tracker.track_frame(frame)
            for b in tracks["ball"].values():
                x1, y1, x2, y2 = b["bbox"]
                ball = [(x1 + x2) / 2, (y1 + y2) / 2]
            players_xy = [[(p["bbox"][0] + p["bbox"][2]) / 2, p["bbox"][3]] for p in tracks["players"].values()]
        jpg = None
        if ANNOTATED_STREAM and time.time() >= next_out:
            next_out = time.time() + (1 / OUT_FPS if OUT_FPS > 0 else 0)
            out = tracker.draw_frame(frame, tracks) if tracks else frame
            if 0 < OUT_WIDTH < out.shape[1]:
                out = cv2.resize(out, (OUT_WIDTH, round(out.shape[0] * OUT_WIDTH / out.shape[1])), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            jpg = buf.tobytes() if ok else None
        with S.lock:
            if jpg:
                S.annotated = jpg
            S.state.update(players=len(tracks["players"]) if tracks else 0,
                           referees=len(tracks["referees"]) if tracks else 0,
                           ball=ball, players_xy=players_xy)
        frames += 1
        if time.time() - t0 >= 2:
            S.state["fps"] = round(frames / (time.time() - t0), 1)
            frames, t0 = 0, time.time()


def set_piece_status():
    """What the website needs before it takes or decides a bet on a corner, throw-in or free kick. Times are in seconds since
    the stream began, like the event times; `run` changes when the worker restarts and the times start again."""
    st = SET_PIECES.status()
    zero = S.started_at or 0
    return {"run": RUN_ID, "markets": st["markets"] if S.started_at else [], "busy": st["busy"],
            "now": round(time.monotonic() - zero, 1) if S.started_at else 0,
            "waiting": None if st["waiting"] is None else round(st["waiting"] - zero, 1)}


def match_summary():
    pieces = set_piece_status()           # before the events are read: an answer that arrives in between is then in the list
    with S.lock:
        st = S.state
        out = {"device_id": DEVICE_ID, "score": st["score"], "home_team": st["home_team"], "away_team": st["away_team"],
               "clock": st["clock"], "minute": st["minute"],
               "events": list(st["events"]), "set_pieces": pieces}
        if S.stats is not None:
            out["stats"] = S.stats.summary(S.mm_tracker)
        return out


def post_results(attempts=6):
    """Send the match summary to the backend so it survives the pod stopping (the pod's memory is lost).
    Retries with a growing pause: a free-tier API that was asleep needs about a minute to wake.
    Returns True once it is stored (or was already). Nothing is sent if no picture ever arrived."""
    if S.results_sent:
        return True
    if not RESULTS_URL or S.started_at is None:
        return False
    import json as _json
    import urllib.request
    SET_PIECES.wait_briefly(20)           # bets may depend on the last answers
    body = _json.dumps(match_summary()).encode()
    for i in range(attempts):
        req = urllib.request.Request(RESULTS_URL, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "X-Worker-Token": WORKER_TOKEN})
        try:
            urllib.request.urlopen(req, timeout=30).read()
            S.results_sent = True
            return True
        except Exception as e:
            print(f"could not post results (try {i + 1}/{attempts}): {e}", flush=True)
            if i + 1 < attempts:
                time.sleep(min(5 * 2 ** i, 30))
    return False


def request_stop():
    """Ask the backend to stop this pod. It holds the RunPod key; the pod holds none."""
    import json as _json
    import urllib.request
    if not DONE_URL:
        print("done, but DONE_URL is not set; the pod keeps running until the backend stops it", flush=True)
        return
    req = urllib.request.Request(DONE_URL, data=_json.dumps({"device_id": DEVICE_ID}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Worker-Token": WORKER_TOKEN})
    urllib.request.urlopen(req, timeout=30).read()


def idle_watchdog():
    """Spin down when the Pi stops streaming (or never started) for IDLE_STOP_SECONDS."""
    idle_limit = float(os.environ.get("IDLE_STOP_SECONDS", "120"))
    first_frame_limit = float(os.environ.get("FIRST_FRAME_TIMEOUT", "900"))
    booted = time.time()
    while True:
        time.sleep(10)
        if not S.state["ready"]:
            booted = time.time()          # don't count model loading time
            continue
        if S.started_at is None:
            idle = time.time() - booted > first_frame_limit
        else:
            idle = time.time() - S.last_frame_at > idle_limit
        after_whistle = (FULL_TIME_STOP_SECONDS > 0 and S.full_time_at is not None
                         and time.time() - S.full_time_at > FULL_TIME_STOP_SECONDS)
        if after_whistle:
            print("full time reached; stopping pod", flush=True)
            post_results()
            try:
                request_stop()
            except Exception as e:
                print("stop failed:", e, flush=True)
            time.sleep(60)
            continue
        if idle and idle_limit > 0:
            print("no stream; stopping pod", flush=True)
            post_results()
            try:
                request_stop()
            except Exception as e:
                print("stop failed:", e, flush=True)
            time.sleep(60)


async def push_events():
    while True:
        await asyncio.sleep(0.5)
        with S.lock:
            pending, S.event_queue = S.event_queue, []
        for e in pending:
            for ws in list(event_clients):
                try:
                    await ws.send_json(e)
                except Exception:
                    event_clients.discard(ws)


@app.on_event("startup")
async def startup():
    global CHECKER, SET_PIECES
    CHECKER = GoalChecker.from_env(on_result=store_goal_check)
    SET_PIECES = SetPieces.from_env(on_event=add_set_piece)
    threading.Thread(target=tracking_loop, daemon=True).start()
    threading.Thread(target=match_loop, daemon=True).start()
    threading.Thread(target=analytics_loop, daemon=True).start()
    threading.Thread(target=idle_watchdog, daemon=True).start()
    asyncio.create_task(push_events())


def stream_live():
    return time.time() - S.last_frame_at < 5


@app.get("/health")
def health():
    return {"ok": True, "ready": S.state["ready"], "stream_live": stream_live()}


@app.post("/finish")
def finish(x_worker_token: str = Header("")):
    """Called by the API on End Stream, before it stops the pod: store the summary now."""
    if not WORKER_TOKEN or x_worker_token != WORKER_TOKEN:
        raise HTTPException(401, "bad worker token")
    return {"saved": post_results(attempts=2)}


@app.get("/summary")
def summary(vt: str = Query("")):
    need_view(vt)
    return JSONResponse(match_summary())


@app.get("/state")
def state(vt: str = Query("")):
    need_view(vt)
    S.state["stream_live"] = stream_live()
    pieces = set_piece_status()           # before the events are read, see match_summary
    with S.lock:
        return JSONResponse({**S.state, "set_pieces": pieces})


@app.websocket("/ingest")
async def ingest(ws: WebSocket, token: str = Query("")):
    if WORKER_TOKEN and token != WORKER_TOKEN:
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        while True:
            data = await ws.receive_bytes()
            frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                continue
            with S.lock:
                if S.started_at is None:
                    S.started_at = time.monotonic()
                S.raw, S.last_frame_at = frame, time.time()
                S.raw_id += 1
    except WebSocketDisconnect:
        pass


@app.websocket("/events")
async def events(ws: WebSocket, vt: str = Query("")):
    if not view_ok(vt):
        await ws.close(code=4401)
        return
    await ws.accept()
    event_clients.add(ws)
    await ws.send_json({"event": "hello", "history": S.state["events"]})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        event_clients.discard(ws)


@app.get("/stream.mjpg")
async def stream(vt: str = Query("")):
    need_view(vt)
    async def gen():
        last = None
        while True:
            jpg = S.annotated
            if jpg is not None and jpg is not last:
                last = jpg
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
            await asyncio.sleep(0.005)      # short, so a 30 fps source is not thinned out
    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")
