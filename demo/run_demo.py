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

Second mode, against the LIVE hosted site (this laptop plays the Raspberry Pi AND the RunPod worker):

    python demo/run_demo.py --api https://<your-api>.onrender.com --box <box id>:<pairing code>
    (first time only; or --admin-token <Render ADMIN_TOKEN> to make a box. Later runs need just --api.)

It starts the worker here, opens a public https tunnel to it (cloudflared), tells the hosted API where it is, and
starts the fake box. Then, on the live website: claim the box, Go live, and the match plays on the site with its
stats. Needs LAPTOP_WORKER_DEVICES=<box id> set once on the API's host. See demo/README.md.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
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


# ---------------------------------------------------------------- hosted mode (--api)

def http_json(method, url, body=None, headers=None, timeout=30):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "fastbet-laptop-demo",
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"detail": raw.decode(errors="replace")[:200]}


def find_cloudflared():
    exe = shutil.which("cloudflared")
    if exe:
        return exe
    local = STATE / "bin" / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    if local.exists():
        return str(local)
    name = {"nt": "cloudflared-windows-amd64.exe"}.get(os.name, "cloudflared-linux-amd64")
    if sys.platform == "darwin":
        die("install cloudflared first:  brew install cloudflared   (or pass --public-url of your own tunnel)")
    url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/{name}"
    say(f"cloudflared (the tunnel, about 30 MB) is not installed: downloading it once to {local.parent} ...")
    local.parent.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(url, str(local))
    except Exception as e:
        local.unlink(missing_ok=True)
        die(f"could not download cloudflared ({e}). Install it yourself (winget install Cloudflare.cloudflared), then run again.")
    local.chmod(0o755)
    return str(local)


