# Going from the laptop demo to the real thing

Hosting: **Vercel** (front end) · **Render** (API + free Postgres) · **RunPod** (GPU worker, only while someone is live).
Try everything first with `python demo/run_demo.py` (see `demo/README.md`).

## What has and has not been tested
Tested end to end in the local demo: sign-up, claiming a box, the box's heartbeat, Go live starting a worker,
live video + stats from the match video, End stream saving the summary and stopping the worker, the saved match
in the site, a second Go live, password reset by link, 57 API checks.

**Not tested** (needs your accounts or hardware): the RunPod calls (`create_pod`, start, stop), the worker Docker
image (never built, see step 1), Render, Postgres (the code path exists, never run against a server), Vercel,
the box's hotspot and Wi-Fi joining on a real Pi (the page and Bluetooth were tested with fake networks), a real capture card.

## Accounts you need
Render (sign in with GitHub) · Vercel · RunPod (add some credit, create an API key) · a container registry
(Docker Hub is free) · optional: Resend for reset emails.

## Order
1. **Worker image** (`Dockerfile`; the heavy step). Build and push it to your registry, e.g.
   `docker build -t <you>/fastbet-worker:latest .` then `docker push ...`. The image contains `best.pt`, so a
   public image makes your model public: make the repository private and save the registry login in RunPod
   (Settings, Container Registry Auth), then set `REGISTRY_AUTH_ID` on the API. Building needs a lot of RAM and
   disk and may fail on this laptop; ask for a GitHub Actions workflow to build it off-laptop instead.
   (`.dockerignore` was fixed: it excluded `models/`, which the Dockerfile copies from.)
2. **Render**: New, Blueprint, this repo. It reads `render.yaml`. Fill in `RUNPOD_API_KEY`, `POD_IMAGE`; leave
   `PUBLIC_URL` and `WEB_URL` for now. After the first deploy, copy the service URL into `PUBLIC_URL`, then redeploy.
3. **Vercel**: New project, this repo, Root Directory `webapp`, environment variable `API_ORIGIN` = the Render URL.
   Copy the Vercel URL into Render's `WEB_URL`.
4. **Make boxes**: admin panel, *Streamers & Devices*, **Add Boxes**. Random codes or your own; then print the labels (each has
   a QR code) or save the CSV. The secrets are stored hashed, so they are shown only once.
5. **The Pi, once**: Raspberry Pi OS Bookworm or newer, copy the `pi/` folder to it, `bash setup.sh` (`FASTBOX_COUNTRY=GB` in front
   for another Wi-Fi country, default NG). It installs one service, `fastbox`, that runs Bluetooth set-up, Wi-Fi, the fallback
   hotspot and the streamer from power-on. Settings for every box: `/etc/fastbox/config.json`.
   **Restart and updates from the website**: once, on your own computer, run `python site/tools/make_release.py keygen`. It makes the
   key that box updates are signed with (kept in `~/.fastbox`, outside the project: back it up) and `pi/release_signers`, which
   `setup.sh` puts on the box. So run keygen first, then copy `pi/` and run `setup.sh`. To send out new box software later: change
   `pi/`, raise `pi/VERSION`, run `python site/tools/make_release.py build`, commit `site/api/_release.json`, deploy the API. Owners
   then see "Install Update" under Settings, Streamer Settings, Manage Device. A version that does not start is undone by the box.
6. **More boxes**: on the finished Pi run `sudo bash prepare-image.sh`. It wipes everything personal, switches SSH off and powers
   off. Copy that card for each new Pi. Every copy is blank; stick any printed label on it. Nothing is typed on the Pi.
7. **What the customer does**: scan the label (or type its codes at `/setup`), sign up, *Claim box*, *Connect by Bluetooth*, choose the
   Wi-Fi. The box gets its ID from the website during this. Changing Wi-Fi later is the same thing again.

### How set-up works
- **Bluetooth** needs Chrome or Edge on Android, Windows or macOS. No iPhone browser has Web Bluetooth. Those phones use the box's
  own Wi-Fi, which opens after about 45 s without a network: `FastBox-xxxx`, password `fastbox-setup` on a blank box, the
  label's secret on one that was set up before.
- The browser and box encrypt everything they send (`pi/ble.py`). A box that was set up only answers someone who has its secret;
  8 wrong tries lock it for 10 minutes. A blank box can be set up by whoever is near it first.
- A box that is online can be found over Bluetooth for 15 minutes after power-on, and always when it has no network.
- **Resold or returned box**: Unpair it in the admin panel; the same label works for the next owner. **Lost label**: Unpair, then
  *New label*; the box notices its old secret is refused and goes back into set-up mode.
- On the box: `fastbox status`, `sudo fastbox reset` (blank again), `journalctl -u fastbox -f`.
- Testing without a console: set `"fallback_source"` in the config to a video file. `prepare-image.sh` refuses to go on with that set,
  because viewers could bet on a recording.

