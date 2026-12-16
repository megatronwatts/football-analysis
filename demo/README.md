# Local demo

Everything on one laptop, nothing in the cloud:

```
python demo/run_demo.py                 # or: python demo/run_demo.py --video "C:\path\to\match.mp4"
```

| Real thing | Stands in for it here |
|---|---|
| Vercel front end | `webapp` on http://localhost:3001 |
| Render API + Postgres | `site/api` on http://localhost:3000 + a SQLite file |
| RunPod pod | a real `gpu/worker.py` process the API starts on **Go live** and stops on **End stream** (CPU, YOLO off) |
| Raspberry Pi | `pi/stream.py` reading the video file as its camera, with heartbeats like a real box |

The first run creates `.venv` and installs the light packages (no torch, no YOLO), a few minutes. After
that it starts in about a minute. Needs Python 3.11 or newer and Node.

The script prints the box's "label" (Box ID and pairing code) and a link that fills them in. Then:
sign up, claim the box, Go live, watch it, End stream, open the saved match under Games.
"Forgot password" prints the reset link in the same window (marked `[mail]`).

Video: `--video`, or `DEMO_VIDEO`, else the first of `input_videos/reference/live_220_520.mp4`,
`first_8min.mp4`, `videoplayback.mp4`, `input_videos/video.mp4` that exists. The video is never copied or committed.

State (accounts, the demo box, saved matches, logs) is in `demo/.state/` (git-ignored).
`--reset` forgets it. Ctrl+C stops everything.

What the demo does **not** prove: the real RunPod start/stop calls, the Docker image, Postgres, the Pi's
hotspot, a real capture card. See `DEPLOY.md`.

## Live mode: this laptop plays the box *and* the GPU worker, for the real hosted site

The same fake box and worker, but talking to the **hosted API on Render**, so anyone opening the live Vercel site
can watch the match that is playing on this laptop, with its stats and the video.

```
python demo/run_demo.py --api https://<your-api>.onrender.com --box <box id>:<pairing code>
```

First time only, one of:
- `--box <box id>:<pairing code>` for a box that exists on that API (made with `POST /api/admin/devices`), or
- `--admin-token <the ADMIN_TOKEN from Render>` and it makes one called `laptop-box` and remembers it.
Later runs only need `--api ...` (the address and box are saved in `demo/.state/hosted.json`, git-ignored).
`--site https://<your-vercel-site>` just prints ready-made links.

**One setting you make yourself on Render** (Service -> Environment): `LAPTOP_WORKER_DEVICES = <box id>`, then let it
redeploy. That box's **Go live** then waits for this laptop instead of starting a RunPod pod; other boxes still use
RunPod. Without it the launcher stops and tells you exactly this.

What happens: it starts the worker here, opens a public `https://....trycloudflare.com` tunnel to it with `cloudflared`
(downloaded once into `demo/.state/bin` if it is not installed; or install it with
`winget install Cloudflare.cloudflared`), tells the API the address (renewed every 20 s, valid 90 s), and starts the box.
On the website: sign up, claim the box with its label, **Go live**. The live page and the Games / Place bet page show the
video and stats from this laptop. **End stream** saves the match and the launcher swaps in a fresh worker for the next
Go live. Keep the window open and the laptop awake while people watch. Ctrl+C stops everything.

The tunnel address changes on every run: nothing to configure for that, the launcher registers it. The API only
accepts `https` addresses on `trycloudflare.com` (add others with `LAPTOP_WORKER_HOSTS`). Video goes laptop -> tunnel
-> viewers, so it needs the laptop's upload bandwidth (about 1 to 2 Mbit/s per viewer at the default settings).
`--public-url https://...` uses a tunnel you run yourself instead.
