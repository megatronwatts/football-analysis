"""One-command local demo: everything on this machine, nothing in the cloud.

    python demo/run_demo.py                      # uses the first match video it finds (see below)
    python demo/run_demo.py --video path\\to\\match.mp4
    python demo/run_demo.py --reset              # forget the demo accounts, box and saved matches

Starts, each stands in for a real part:
  API + database   site/api on http://localhost:3000, SQLite file      (Render + Postgres in production)
  Front end        webapp on http://localhost:3001                     (Vercel in production)
  "RunPod"         a real worker process the API starts on Go Live and stops on End Stream (CPU, YOLO off)
  The Pi           pi/stream.py reading the video file as its camera, sending heartbeats like a real box

Then open http://localhost:3001, sign up, claim the box with the codes this script prints, press Go live.
Needs Python 3.11+ and Node. The first run creates .venv and installs the (light) packages.
"""
import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "demo" / ".state"
VENV = ROOT / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
API_PORT, WEB_PORT, PI_PORT = 3000, 3001, 8090
BOX_ID = "demo-box"
VIDEO_CANDIDATES = [
    "input_videos/reference/live_220_520.mp4",   # a 5-minute clip of the match: goals, kick-off, full time
    "input_videos/reference/first_8min.mp4",
    "videoplayback.mp4",                         # the full match (1 GB)
    "input_videos/video.mp4",
]


def say(msg):
    print(f"[demo] {msg}", flush=True)


def die(msg):
    print(f"\n[demo] STOPPED: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


# ---------------------------------------------------------------- environment

def in_venv():
    return Path(sys.prefix).resolve() == VENV.resolve()


def ensure_python_env():
    """Create .venv with the light packages (no torch, no YOLO), then re-run this script inside it."""
    marker = STATE / "deps-ok"
    if not VENV_PY.exists():
        say("creating .venv (first run only)...")
        launcher = [sys.executable]
        if os.name == "nt" and shutil.which("py"):
            for v in ("3.12", "3.11", "3.13"):    # mainstream versions have wheels for everything
                if subprocess.run(["py", f"-{v}", "-c", "pass"], capture_output=True).returncode == 0:
                    launcher = ["py", f"-{v}"]
                    break
        subprocess.check_call(launcher + ["-m", "venv", str(VENV)])
        marker.unlink(missing_ok=True)
    if not marker.exists():
        say("installing packages into .venv (a few minutes the first time)...")
        subprocess.check_call([str(VENV_PY), "-m", "pip", "install", "-q", "--no-cache-dir", "-r",
                               str(ROOT / "demo" / "requirements.txt")])
        STATE.mkdir(parents=True, exist_ok=True)
        marker.write_text("ok")
    if not in_venv():
        sys.exit(subprocess.call([str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]]))


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_video(arg):
    if arg:
        p = Path(arg).expanduser()
        if not p.is_file():
            die(f"video not found: {p}")
        return p.resolve()
    if os.environ.get("DEMO_VIDEO"):
        return Path(os.environ["DEMO_VIDEO"]).resolve()
    for rel in VIDEO_CANDIDATES:
        if (ROOT / rel).is_file():
            return (ROOT / rel).resolve()
    die("no match video found. Pass one: python demo/run_demo.py --video <file>")


def load_state(reset):
    if reset and STATE.exists():
        for f in STATE.iterdir():
            if f.name != "deps-ok":
                f.unlink()
    STATE.mkdir(parents=True, exist_ok=True)
    f = STATE / "secrets.json"
    if f.exists():
        return json.loads(f.read_text())
    st = {k: secrets.token_urlsafe(32) for k in ("SESSION_SECRET", "VIEW_SECRET", "WORKER_TOKEN_SECRET", "ADMIN_TOKEN")}
    f.write_text(json.dumps(st))
    return st


def ensure_box(st):
    """A box with a label: id + pairing code. Stored hashed in the demo database, like a real one."""
    os.environ["SQLITE_PATH"] = str(STATE / "demo.db")
    sys.path.insert(0, str(ROOT / "site" / "api"))
    import _security as sec
    import _store as db
    if "box_secret" not in st or not db.device(BOX_ID):
        st["box_secret"] = secrets.token_urlsafe(9)
        salt = sec.new_salt()
        if db.device(BOX_ID):
            db.run("DELETE FROM devices WHERE id = ?", (BOX_ID,))
        db.create_device(BOX_ID, salt, sec.hash_secret(st["box_secret"], salt), "")
        (STATE / "secrets.json").write_text(json.dumps(st))
    return db.device(BOX_ID)["owner_id"]


# ---------------------------------------------------------------- child processes

children = []


def start(name, cmd, env=None, cwd=ROOT):
    log = open(STATE / f"{name}.log", "wb")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    children.append((name, p))
    return p


def kill_tree(p):
    if p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.terminate()


def follow(path, prefix, keep):
    """Echo the lines of a log file that `keep` accepts (so reset links and box events show in this window)."""
    def run():
        pos = 0
        while True:
            try:
                with open(path, "rb") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                for line in chunk.decode(errors="replace").splitlines():
                    if keep(line):
                        print(f"{prefix}{line}", flush=True)
            except OSError:
                pass
            time.sleep(1)
    threading.Thread(target=run, daemon=True).start()


