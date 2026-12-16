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
