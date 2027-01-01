"""Pi 5 streamer: capture HDMI once, encode JPEG once, fan the same bytes out to:
  1. the GPU worker (RunPod) over WebSocket   - started only when a video signal is present
  2. a local MJPEG URL served by the Pi       - http://<pi>:8090/stream.mjpg  (live immediately, even while the pod boots)
  3. optional mirror URLs (ws://...)          - your own server later; a slow/down mirror never blocks 1 or 2
Does no analysis. Config: pi/config.json (see config.example.json). Test on any machine with --source <video file>.
    python pi/stream.py
    python pi/stream.py --source input_videos/video.mp4 --ws ws://localhost:8000/ingest
"""
import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
from websockets.sync.client import connect

HERE = Path(__file__).resolve().parent


def load_config(path):
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------- GPU endpoint (spin up the pod)

def resolve_ws_url(cfg):
    """Ask the API server where this device's GPU worker is (it creates/starts the pod). Blocks until it is up.
    Returns (ws_url, worker_token)."""
    if cfg.get("ws_url"):
        return cfg["ws_url"], cfg.get("worker_token", "")
    if cfg.get("runpod_api_key") and cfg.get("runpod_pod_id"):
        return resolve_direct(cfg), cfg.get("worker_token", "")
    req = urllib.request.Request(
        cfg["backend_url"].rstrip("/") + "/api/device/endpoint",
        headers={"X-Device-Id": cfg["device_id"],
                 "X-Device-Secret": cfg.get("device_secret") or cfg.get("device_password", "")},
    )
    idle_noted = False
    while True:
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.load(r)
            if data.get("status") == "ready":
                # testing with the worker on the same network: send the video there directly, not over the internet
                return cfg.get("local_worker_ws") or data["ws_url"], data.get("worker_token", "")
            if data.get("status") == "unregistered":
                print("this box is not registered yet: add it on the website (My devices -> Register)", flush=True)
                time.sleep(25)
            elif data.get("status") == "idle":
                cfg["_rewind"] = True                # a test video starts from the beginning at the next Go Live
                if not idle_noted:
                    print("waiting for Go Live on the website (no GPU is started until then)", flush=True)
                    idle_noted = True
                time.sleep(3)
            else:
                print(f"GPU {data.get('status')}... waiting", flush=True)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            print(f"API server said {e.code}: {detail}; retrying", flush=True)
            if e.code == 401:
                time.sleep(25)                       # wrong id/password: don't hammer the login limiter
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"API server unreachable ({e}); retrying", flush=True)
        time.sleep(5)


def _runpod(cfg, method, path):
    req = urllib.request.Request(
        "https://rest.runpod.io/v1" + path, method=method,
        headers={"Authorization": "Bearer " + cfg["runpod_api_key"]},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read()
    return json.loads(body) if body else {}


def resolve_direct(cfg):
    """No backend: the Pi starts the RunPod pod itself, then waits for the worker to be healthy.
    Note: this puts your RunPod API key on the Pi. Prefer the backend for anything you hand to other people."""
    pod_id, port = cfg["runpod_pod_id"], cfg.get("worker_port", 8000)
    base = f"https://{pod_id}-{port}.proxy.runpod.net"
    started = False
    while True:
        try:
            if _runpod(cfg, "GET", f"/pods/{pod_id}").get("desiredStatus") != "RUNNING":
                if not started:
                    print("starting RunPod pod...", flush=True)
                    _runpod(cfg, "POST", f"/pods/{pod_id}/start")
                    started = True
            else:
                with urllib.request.urlopen(base + "/health", timeout=8) as r:
                    if json.load(r).get("ready"):
                        return base.replace("https://", "wss://") + "/ingest"
                print("pod up, worker loading model...", flush=True)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"waiting for pod ({e})", flush=True)
        time.sleep(5)


# ---------------------------------------------------------------- heartbeat to the website

def heartbeat_loop(cfg, latest):
    """Tell the website this box is online and whether it sees a picture (the set-up page waits for this).
    Every 20 s; a failure just means try again, the stream does not depend on it."""
    url = cfg["backend_url"].rstrip("/") + "/api/device/heartbeat"
    headers = {"Content-Type": "application/json", "X-Device-Id": cfg["device_id"],
               "X-Device-Secret": cfg.get("device_secret") or cfg.get("device_password", "")}
    every, last_note = cfg.get("heartbeat_s", 20), None
    about = {k: cfg[k] for k in ("version", "can") if k in cfg}      # set by fastbox.py, which carries out what the website asks
    while True:
        try:
            req = urllib.request.Request(url, data=json.dumps({"signal": bool(latest.signal), **about}).encode(),
                                         headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=20) as r:
                answer = json.load(r)
                note = "ok" if answer.get("ok") else "unexpected answer"
                if about and answer.get("command") in ("restart", "update"):
                    print("command:", answer["command"], flush=True)
        except urllib.error.HTTPError as e:
            note = f"website said {e.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            note = f"website unreachable ({e})"
        if note != last_note:                         # log changes only
            print("heartbeat:", note, flush=True)
            last_note = note
        time.sleep(every)