def wait_http(url, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=3).read()
            return
        except Exception:
            time.sleep(1)
    die(f"{what} did not come up at {url}. See demo/.state/*.log")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", help="match video the fake box uses as its camera")
    ap.add_argument("--reset", action="store_true", help="forget the demo state (accounts, box, saved matches)")
    ap.add_argument("--no-web", action="store_true", help="API + fake box only (for tests)")
    ap.add_argument("--fps", type=int, default=10, help="frames per second the fake box sends (default 10)")
    a = ap.parse_args()

    STATE.mkdir(parents=True, exist_ok=True)
    ensure_python_env()
    video = pick_video(a.video)
    st = load_state(a.reset)
    owner = ensure_box(st)
    for port, what in [(API_PORT, "API"), (PI_PORT, "fake box")] + ([] if a.no_web else [(WEB_PORT, "front end")]):
        if not port_free(port):
            die(f"port {port} ({what}) is already in use. Close what is using it, then run again.")
    node = None if a.no_web else shutil.which("npm")
    if not a.no_web:
        if not node:
            die("Node.js is needed for the front end (https://nodejs.org). Or run with --no-web.")
        if not (ROOT / "webapp" / "node_modules").is_dir():
            say("installing front-end packages (first run only)...")
            subprocess.check_call([node, "ci"], cwd=ROOT / "webapp")

    api_url = f"http://127.0.0.1:{API_PORT}"
    env = dict(os.environ, **{k: st[k] for k in ("SESSION_SECRET", "VIEW_SECRET", "WORKER_TOKEN_SECRET", "ADMIN_TOKEN")},
               SQLITE_PATH=str(STATE / "demo.db"), LOCAL_PODS="1", PUBLIC_URL=api_url,
               WEB_URL=f"http://localhost:{WEB_PORT}", DEV_LOG_EMAILS="1", PYTHONUNBUFFERED="1",
               LOCAL_POD_LOG_DIR=str(STATE))
    say("starting the API...")
    start("api", [sys.executable, "-m", "uvicorn", "index:app", "--app-dir", str(ROOT / "site" / "api"),
                  "--port", str(API_PORT), "--log-level", "warning"], env)
    wait_http(api_url + "/api/health", 30, "the API")

    if not a.no_web:
        say("starting the front end (the first page load compiles, give it a moment)...")
        web_env = dict(os.environ, API_ORIGIN=api_url, NEXT_TELEMETRY_DISABLED="1")
        start("web", [node, "run", "dev"], web_env, cwd=ROOT / "webapp")
        wait_http(f"http://localhost:{WEB_PORT}/login", 120, "the front end")

    pi_cfg = {"backend_url": api_url, "device_id": BOX_ID, "device_secret": st["box_secret"], "source": str(video),
              "width": 1280, "height": 720, "fps": a.fps, "jpeg_quality": 75, "local_port": PI_PORT,
              "signal_start_after_s": 2, "signal_lost_after_s": 20, "heartbeat_s": 5}
    (STATE / "pi.json").write_text(json.dumps(pi_cfg))
    say("starting the fake box (reads the video as its camera)...")
    start("pi", [sys.executable, str(ROOT / "pi" / "stream.py"), "--config", str(STATE / "pi.json")], dict(os.environ, PYTHONUNBUFFERED="1"))

    follow(STATE / "api.log", "", lambda l: "[mail]" in l or "Traceback" in l or "Error" in l)
    follow(STATE / "pi.log", "[box ] ", lambda l: l.strip() != "")

    site = f"http://localhost:{WEB_PORT}"
    print(f"""
==================================================================================
 FastBet local demo is running.            (Ctrl+C here stops everything)

   Open:      {site}            Sign up with any email and an 8+ character password.
   The box:   its "label" below, as a user would read it under a real box.
                Box ID        {BOX_ID}
                Pairing code  {st['box_secret']}
              or open this link, which fills both in:
                {site}/setup?id={BOX_ID}&code={st['box_secret']}
   Camera:    {video.name}  (the fake box loops it; live preview {'http://localhost:%d/stream.mjpg' % PI_PORT})

   Try:       sign up -> claim the box -> "I've connected it" (the box is online already) ->
              Dashboard: Go live -> watch the live view -> End stream -> Games shows the saved match.
   Password reset: "Forgot password" prints the reset link in this window (marked [mail]).
   Logs: demo/.state/*.log        Forget everything: python demo/run_demo.py --reset
==================================================================================
""", flush=True)
    try:
        while True:
            time.sleep(2)
            for name, p in children:
                if p.poll() is not None:
                    die(f"{name} stopped unexpectedly (exit {p.returncode}). See demo/.state/{name}.log")
    except KeyboardInterrupt:
        pass
    finally:
        say("stopping...")
        for _, p in reversed(children):
            kill_tree(p)


if __name__ == "__main__":
    main()