## Redeploying later: `python deploy.py`
One command redeploys both halves:
- **Vercel**: production deploy of `webapp/` in the personal scope `richmondchidubem135gmailcoms-projects`, project
  `football-analysis`. Needs the Vercel CLI once (`npm install -g vercel`, then `vercel login`). On a fresh clone it links
  the folder to the project by itself. `API_ORIGIN` is read at build time, so after changing it in Vercel
  (Project, Settings, Environment Variables) run the script again.
- **Render**: POSTs to your Render deploy hook, which starts a redeploy of the API.

**Get the deploy hook**: Render dashboard, open the API service, Settings, scroll to *Deploy Hook*, copy the URL.
It contains a secret key, so treat it like a password: never commit it or paste it in chat. Give it to the script as an
environment variable, in the same terminal you run the script from:

    PowerShell:   $env:RENDER_DEPLOY_HOOK = '<the url>'
    Git Bash:     export RENDER_DEPLOY_HOOK='<the url>'

(To keep it between sessions, set it as a Windows user environment variable, not in a file in this repo.)
If it is not set, `python deploy.py` still deploys Vercel and prints that Render was skipped.
`python deploy.py --only vercel` or `--only render` runs just one.

**Auto-deploy instead**: Render can redeploy on every push to `main` by itself, but only if the Render account is connected
to the GitHub account that owns the repo. Sign up to Render with the `megatronwatts` GitHub account (step 2 above);
the blueprint then deploys on push, and the deploy hook is only needed for manual redeploys (for example after changing
an environment variable). The same goes for Vercel: `vercel git connect` links it to the repo, which also needs
the Vercel account to have access to `megatronwatts`'s GitHub.

## Free-tier things to know
- Render's free API **sleeps after ~15 minutes idle**; the first request after that takes about a minute. A box
  that is switched on keeps it awake. Open the site once before a demo.
- Render's free Postgres **is deleted 30 days after it is created**. Before then either upgrade it, or point
  `DATABASE_URL` at another Postgres (Supabase's free one works: run `site/schema.sql` there). Export first if
  you want to keep accounts and matches.
- Render's free tier blocks SMTP, so reset emails need Resend (`RESEND_API_KEY`, `MAIL_FROM`). Without a mail
  setting the reset link is not sent anywhere.
- Costs money: only the RunPod pod, from Go live until End stream, 5 minutes after full time, or 2 minutes without a picture
  (`MAX_PODS` caps pods; `LIVE_HOURS` caps how long one Go live lasts).

## Demo with your laptop as the GPU (optional)

To show the live site without paying for RunPod: on Render set `LAPTOP_WORKER_DEVICES=<box id>` and run
`python demo/run_demo.py --api https://<your-api>.onrender.com --box <id>:<code>` on the laptop (details in
`demo/README.md`). Remove the setting to go back to RunPod pods for that box.

## Corners and offsides (OpenAI image model)

Match start, goals, half time, second half and full time come from the scoreboard and need no key. For corners and
offsides (`gpu/set_pieces.py`) the worker notices that play stopped (the game clock slows down), drops the stoppages where
the score went up, and reports a corner straight away if the minimap shows the ball in the corner arc. For the other
stoppages it sends 3 to 12 screenshots to OpenAI. Events are `corner` and `offside`, added when play restarts.

- Key: `gpu/openai_key.py` (one line, `OPENAI_API_KEY = "..."`) is used automatically. Git ignores it, so a fresh clone
  does not have it, and an image built on this laptop contains it: keep that image private.
- Or the `OPENAI_API_KEY` variable, which wins over the file. RunPod: put it in the API's `WORKER_ENV` on Render, `{"OPENAI_API_KEY": "<your key>"}` (one JSON
  object, together with any other settings there). Laptop demo: set it in the terminal before `python demo/run_demo.py`.
  Never commit it or paste it in chat.
- Model: `gpt-6-luna` by default, change with `OPENAI_MODEL`. `OPENAI_MAX_CALLS` (150) caps the requests per worker.
- No key: corners found on the minimap are still reported, offsides are not.
- Measure it on a recording: `python set_piece_probe.py videoplayback.mp4` (add `--dry` to spend nothing).
- Check the code: `python site/tools/test_set_pieces.py` (fake OpenAI).

## Gemini goal re-check (optional, RunPod only)

When the scoreboard reader sees a goal, the worker takes 3 screenshots and asks a Gemini image model whether a goal
really went in. The answer is stored on the goal event as `check` (`confirmed`, `rejected`, `unclear` or `error`) and
pushed to viewers as a `goal_check` message. It only annotates: the score and the betting results do not change.

- Key: `GEMINI_API_KEY`, given to pods through the API's `WORKER_ENV` setting on Render, e.g.
  `WORKER_ENV = {"GEMINI_API_KEY": "<your key>"}` (optionally `"GEMINI_MODEL": "gemini-2.5-flash"`, the default).
  The key goes only to RunPod pods: the laptop demo never receives it, and the worker also refuses to use a key
  unless `RUNPOD_POD_ID` is set (RunPod sets it).
- No key: the worker logs `goal re-check: off (GEMINI_API_KEY is not set)` and carries on.
- Check: `python site/tools/test_goal_check.py` (fake Gemini, real worker fed the match clip).
