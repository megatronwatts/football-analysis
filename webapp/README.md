# FastBet web app (Next.js)

The website, rebuilt from the designs in `../web/ui`. It has no database of its own: accounts, boxes,
matches and GPU pods are handled by the Python API in `../site`, and every `/api/*` request is forwarded
there. Betting and money screens from the designs are deliberately left out.

| Page | What it does |
|---|---|
| `/login`, `/signup`, `/forgot`, `/reset` | email + password, optional name; emailed reset link |
| `/setup` | claim a FastBox by the codes on its label (or `?id=&code=` from a QR), Wi-Fi steps (the box's own hotspot), wait for its heartbeat, help if it never reports in. Keeps its place if the page reloads while the user is on the box's Wi-Fi |
| `/` | dashboard, with Go live (calls the API to start the pod, then progress: box online, starting server, waiting for picture, live data) |
| `/games` | search, Live / Ended filter; boxes live now, starting up, finished matches |
| `/live/[id]` | video, score, possession / momentum / chance bars, pitch map, events, totals; End stream confirm and stream-ended pop-ups |
| `/matches/[id]` | a finished match |
| `/devices` | open or remove boxes |
| `/settings` | account, display name, light / dark, boxes |

## Run locally
`python demo/run_demo.py` from the repo root starts this app, the API, a local worker and a fake box together
(see `../demo/README.md`). To run only this app: `npm install && npm run dev` (port 3001) with the API on `API_ORIGIN`.

## Host on Vercel
1. Deploy the API first: Render blueprint `render.yaml` (see `../site/README.md`, `../DEPLOY.md`).
2. New Vercel project from the same repo, Root Directory `webapp` (framework: Next.js).
3. Set `API_ORIGIN` to the Render URL, e.g. `https://fastbet-api.onrender.com`. The build stops if it is
   missing. It is read at build time, so redeploy after changing it.

## Not built yet
- Google / Apple sign-in, email confirmation at sign-up, profile photo, username, streamer preferences,
  scheduled streams, notifications. (Reset password and a display name are done.)
- Leaderboard and every betting / money screen are left out on purpose.
- `public/panel.jpg` is cut from the design file. Check you have the right to use that photo.