def hosted_main(a, video):
    state_f = STATE / "hosted.json"
    saved = json.loads(state_f.read_text()) if state_f.exists() and not a.reset else {}
    api = (a.api or saved.get("api") or "").rstrip("/")
    if not (api.startswith("https://") or re.match(r"http://(127\.0\.0\.1|localhost)(:\d+)?$", api)):
        die("--api must be the https address of the hosted API, e.g. https://fastbet-api.onrender.com")
    box = a.box or os.environ.get("FASTBET_BOX") or ""
    if box:
        if ":" not in box:
            die("--box must look like  <box id>:<pairing code>")
        box_id, box_secret = box.split(":", 1)
    elif saved.get("api") == api and saved.get("box_id"):
        box_id, box_secret = saved["box_id"], saved["box_secret"]
    else:
        box_id = box_secret = ""

    say(f"checking {api} (a sleeping free-tier API needs up to a minute to wake)...")
    end, health = time.time() + 150, None
    while time.time() < end:
        try:
            code, health = http_json("GET", api + "/api/health", timeout=20)
            if code == 200:
                break
        except Exception:
            pass
        time.sleep(4)
    else:
        die(f"{api} did not answer. Check the address, and that the Render service is deployed.")
    if not box_id and (a.admin_token or os.environ.get("FASTBET_ADMIN_TOKEN")):
        code, out = http_json("POST", api + "/api/admin/devices", {"device_id": "laptop-box", "name": "Laptop box"},
                              {"X-Admin-Token": a.admin_token or os.environ["FASTBET_ADMIN_TOKEN"]})
        if code == 400:
            die("a box called laptop-box already exists on that API. Pass its pairing code: --box laptop-box:<code>")
        if code != 200:
            die(f"could not make a box ({code}): {out.get('detail', out)}")
        box_id, box_secret = out["device_id"], out["secret"]
        say(f"made box {box_id}, pairing code {box_secret}")
    if not box_id:
        die("no box yet. Pass --box <box id>:<pairing code> (the label of a box made with POST /api/admin/devices), "
            "or --admin-token <the ADMIN_TOKEN from Render> to make one now.")
    state_f.write_text(json.dumps({"api": api, "box_id": box_id, "box_secret": box_secret, "site": a.site or saved.get("site", "")}))
    site = (a.site or saved.get("site", "")).rstrip("/")
    creds = {"X-Device-Id": box_id, "X-Device-Secret": box_secret}

    code, info = http_json("GET", api + "/api/device/laptop-worker", headers=creds)
    if code == 403 and a.no_box:                # wait for the setting instead of stopping
        say(f"waiting for LAPTOP_WORKER_DEVICES = {box_id} on the API's host (Render -> Environment)...")
        while code != 200:
            time.sleep(10)
            try:
                code, info = http_json("GET", api + "/api/device/laptop-worker", headers=creds)
            except Exception:
                pass                            # the API restarts while it redeploys
        say("the API now accepts this laptop as the worker")
    if code == 401:
        die(f"the API does not accept box {box_id} with that pairing code.")
    if code == 403:
        die(f"the API is not set up for a laptop worker. On the API's host (Render -> Environment) add\n"
            f"         LAPTOP_WORKER_DEVICES = {box_id}\n         then let it redeploy and run this again.")
    if code != 200:
        die(f"the API refused ({code}): {info.get('detail', info)}")
    worker_env = {**info["env"], "YOLO_ENABLED": "0", "YOLO_DEVICE": "cpu", "ANNOTATED_STREAM": "1",
                  "FIRST_FRAME_TIMEOUT": "86400", "IDLE_STOP_SECONDS": "300", "FULL_TIME_STOP_SECONDS": "60",
                  "PYTHONUNBUFFERED": "1"}
    port = a.worker_port
    if not port_free(port) or not (a.no_box or port_free(PI_PORT)):
        die(f"port {port} (worker) or {PI_PORT} (fake box) is already in use. Close what is using it, then run again.")

    worker = {}
    wlock = threading.Lock()                    # one restart at a time

    def start_worker():
        worker["p"] = start("worker", [sys.executable, "-m", "uvicorn", "gpu.worker:app", "--host", "127.0.0.1",
                                       "--port", str(port), "--log-level", "warning"], dict(os.environ, **worker_env))
        wait_http(f"http://127.0.0.1:{port}/health", 90, "the worker")

    say("starting the worker (this laptop is the RunPod pod)...")
    start_worker()
    public = a.public_url.rstrip("/") if a.public_url else ""
    if not public:
        exe = find_cloudflared()
        say("opening a public tunnel to the worker...")
        start("tunnel", [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"])
        end = time.time() + 60
        while time.time() < end and not public:
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", (STATE / "tunnel.log").read_text(errors="replace"))
            public = m.group(0) if m else ""
            time.sleep(1)
        if not public:
            die("the tunnel did not give an address. See demo/.state/tunnel.log")
    say(f"worker address: {public}")
    # A new trycloudflare name can take 4 to 8 minutes to exist (github.com/cloudflare/cloudflared/issues/1835)
    say("waiting for that address to work on the internet (this can take up to 15 minutes)...")
    end = time.time() + 900
    while True:
        try:
            if http_json("GET", public + "/health", timeout=10)[1].get("ok"):
                break
        except Exception:
            pass
        if time.time() > end:
            die(f"{public} does not reach the worker yet. See demo/.state/tunnel.log, or run again.")
        time.sleep(15)

    def register():
        code, out = http_json("POST", api + "/api/device/laptop-worker", {"url": public}, creds, timeout=60)
        if code != 200:
            raise RuntimeError(f"{code} {out.get('detail', out)}")
        return out

    try:
        register()
    except Exception as e:
        die(f"the API refused this worker's address ({e}). On the API's host, LAPTOP_WORKER_HOSTS must allow "
            f"its host name (default trycloudflare.com).")

    def keep_registered():
        while True:
            time.sleep(20)
            try:
                if register().get("restart"):
                    say("stream ended: starting a fresh worker for the next Go live...")
                    with wlock:
                        kill_tree(worker["p"])
                        children[:] = [c for c in children if c[0] != "worker"]
                        start_worker()
                    register()
            except Exception as e:
                say(f"could not reach the API just now ({e}); will retry")
    threading.Thread(target=keep_registered, daemon=True).start()

    if a.no_box:
        say("no fake box: a real Raspberry Pi with this box id sends the video")
    pi_cfg = {"backend_url": api, "device_id": box_id, "device_secret": box_secret, "source": str(video),
              "width": 1280, "height": 720, "fps": a.fps, "jpeg_quality": 75, "local_port": PI_PORT,
              "signal_start_after_s": 2, "signal_lost_after_s": 20, "heartbeat_s": 5}
    if not a.no_box:
        (STATE / "pi.json").write_text(json.dumps(pi_cfg))
        say("starting the fake box (reads the video as its camera)...")
        start("pi", [sys.executable, str(ROOT / "pi" / "stream.py"), "--config", str(STATE / "pi.json")], dict(os.environ, PYTHONUNBUFFERED="1"))
        follow(STATE / "pi.log", "[box ] ", lambda l: l.strip() != "")
    follow(STATE / "worker.log", "[work] ", lambda l: "Traceback" in l or "Error" in l or "stopping" in l)

    link = f"{site}/setup?id={box_id}&code={box_secret}" if site else "<your site>/setup  (Box ID and code below)"
    print(f"""
==================================================================================
 FastBet LIVE demo: this laptop is {'the GPU worker' if a.no_box else 'the box and the GPU worker'}.     (Ctrl+C stops it)

   Site:     {site or 'your Vercel site'}
   API:      {api}
   Worker:   {public}   (tunnel to this laptop)
   Camera:   {'the Raspberry Pi' if a.no_box else video.name}

   On the website: sign up (or log in) -> claim the box ->
                Box ID        {box_id}
                Pairing code  {box_secret}
              or open: {link}
   Then Dashboard -> Go live. The match plays on the site with its stats; anyone can watch it under Games.
   End stream saves the match and resets this laptop's worker for the next Go live.
   Keep this window open and the laptop awake while people watch.
==================================================================================
""", flush=True)
    try:
        while True:
            time.sleep(2)
            for name, p in list(children):
                if p.poll() is not None and name != "worker":
                    die(f"{name} stopped unexpectedly (exit {p.returncode}). See demo/.state/{name}.log")
            with wlock:
                dead = worker["p"].poll() is not None
                if dead:
                    say("worker stopped; starting a new one...")
                    children[:] = [c for c in children if c[0] != "worker"]
                    start_worker()
            if dead:
                register()
    except KeyboardInterrupt:
        pass
    finally:
        say("stopping...")
        for _, p in reversed(children):
            kill_tree(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", help="match video the fake box uses as its camera")
    ap.add_argument("--reset", action="store_true", help="forget the demo state (accounts, box, saved matches)")
    ap.add_argument("--no-web", action="store_true", help="API + fake box only (for tests)")
    ap.add_argument("--fps", type=int, default=10, help="frames per second the fake box sends (default 10)")
    ap.add_argument("--api", help="LIVE mode: https address of the hosted API (Render); this laptop plays the box and the worker")
    ap.add_argument("--box", help="LIVE mode: <box id>:<pairing code> of a box registered on that API")
    ap.add_argument("--no-box", action="store_true", help="LIVE mode: no fake box, a real Raspberry Pi streams; this laptop is only the worker")
    ap.add_argument("--admin-token", help="LIVE mode: the API's ADMIN_TOKEN, to make a box when you have none")
    ap.add_argument("--site", help="LIVE mode: your front end's address (only used to print links)")
    ap.add_argument("--public-url", help="LIVE mode: https address that already reaches this laptop's worker (skips cloudflared)")
    ap.add_argument("--worker-port", type=int, default=8000, help="LIVE mode: local port of the worker (default 8000)")
    a = ap.parse_args()

    STATE.mkdir(parents=True, exist_ok=True)
    ensure_python_env()
    video = pick_video(a.video)
    if a.api:
        try:
            return hosted_main(a, video)
        finally:                       # also on die() and errors: never leave the worker or tunnel running
            for _, p in reversed(children):
                kill_tree(p)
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
