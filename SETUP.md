# Setup Guide

## Architecture

```
PS4/PS5 -> HDMI splitter -> USB capture card -> Pi 5   (pi/stream.py: capture once, JPEG-encode once)
                                                |
              +---------------------------------+----------------------------------+
              | output 1                        | output 2                          | output 3 (optional)
              | GPU worker (RunPod 4090)        | Pi's own URL                      | mirror_urls: your server later
              | only when a picture is present  | http://<pi>:8090/stream.mjpg      | same JPEGs, own thread
              | Pi asks backend /api/endpoint   | live at once, even while the     | a slow link drops frames,
              | -> backend creates/starts pod   | pod is still booting              | never delays 1 or 2
              v
   gpu/worker.py   every frame:   minimap + HUD check (free, CPU)  -> phase: pre_match / playing / stoppage / half_time / full_time
                   playing only:  YOLO tracking, possession, pressure, scoring likelihood
                   HUD up:        image model reads scoreboard crop every ~2 s  -> kickoff / goal / full-time events
                   HUD hidden:    image model classifies the screen (lineups, replay, half-time, stats ...)
                                  and pulls extra data (club names, lineup, scorer, stats table)
   -> /state /events /summary (JSON; add ANNOTATED_STREAM=0 so the pod sends data only, no video)
   -> before stopping: POST match summary to backend /api/results (pod memory is lost on stop)
   -> pod stops itself: stream gone for IDLE_STOP_SECONDS, or FULL_TIME_STOP_SECONDS after full time
```

**Two streams from the Pi: yes, and it costs almost nothing.** The frame is JPEG-encoded one time and the same bytes
go to every output, so the Pi's CPU cost of a second output is only a socket write. The cost is upload bandwidth:
about 4-6 Mbps per remote output at 720p/15 fps (the local URL costs none). The pod should not re-stream video:
the website plays the Pi's raw stream and draws the pod's JSON (positions, events) on top, so set `ANNOTATED_STREAM=0`.

## Files

| Path | Purpose |
|---|---|
| `pi/stream.py` | Captures the HDMI capture card and streams frames to the GPU worker. Reconnects automatically. |
| `pi/config.example.json` | Pi settings (copy to `config.json`). |
| `pi/requirements.txt` | Pi dependencies (opencv-python-headless, websockets). |
| `pi/make_wheelhouse.py` | Run on the laptop: downloads aarch64 wheels so the Pi installs offline. |
| `pi/setup.sh` | One-time Pi setup + systemd auto-start. |
| `pi/wifi.sh` | Wi-Fi helper: list networks, connect, status, forget. |
| `gpu/worker.py` | RunPod worker: ingest, tracking, scoreboard reading, streaming out. |
| `gpu/start.sh` | RunPod entrypoint: installs deps, downloads the VLM, starts the server. |
| `gpu/requirements.txt` | GPU dependencies. |
| `backend/app.py` | Always-on server: starts/stops the pod, gives the Pi and website the GPU URL. |
| `web/index.html` | Live viewer: stream, score, clock, event feed. |
| `match_events.py` | Scoreboard VLM reader + `EventDetector`. Also works offline on a video file. |
| `screen_config.py` | Fixed HUD regions (scoreboard, minimap) for 1280x720 frames. |
| `minimap.py` | Reads player/ball positions from the in-game minimap; also detects when the HUD is hidden (replays, cutscenes). |
| `analytics.py` | Possession, pressure, attack direction, rule-based scoring likelihood (from minimap positions). |
| `analyze_clip.py` | Runs the above over a clip and writes per-sample JSON lines. |
| `phase.py` | Match-phase state machine (pre-match, playing, stoppage, half-time, full-time) and the scene prompt for the image model. |
| `scene_probe.py` | Run once on the pod: measures the image model on the reference frames. |
| `demo_local.py` | Renders a demo video of everything that needs no pod (YOLO, minimap, possession, pressure, phase). |
| `trackers/tracker.py` | YOLO tracker; now has `track_frame` / `draw_frame` for streaming. |

## Steps

