# Matchboard website + API (Vercel)

The always-on part. Users create an account, register their box (device id + pairing code from the card),
and watch it live. The box asks this site for its GPU; the site starts the RunPod pod (the RunPod key lives
only here); the browser then reads live data and video straight from the pod with a 30-minute pass.
Final match summaries are posted back here and stored, so history works while the pod is off.

```
site/
  public/        website (static: index.html, app.js, style.css)
  api/index.py   API (FastAPI, one Vercel Python function); _store.py = database, _security.py = hashing/tokens
  schema.sql     tables for Supabase
  tools/         new_device.py (make a box), test_api.py (31 checks), run_local.py (run everything here)
```

## Deploy

1. **Database (Supabase, free tier)**: create a project, then SQL Editor and run `schema.sql`.
   Project Settings, then Database, then Connection string, then **Transaction pooler** (port 6543). That URL
   (with your database password filled in) is `DATABASE_URL`.
2. **Secrets**: make four long random strings, e.g.
   `python -c "import secrets; [print(k, secrets.token_urlsafe(32)) for k in ('SESSION_SECRET','VIEW_SECRET','WORKER_TOKEN','ADMIN_TOKEN')]"`
3. **Vercel**: New Project, import this folder (Root Directory `site`, Framework "Other", no build command),
   or `npx vercel deploy site --prod`. Then Settings, then Environment Variables:

   | name | value |
   |---|---|
   | `DATABASE_URL` | from step 1 |
   | `SESSION_SECRET`, `VIEW_SECRET`, `WORKER_TOKEN`, `ADMIN_TOKEN` | from step 2 |
   | `RUNPOD_API_KEY` | RunPod, then Settings, then API Keys |
   | `POD_IMAGE` | the worker image, e.g. `docker.io/<you>/matchboard-worker:latest` |
   | `PUBLIC_URL` | `https://<your-site>.vercel.app` |
   | optional | `GPU_TYPE` (default RTX 4090), `CLOUD_TYPE`, `DATA_CENTER_IDS`, `MAX_PODS` (default 3), `WORKER_ENV` |

   Redeploy after setting them.
4. **Make a box**: `curl -X POST https://<site>/api/admin/devices -H "X-Admin-Token: <ADMIN_TOKEN>"`
   returns `device_id` + `secret`. Put both in the box's `pi/config.json`
   (`backend_url` = the site URL, `device_id`, `device_secret`) and on the card for the user.
5. **Worker image**: build the repo's `Dockerfile` and push it to the registry named in `POD_IMAGE`.

## Run everything on this machine (no Vercel, no RunPod, no Supabase)

```
python site/tools/new_device.py --id pitch-01 --secret <test code>   # into site/local.db
python site/tools/run_local.py site      # website + API on http://localhost:3000
python site/tools/run_local.py worker    # analysis worker on :8000, stands in for the pod
python pi/stream.py --config pi/config.site-test.json
```
Needs `site/.env.local.json` with the four secrets (created during setup; keep it private).
`python site/tools/test_api.py` runs the API checks on a throwaway database.

## Notes
- Sign-up is email + password (hashed with PBKDF2). There are no confirmation or password-reset emails yet.
  Supabase Auth can replace this later.
- Login rate limiting is per Vercel instance (in memory). The hashing cost is the main brake on guessing.
- One pod per registered box that streams. `MAX_PODS` caps how many exist at once.
- If a stopped pod cannot get its GPU back, the site deletes it and creates a fresh one (new pod id). The
  website and box never need the pod address, so nothing changes for the user.