# ---------------------------------------------------------------- shared latest frame

class Latest:
    """Newest JPEG + a sequence number; consumers wait for a new one and always skip to the newest."""

    def __init__(self):
        self.cond = threading.Condition()
        self.jpeg, self.seq = None, 0
        self.rewind = False          # ask capture_loop to restart a video file (ignored for a capture card)
        self.signal = False          # is there a real picture (HDMI source on), not black / no-signal

    def put(self, jpeg, signal):
        with self.cond:
            self.jpeg, self.seq, self.signal = jpeg, self.seq + 1, signal
            self.cond.notify_all()

    def wait_new(self, last_seq, timeout=2.0):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != last_seq, timeout)
            return self.jpeg, self.seq


# ---------------------------------------------------------------- capture

def usb_capture_index():
    """Number of the first USB video device (the capture card), or None. The Pi's own /dev/video* nodes (decoder,
    camera processor) are not on USB, so they are never picked. index 0 is a card's picture node, 1 its metadata."""
    found = []
    for d in Path("/sys/class/video4linux").glob("video*"):
        try:
            if "/usb" in str(d.resolve()) and (d / "index").read_text().strip() == "0":
                found.append(int(d.name[5:]))
        except (OSError, ValueError):
            pass
    return min(found) if found else None


def pick_source(cfg):
    """Returns (source, is_fallback). With "source": "auto", use the capture card if one is plugged in, else the
    video file in "fallback_source". For testing only: viewers cannot tell the file from a live game, so leave
    fallback_source empty on boxes given to users."""
    source = cfg.get("source", 0)
    if source != "auto":
        return source, False
    card = usb_capture_index()
    if card is not None:
        return card, False
    if cfg.get("fallback_source"):
        return str(HERE / cfg["fallback_source"]), True      # an absolute path stays as it is
    raise RuntimeError("no USB capture card found")


def open_source(source, width, height, fps):
    if isinstance(source, str) and source.isdigit():
        source = int(source)
    if isinstance(source, int):
        cap = cv2.VideoCapture(source, cv2.CAP_V4L2) if sys.platform.startswith("linux") else cv2.VideoCapture(source)
        # UVC capture cards give MJPG at 720p/1080p; raw YUYV is limited by USB bandwidth.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    else:
        cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"cannot open video source {source!r}")
    return cap


def has_signal(frame, min_std=6.0):
    """Capture cards return a flat black/blue frame when the console is off or HDCP blocks the picture."""
    small = cv2.cvtColor(cv2.resize(frame, (64, 36)), cv2.COLOR_BGR2GRAY)
    return float(small.std()) > min_std


def capture_loop(cfg, latest):
    width, height, fps = cfg.get("width", 1280), cfg.get("height", 720), cfg.get("fps", 15)
    quality = cfg.get("jpeg_quality", 70)
    interval = 1.0 / fps
    while True:
        try:
            source, fallback = pick_source(cfg)
            cap = open_source(source, width, height, fps)
        except RuntimeError as e:
            print(f"{e}; retrying in 3s", flush=True)
            latest.put(None, False)
            time.sleep(3)
            continue
        is_file = not str(source).isdigit()
        print(f"video source: {source}" + (" (no capture card, playing the test video)" if fallback else ""), flush=True)
        try:
            next_t, n = time.time(), 0
            # a video file is read frame by frame, so skip frames to play at real speed
            skip = max(int(round((cap.get(cv2.CAP_PROP_FPS) or fps) / fps)) - 1, 0) if is_file else 0
            while True:
                if latest.rewind:
                    latest.rewind = False
                    if is_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        print("test video restarted from the beginning", flush=True)
                ok, frame = cap.read()
                if not ok:
                    if is_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)   # loop test files
                        continue
                    raise RuntimeError("capture read failed")
                for _ in range(skip):
                    cap.grab()
                if frame.shape[1] != width:
                    frame = cv2.resize(frame, (width, height))
                n += 1
                if fallback and n % (fps * 3) == 0 and usb_capture_index() is not None:
                    raise RuntimeError("capture card plugged in, switching to it")
                sig = has_signal(frame) if n % 5 == 1 else latest.signal
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])   # the one and only encode
                latest.put(buf.tobytes(), sig)
                next_t += interval
                time.sleep(max(0.0, next_t - time.time()))
        except Exception as e:
            print(f"capture error: {e}; reopening in 3s", flush=True)
            latest.put(None, False)
            time.sleep(3)
        finally:
            cap.release()


