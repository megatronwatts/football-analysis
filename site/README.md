# FastBet API (Render) + database

The always-on part. Users sign up, claim their box with the codes on its label, press **Go live** (this starts
their GPU pod on RunPod) and **End stream** (the worker saves the match summary, then the pod stops).
The RunPod key lives only here. Boxes and pods talk to this API; browsers reach it through the front end's
`/api/*` rewrite (`webapp`, on Vercel), so there is no CORS to configure.

```
render.yaml (repo root)  Render blueprint: this API + a free Postgres database
site/api/index.py        the API (FastAPI); _store.py database, _security.py hashing/tokens, _mail.py reset emails,
                         _odds.py markets + odds + settlement, _routes_bets.py wallet / games / bets / leaderboard /
                         notifications / account settings, _localpods.py local stand-in for RunPod (demo only)
site/tools/              new_device.py (make a box), test_api.py (57 checks), test_laptop.py (24 checks: laptop-as-pod mode), test_goal_check.py (16 checks: Gemini goal re-check in the worker), test_bets.py (118 checks: wallet, odds, bets, settlement, leaderboard, notifications, settings), run_local.py (older manual runner)
demo/run_demo.py         the whole system on one laptop (see ../demo/README.md)
DEPLOY.md (repo root)    what to do on the real accounts, in order
```

## Hosting split and the free tiers
| Part | Where | Free-tier catch |
|---|---|---|
| Front end (`webapp`) | Vercel | none that matter here |
| API + database (`site`) | Render web service + Render Postgres | the service **sleeps after ~15 min without traffic** (next request waits about a minute; a box that is switched on keeps it awake with its 20 s heartbeat); the free database **expires 30 days after creation** unless you upgrade or move the data (see DEPLOY.md) |
| GPU worker (`gpu`, `Dockerfile`) | RunPod, started by Go live | paid by the second while a pod runs |

## Environment
See `site/.env.example`. `render.yaml` makes the four secrets for you. You fill in `PUBLIC_URL`, `WEB_URL`,
`RUNPOD_API_KEY` and `POD_IMAGE` in the Render dashboard. Postgres is wired in by the blueprint
(`DATABASE_URL`); tables are created on first use (`schema.sql` is there for reference).
`PUBLIC_URL`, `WEB_URL`, `RUNPOD_API_KEY` and `POD_IMAGE` are read when the service starts: redeploy after changing them.

## Make a box
`curl -X POST https://<api>/api/admin/devices -H "X-Admin-Token: <ADMIN_TOKEN>"` returns `device_id` and `secret`.
`device_id` and `secret` go in the box's `pi/config.json` and on the label under it (the user types them,
or scans a QR code for `https://<site>/setup?id=<device_id>&code=<secret>`).

## Run everything on this machine
`python demo/run_demo.py` (no Render, RunPod or Postgres). `python site/tools/test_api.py` runs the API checks
on a throwaway database.

## Play coins (no real money)
The wallet is a ledger (`wallet_entries`, balance = sum): 5,000 welcome coins, 1,000 daily claim, stakes 10 to
50,000. Markets are `result` (home/draw/away at full time) and `next_goal`; odds come from a Poisson model of the
score and clock, recomputed on the server at placement (409 `odds_changed` if they moved). Bets settle when the
worker sends its final results, or are refunded if the stream stops without them. A payment provider could later
add ledger entries of its own kind; none is wired in.

## Notes
- Sign-up is email + password (hashed with PBKDF2). Password reset sends a one-hour, single-use link; it needs
  `RESEND_API_KEY` (+ `MAIL_FROM`) or SMTP settings. No email confirmation at sign-up and no Google sign-in yet.
- Login rate limiting is in memory (per server process). The hashing cost is the main brake on guessing.
- One pod per box, only while Go live is on (`LIVE_HOURS`, default 4). `MAX_PODS` caps how many exist at once.
- Worker tokens are per device (derived from `WORKER_TOKEN_SECRET`), and pods never receive the RunPod key:
  they ask the API to stop them.
- If a stopped pod cannot get its GPU back, the site deletes it and creates a fresh one (new pod id). The
  website and box never need the pod address, so nothing changes for the user.
