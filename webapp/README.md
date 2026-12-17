# FastBet web app (Next.js)

The website, rebuilt from the designs in `../web/ui`. It has no database of its own: accounts, boxes,
matches, play-coin wallet, bets and the leaderboard are handled by the Python API in `../site`, and every `/api/*` request is
forwarded there. Betting uses **play coins only** (no real money, no payment provider, no card or bank details).

| Page | What it does |
|---|---|
| `/login`, `/signup`, `/forgot`, `/reset` | email + password, optional name; emailed reset link |
| `/setup` | claim a FastBox by the codes on its label (or `?id=&code=` from a QR), Wi-Fi steps (the box's own hotspot), wait for its heartbeat, help if it never reports in. Keeps its place if the page reloads while the user is on the box's Wi-Fi |
| `/` | public landing page (marketing only, desktop layout; from `web/ui/desktop screens`). Light and dark with the theme toggle. Login goes to `/login`, signed-in visitors see "Open app". Image placeholders, unwritten FAQ answers and footer pages are left as marked placeholders. Below 1024px wide the same route serves the separate mobile design instead (`web/ui/mobileui`): `src/components/landing/Mobile*.tsx`, `src/app/landing-mobile.css` (sized from the 860px design frame), images in `public/landing/m/`. The mobile CTA posts the early-access email to `POST /api/waitlist`. Desktop copy and styles: `src/app/page.tsx`, `src/app/landing.css`, `src/components/landing/`, images in `public/landing/` |
| `/admin/*` | **Admin panel** (staff only, from `web/ui/admin`): `/admin/login` (password, then a 6-digit authenticator code; the first sign-in sets the authenticator up and shows 8 one-time backup codes; forgot/reset password by emailed link), `/admin` dashboard, `users`, `streams`, `financial` (withdrawals approve/reject with a reason, deposits, disputes), `bets` (live bets, void), `devices` (devices, streamer verification), `compliance` (flagged accounts, limit requests, KYC queue, audit log), `settings` (profile, password + sessions, alerts), `help/*` (guides, FAQs, contact, escalation matrix, policies). Own light/dark shell and CSS (`src/app/admin/admin.css`, `src/components/admin/`), own token (`fb_admin_token`, this tab only), talks to `/api/admin/*`. Admin accounts are made with `python site/tools/new_admin.py`, never on a public page. Roles: super, finance, compliance, support. Not indexed by search engines. |
| `/dashboard` | dashboard, with Go live (calls the API to start the pod, then progress: box online, starting server, waiting for picture, live data) |
| `/games` | search, Live / Ended filter; boxes live now, starting up, finished matches |
| `/live/[id]` | video, score, possession / momentum / chance bars, pitch map, events, totals; End stream confirm and stream-ended pop-ups |
| `/matches/[id]` | a finished match |
| `/devices` | open or remove boxes |
| `/games/[id]` | Place bet: video, score and bars, markets (Match result, Next goal) with live odds, bet slip, odds-changed / insufficient-balance / market-closed states, betting activity, won/lost pop-up |
| `/bets` | My Bets: all / settled / active, wagered / won / win rate, bet details, date range |
| `/leaderboard` | podium, table, tier, win rate, period + game filter, bettor details, your own row |
| `/notifications` | bet results, wallet, rank, game live; mark all read |
| `/wallet`, `/wallet/transactions` | play-coin balance, claim daily coins, ledger with search, month and date filters |
| `/settings`, `/settings/{security,notifications,preferences,streamer,help}` | account (name, username, bio, email change by code, delete/deactivate), password + log out other sessions, notification and sound/haptics preferences, streamer devices, help |

## Run locally
`python demo/run_demo.py` from the repo root starts this app, the API, a local worker and a fake box together
(see `../demo/README.md`). To run only this app: `npm install && npm run dev` (port 3001) with the API on `API_ORIGIN`.

## Host on Vercel
1. Deploy the API first: Render blueprint `render.yaml` (see `../site/README.md`, `../DEPLOY.md`).
2. New Vercel project from the same repo, Root Directory `webapp` (framework: Next.js).
3. Set `API_ORIGIN` to the Render URL, e.g. `https://fastbet-api.onrender.com`. The build stops if it is
   missing. It is read at build time, so redeploy after changing it.

## Not built yet
- Google / Apple sign-in, email confirmation at sign-up, profile photo, scheduled streams, phone number and 2FA
  for bettors, active-sessions list for bettors.
- The bettor-facing Naira screens (deposit, withdraw, bank accounts, ID check, limits, "take a break"). The cash API for
  them exists and is tested (`site/README.md`, "Real money"), but the app still shows play coins only.
- Corner / free-kick / throw-in markets (the analysis does not detect them), team names, emoji reactions.
- `public/panel.jpg` is cut from the design file. Check you have the right to use that photo.