# ---------------------------------------------------------------- output 1: GPU worker

def gpu_sender(cfg, latest):
    """Waits for a stable video signal, spins up the pod, streams. Stops sending when the signal is gone so the
    worker's idle watchdog can shut the pod down."""
    start_after = cfg.get("signal_start_after_s", 5)
    lost_after = cfg.get("signal_lost_after_s", 20)
    while True:
        since = None
        while since is None or time.time() - since < start_after:          # need `start_after` s of picture
            jpeg, _ = latest.wait_new(-1, 1.0)
            time.sleep(0.2)
            since = (since or time.time()) if (jpeg and latest.signal) else None
        print("video signal present -> starting GPU", flush=True)
        ws_url, token = resolve_ws_url(cfg)
        if token:
            ws_url += ("&" if "?" in ws_url else "?") + "token=" + token
        try:
            print("connecting to", ws_url.split("?")[0], flush=True)
            with connect(ws_url, max_size=None, open_timeout=30) as ws:
                print("streaming to GPU", flush=True)
                if cfg.pop("_rewind", False):
                    latest.rewind = True
                seq, no_signal_since = -1, None
                while True:
                    jpeg, seq = latest.wait_new(seq)
                    if not jpeg:
                        continue
                    if latest.signal:
                        no_signal_since = None
                        ws.send(jpeg)
                    else:
                        no_signal_since = no_signal_since or time.time()
                        if time.time() - no_signal_since > lost_after:
                            print("video signal lost; closing GPU stream", flush=True)
                            break
        except Exception as e:
            print(f"GPU stream error: {e}; retrying in 3s", flush=True)
            time.sleep(3)


# ---------------------------------------------------------------- output 2: local MJPEG URL

def serve_local(latest, port):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/stream.mjpg"):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                seq = -1
                try:
                    while True:
                        jpeg, seq = latest.wait_new(seq, 5.0)
                        if jpeg:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                             + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
            elif self.path.startswith("/latest.jpg"):
                jpeg, _ = latest.wait_new(-1, 2.0)
                self.send_response(200 if jpeg else 503)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(jpeg or b"")
            elif self.path.startswith("/health"):
                body = json.dumps({"ok": True, "frames": latest.seq, "signal": latest.signal}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"local stream: http://localhost:{port}/stream.mjpg", flush=True)


# ---------------------------------------------------------------- output 3: optional mirror push

def mirror_sender(url, latest):
    """Pushes the same JPEGs to another ws:// endpoint (your website's ingest later). Own thread + reconnect, and it
    only ever sends the newest frame, so a slow link drops frames instead of delaying the GPU stream."""
    while True:
        try:
            with connect(url, max_size=None, open_timeout=15) as ws:
                print("mirror connected:", url.split("?")[0], flush=True)
                seq = -1
                while True:
                    jpeg, seq = latest.wait_new(seq)
                    if jpeg:
                        ws.send(jpeg)
        except Exception as e:
            print(f"mirror {url.split('?')[0]} error: {e}; retrying in 5s", flush=True)
            time.sleep(5)


def run(cfg):
    latest = Latest()
    threading.Thread(target=capture_loop, args=(cfg, latest), daemon=True).start()
    if cfg.get("local_port", 8090):
        serve_local(latest, cfg.get("local_port", 8090))
    if cfg.get("backend_url") and cfg.get("device_id"):
        threading.Thread(target=heartbeat_loop, args=(cfg, latest), daemon=True).start()
    for url in cfg.get("mirror_urls", []):
        threading.Thread(target=mirror_sender, args=(url, latest), daemon=True).start()
    if cfg.get("backend_url") or cfg.get("ws_url") or cfg.get("runpod_pod_id"):
        gpu_sender(cfg, latest)                       # blocks forever
    else:
        print("no GPU target configured: serving the local stream only", flush=True)
        while True:
            time.sleep(60)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--source", help="/dev/video index (0) or video file path")
    ap.add_argument("--ws", help="skip the backend and stream straight to this ws:// URL")
    ap.add_argument("--port", type=int, help="local MJPEG port (default 8090)")
    ap.add_argument("--mirror", action="append", help="extra ws:// URL to push the same frames to (repeatable)")
    args = ap.parse_args()
    try:
        cfg = load_config(args.config)
    except FileNotFoundError:
        cfg = {}
    if args.source is not None:
        cfg["source"] = args.source
    if args.ws:
        cfg["ws_url"] = args.ws
    if args.port:
        cfg["local_port"] = args.port
    if args.mirror:
        cfg["mirror_urls"] = args.mirror
    run(cfg)
