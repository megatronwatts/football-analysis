# FastBet web app (Next.js)

The website, rebuilt from the designs in `../web/ui`. It has no database of its own: accounts, boxes,
matches and GPU pods are handled by the Python API in `../site`, and every `/api/*` request is forwarded
there. Betting and money screens from the designs are deliberately left out.

| Page | What it does |
|---|---|
| `/login`, `/signup` | email + password |
| `/setup` | claim a FastBox by the codes on its label (or `?id=&code=` from a QR), Wi-Fi steps, wait for it to report in, help if it never does. Keeps its place if the page reloads while the user is on the box's Wi-Fi |
| `/` | dashboard, with Go live (confirm, then progress: reaching box, starting server, waiting for picture, live data) |
| `/games` | search, Live / Ended filter; boxes live now, starting up, finished matches |
| `/live/[id]` | video, score, possession / momentum / chance bars, pitch map, events, totals; End stream confirm and stream-ended pop-ups |
| `/matches/[id]` | a finished match |
| `/devices` | open or remove boxes |
| `/settings` | account, light / dark, boxes |

## Run locally

```
python site/tools/run_local.py site      # API on :3000        (from the repo root)
python site/tools/run_local.py worker    # analysis on :8000
python pi/stream.py --config pi/config.site-test.json         # stands in for the box
cd webapp && npm install && npm run dev  # this app on http://localhost:3001
```

## Host on Vercel

1. Deploy the API first (`../site/README.md`): a Vercel project with Root Directory `site`.
2. Add a second project from the same repo with Root Directory `webapp` (framework: Next.js).
3. Set `API_ORIGIN` to the API project's URL, e.g. `https://your-api.vercel.app`. The build stops if it
   is missing. It is read at build time, so redeploy after changing it.

The box (`pi/config.json`) and the GPU pod (`PUBLIC_URL`) keep pointing at the API project.

## Not built yet

- The box's own hotspot and setup page. `/setup` describes joining it, but `pi/` has no such page yet.
- Go live cannot *start* the analysis server from the browser: the API only starts it when the box asks
  (`/api/device/endpoint`). The Go live pop-up watches that happen. A browser-side start needs a new API call.
- Ending a stream early skips the match summary save (backend bug in `site` / `gpu/worker.py`), so the
  stream-ended pop-up says a match is only kept if it reached full time.
- From the designs, needing API work first: email verification, password reset, Google / Apple sign-in,
  first / last name, username and profile, streamer preferences, scheduled streams, notifications.
- Leaderboard and every betting / money screen are left out on purpose.
- `public/panel.jpg` is cut from the design file. Check you have the right to use that photo.