### 1. Prepare the Pi package (laptop, online)
```
python pi/make_wheelhouse.py
```
Copy the whole `pi/` folder (including `wheels/`) to the Pi.

### 2. Set up the Pi
Connect to Wi-Fi first (over VNC, SSH or a keyboard):
```
bash pi/wifi.sh list
bash pi/wifi.sh connect "MyWifi"      # prompts for the password
bash pi/wifi.sh status                # checks the internet
```
Then:
```
bash pi/setup.sh
```
Edit `pi/config.json`. Pick **one** way for the Pi to start the GPU:

- **Direct (no backend):** set `runpod_api_key` and `runpod_pod_id`. The Pi starts the pod itself and waits for the worker to be ready. This puts your RunPod key on the Pi, so use it only for your own device.
- **Through the backend:** set `backend_url` and `device_token`. The key stays on the server.

Also set `worker_token` (same value as on the pod). Then:
```
sudo systemctl start football-stream
```
Test without a console: `python pi/stream.py --source input_videos/video.mp4 --ws ws://<gpu>/ingest`.

### 3. RunPod pod
1. Create a pod with a GPU (only YOLO runs on it now; any 8 GB+ card is enough). Expose HTTP port 8000.
2. No model download at boot: the scoreboard is read by `scoreboard_ocr.py` (template OCR, ~5 ms/frame on CPU).
3. Upload the project, including `best.pt` (or set `YOLO_URL`).
4. Environment variables:
   - `WORKER_TOKEN` (same as the Pi's `worker_token`)
   - `DONE_URL` (the API's `/api/device/done`): the pod asks the API to stop it. The pod holds no RunPod key.
   - optional: `OCR_EVERY` (default 0.5 s), `ANALYTICS_HZ` (default 10), `YOLO_DEVICE` (default `0`)
   - `YOLO_ENABLED=0` turns YOLO off: every stat still works (they come from the minimap); only the boxes
     on the annotated video disappear. Without YOLO the worker needs ~0.6 CPU core and ~150 MB RAM, no GPU.
   - optional auto-stop: `IDLE_STOP_SECONDS` (default 120, stop this long after the stream ends; 0 disables), `FIRST_FRAME_TIMEOUT` (default 900, stop if the Pi never connects after boot)
5. Start command: `bash gpu/start.sh`

**Spin up / spin down:** the Pi starts the pod when it begins streaming. The worker stops the pod when the stream has been gone for `IDLE_STOP_SECONDS`. Nothing is downloaded at boot.

### 4. API server + device accounts (runs on the laptop for now)
Each device (Pi, or the laptop while it stands in for one) has a **device id + password**. The device uses
them to ask for its GPU; viewers type the same pair on the website.
```
pip install -r backend/requirements.txt
python -m backend.devices add pitch-01 --name "Living room"     # prints the password once (stored hashed)
set RUNPOD_API_KEY=...           (PowerShell: $env:RUNPOD_API_KEY="...")
set POD_IMAGE=<registry>/football-worker:latest
set PUBLIC_URL=https://<tunnel-url>                 # so pods can post the final summary back
set ALLOWED_ORIGINS=https://<your-site>.vercel.app
uvicorn backend.app:app --host 0.0.0.0 --port 8080
```
Secrets (session / view / worker tokens) are generated once into `backend/secrets.json`. Keep that file,
`backend/devices.json` and `pi/config*.json` private. For a test without RunPod, set
`LOCAL_WORKER_URL=http://localhost:8000` and run the worker locally (`YOLO_ENABLED=0 YOLO_DEVICE=cpu`).

Public URL for the website: `winget install Cloudflare.cloudflared`, then
`cloudflared tunnel --url http://localhost:8080` prints an `https://....trycloudflare.com` address.
It changes on every restart (a named Cloudflare tunnel on your own domain keeps it fixed).

The laptop as the device: copy `pi/config.example.json` to `pi/config.json`, set `backend_url`
(`http://localhost:8080` works when the API runs on the same laptop), `device_id`, `device_password`,
`source` (`"0"` = first capture card / webcam, or a video file path), then `python pi/stream.py`.

### 5. Website (Vercel)
Static site in `web/`, no build step. Put the tunnel URL in `web/config.js` (or open the site once with
`?api=https://...`, it is remembered), then either
- `npx vercel deploy web --prod` (asks you to log in the first time), or
- vercel.com, then New Project, then Root Directory `web`, Framework "Other", no build command.
The site must reach the API over **https** (a Vercel page cannot call `http://`), which the tunnel provides.
Flow: login, then `/api/session` gives view-token URLs, then the browser reads `/state` (1/s), `/summary` (10 s)
and `/stream.mjpg` straight from the device's GPU pod, so video never goes through the laptop.

### 7. Minimap stats (pressure, pressing, shape, passes, momentum)
`minimap.py` finds the markers by shape (ring = home, triangle = away) on the minimap minus an empty-pitch
background (`models/minimap_background.png`, `models/minimap_markers.npz`); `minimap_tracker.py` gives them
ids and velocities; `match_stats.py` computes possession, pressure on the ball, pressing, defensive-line
height / length / width / compactness, field tilt, passes, turnovers, PPDA, momentum and best chances.
Check a recording: `python sim_stats.py --render 300,700` (needs the two signal files, see its docstring).

### 6. Scoreboard OCR (goals, periods, full time)
No AI model. `scoreboard_ocr.py` cuts the digits out of the fixed HUD regions and matches them against
`models/digit_templates.npz`; `match_clock.py` turns the readings into match_start / goal / period_end /
period_start / full_time events (added time is read from the "+3 | 2:46" bar).
- Check a recording: `python sim_match.py <video>` (prints every event; `--cached` re-runs on saved signals).
- New game / different HUD: put 400x90 top-left crops in `input_videos/reference/sb_full`, run
  `python ocr_tools.py harvest`, label the clusters in `output_videos/ocr_work/clusters_*.png`, then
  `python ocr_tools.py build c=<clock labels> s=<score labels>` and `python ocr_tools.py run`.

### 6b. Team names (home / away)
Same scoreboard, same crop: `team_ocr.py` reuses `scoreboard_ocr.cut()` on the two name panels (`HOME_NAME_BOX`
left of the score, `AWAY_NAME_BOX` right of it, behind the same `hud_visible` gate), matches each letter against
`models/letter_templates.npz`, and snaps the letters to a code in `teams.py` (PSG, MCI, ARS, ...). `TeamTracker`
smooths it: a side locks after 3 agreeing reads and only changes after 8 consecutive reads of a different team.
The worker puts the result next to the score as `home_team` / `away_team` (`{"code", "name", "score", "locked"}`
in `/state`, the match summary and the saved match). About 8 ms per read on CPU.
- Check a video: `python team_ocr.py run <video>`; tests: `python site/tools/test_teams.py`.
- A team whose letters the game font templates have not seen is still matched through synthetic letters
  (weaker), and a letter-perfect read of a code that is not in `teams.py` is reported without a full name.
  To make a new team exact: `python team_ocr.py enroll <video or crops folder> HOME AWAY` once (e.g. `... ARS CHE`).

## What's left

**Not built**
- Dockerfile (planned last; mostly wraps `gpu/start.sh`).
- Phone-based Pi provisioning (Wi-Fi password, backend URL, token). `pi/wifi.sh` covers Wi-Fi from VNC/SSH, and `config.json` is edited by hand. A phone flow needs the Pi on some network first (Ethernet or a setup hotspot).
- A one-line `football start` / `football stop` wrapper on the Pi.
- Pitch homography is no longer needed: the game's minimap gives pitch coordinates directly (about 0.6 m per pixel, so positions are approximate).
- Scoreboard reading still needs a GPU run to measure accuracy; goal events come from score changes.
- Hand-labelled ground truth to measure possession / state accuracy.
- WebRTC for lower latency (the stream is MJPEG for now).
- User accounts / per-user device tokens on the website.

**Written but untested** (needs the real hardware)
- Auto spin-up from the Pi and auto spin-down from the worker (`stop_pod`, `idle_watchdog`, `resolve_direct`).
- `pi/wifi.sh` (needs NetworkManager, i.e. Raspberry Pi OS Bookworm).
- GPU worker end to end (CUDA, model downloads, SmolVLM accuracy on game scoreboards).
- Pi capture from the USB capture card.
- RunPod REST calls in `backend/app.py` (verify against current RunPod docs).
- Kickoff / full-time rules in `EventDetector` on real game scoreboards.

**Risks to check early**
- **HDCP:** PS4/PS5 block most capture hardware. On PS5, turn HDCP off in Settings > System > HDMI. PS4 may need an HDCP-stripping splitter.
- **`best.pt` was trained on real broadcast footage.** It may detect poorly on console graphics and may need fine-tuning on game screenshots.
- **Pi 5 has no hardware H.264 encoder**, so frames are sent as JPEG (about 4-6 Mbps upload at 720p / 15 fps). The capture card must output MJPG over USB.

## Suggested order
1. Run the worker with a video file standing in for the Pi, to check tracking and scoreboard reading.
2. Check the console capture (HDCP, capture card) with the Pi.
3. Deploy the backend and website.
4. Pitch mapping and analytics.
5. Dockerfile.


## End-to-end: what is still missing (as of this build)

Done and tested locally (clip standing in for the Pi, worker on CPU, image model off): Pi -> worker streaming, the
Pi's local MJPEG URL, signal detection, phase detection from the HUD, analysis gating, possession/pressure,
backend pod creation logic against a mocked RunPod API.

**Not tested - needs your hardware or a pod**
- Image model accuracy: scoreboard digits, scene labels, extra data (lineups, scorer, stats). Run `scene_probe.py` on the pod, then check `output_videos/scene_probe.json` against the frames. `half_time` and `full_time` are only trusted from the image model, so this matters.
- The real RunPod calls (create with `"NVIDIA GeForce RTX 4090"`, start, stop). The 4090 id string comes from RunPod's docs; if `POST /pods` rejects it, the error lists valid ids. Create is cheap to try with `MAX_PODS=1`.
- Capture from the real card. HDCP: PS5 - Settings > System > HDMI > turn HDCP off; PS4 cannot turn it off, so the splitter must strip HDCP. The card must give MJPG over USB at 1280x720 (or 1080p, which the Pi downsizes). Use a USB 3 port.
- The Pi's `has_signal` threshold (a flat black/blue no-signal frame has almost no variation; tune `min_std` if your card shows a logo).

**Not built**
- Docker image has never been built, and it must be pushed to a registry (Docker Hub / GHCR) because RunPod pulls `POD_IMAGE` from there. Build it only when you are ready; the VLM is downloaded on first pod boot, so attach a RunPod network volume (`NETWORK_VOLUME_ID`) or every new pod re-downloads ~15 GB.
- Phone-based Pi provisioning (Wi-Fi, backend URL, device token) and a `football start/stop` command.
- Real hosting for the backend (HTTPS) and a database instead of `sessions.json` / `results/*.json`; accounts instead of shared device tokens.
- Moving the viewer URL from localhost to a real URL: set `mirror_urls` to your server's ingest, or point the website at the Pi through a tunnel. The server side of that ingest does not exist yet.
- Half-time handling beyond the event: the attack direction resets, but the scoreboard EventDetector is not told about the second half.
- Possession and positions are limited by the minimap (about 0.6 m per pixel): treat them as approximate.
- Scoring likelihood is a hand-set rule, not trained on shot data.
- Monitoring and alerts (pod stuck booting, GPU unavailable, Pi offline).

**Cost safety:** a pod bills until it stops. The ways it stops are: stream gone for `IDLE_STOP_SECONDS`, `FULL_TIME_STOP_SECONDS` after full time, `FIRST_FRAME_TIMEOUT` if the Pi never connects, and `POST /api/stop`. `MAX_PODS` caps how many the backend will create. The pod holds no RunPod key: when it is done it asks the API (`DONE_URL`), which holds the key and stops it. A pod only exists after the user presses Go live.
