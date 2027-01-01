"""Checks for play-coin betting, wallet, leaderboard, notifications and account settings:  python site/tools/test_bets.py

A small fake worker answers /health and /state (and /finish) so games can be "live" without a GPU or a video.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# ---- fake worker -------------------------------------------------------------------------------------------------
STATE = {"ready": True, "stream_live": True, "analysis_active": True, "phase": "playing", "score": [0, 0],
         "minute": "20'", "clock": "20:00", "events": []}
FINISH = {"saved": False}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._send({"ok": True, "ready": True, "stream_live": True} if self.path.startswith("/health") else STATE)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        self._send(FINISH)


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()

tmp = tempfile.mkdtemp()
os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40, LOCAL_WORKER_URL=f"http://127.0.0.1:{srv.server_port}",
                  DEV_LOG_EMAILS="1", WEB_URL="http://web.test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from fastapi.testclient import TestClient  # noqa: E402

import _odds as odds  # noqa: E402
import index  # noqa: E402

c = TestClient(index.app)
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def auth(tok):
    return {"Authorization": "Bearer " + tok}


def signup(email, pw="password1", name=""):
    r = c.post("/api/signup", json={"email": email, "password": pw, "name": name})
    return r.json()["token"]


# ---- pure odds ----------------------------------------------------------------------------------------------------
check("minute parsing", odds.parse_minute("64'") == 64 and odds.parse_minute("90+2'") == 92 and odds.parse_minute(None, "12:30") == 12
      and odds.parse_minute(None) is None)
o0 = {o["pick"]: o["odds"] for o in odds.markets(STATE)["result"]["options"]}
late = dict(STATE, score=[2, 0], minute="85'")
o1 = {o["pick"]: o["odds"] for o in odds.markets(late)["result"]["options"]}
check("an even game at 20' prices home and away alike", o0["home"] == o0["away"] and o0["draw"] > 1.05)
check("home 2-0 up at 85' is a heavy favourite", o1["home"] <= 1.1 and o1["away"] >= 20)
p = odds.probabilities(0, 0, 20)
check("probabilities add up to one", abs(sum(p[0].values()) - 1) < 1e-6 and abs(sum(p[1].values()) - 1) < 1e-6)
check("a price never drops below the minimum or rises above the maximum", all(odds.MIN_ODDS <= v <= odds.MAX_ODDS for v in {**o0, **o1}.values()))
check("full time closes every market", not any(m["open"] for m in odds.markets(dict(STATE, phase="full_time")).values()))
check("no picture closes every market", not any(m["open"] for m in odds.markets(dict(STATE, stream_live=False)).values()))
check("no state closes every market", not any(m["open"] for m in odds.markets(None).values()))
check("payout includes the stake", odds.payout(1000, 1.85) == 1850)
check("tiers", odds.tier(5) == "Bronze" and odds.tier(20_000) == "Silver" and odds.tier(100_000) == "Gold")

# ---- accounts, one streamer box ----------------------------------------------------------------------------------------
alice = signup("alice@example.com", name="Alice")          # the streamer
bob = signup("bob@example.com")
carol = signup("carol@example.com")
r = c.post("/api/admin/devices", json={"device_id": "pitch-01", "name": "Living room"}, headers={"X-Admin-Token": "a" * 40})
code = r.json()["secret"]
pi = {"X-Device-Id": "pitch-01", "X-Device-Secret": code}
c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": code, "name": "Living room"}, headers=auth(alice))
c.post("/api/device/heartbeat", json={"signal": True}, headers=pi)

# ---- wallet -----------------------------------------------------------------------------------------------------------------
w = c.get("/api/wallet", headers=auth(bob)).json()
check("a new wallet holds the welcome play coins", w["balance"] == 5000 and w["currency"] == "play coins" and w["can_claim"] is True)
check("welcome coins are granted once", c.get("/api/wallet", headers=auth(bob)).json()["balance"] == 5000)
r = c.post("/api/wallet/claim", headers=auth(bob))
check("daily play coins can be claimed", r.status_code == 200 and r.json()["balance"] == 6000 and r.json()["can_claim"] is False)
r = c.post("/api/wallet/claim", headers=auth(bob))
check("not twice in a day", r.status_code == 409 and r.json()["detail"]["code"] == "too_soon" and r.json()["detail"]["next_claim_at"])
tx = c.get("/api/wallet/transactions", headers=auth(bob)).json()
check("the ledger lists both credits, newest first", [t["kind"] for t in tx["items"]] == ["daily", "welcome"] and tx["balance"] == 6000)
check("transactions can be searched", len(c.get("/api/wallet/transactions?q=daily", headers=auth(bob)).json()["items"]) == 1)
check("transactions can be limited to a date range", c.get("/api/wallet/transactions?since=9999999999", headers=auth(bob)).json()["items"] == [])
check("there is no deposit or withdrawal route",
      all(c.post(f"/api/wallet/{x}", headers=auth(bob)).status_code in (404, 405) for x in ("deposit", "withdraw")))
check("wallet needs login", c.get("/api/wallet").status_code == 401)

# ---- games ----------------------------------------------------------------------------------------------------------------------
check("nothing is live before Go Live", c.get("/api/games", headers=auth(bob)).json()["games"] == [])
check("the game page says offline before Go Live", c.get("/api/games/pitch-01", headers=auth(bob)).json()["live"] is False)
r = c.get("/api/games/pitch-01", headers=auth(bob)).json()
check("offline game has all markets closed", not any(m["open"] for m in r["markets"].values()))
c.post("/api/devices/pitch-01/golive", headers=auth(alice))
g = c.get("/api/games", headers=auth(bob)).json()["games"]
check("a live game is listed for everyone, with its score", len(g) == 1 and g[0]["device_id"] == "pitch-01" and g[0]["score"] == [0, 0]
      and g[0]["streamer"] == "alice" and g[0]["betting_open"] is True)
gd = c.get("/api/games/pitch-01", headers=auth(bob)).json()
check("game detail has view URLs, balance and open markets", gd["live"] and gd["status"] == "ready" and "stream_url" in gd and gd["balance"] == 6000
      and gd["markets"]["result"]["open"] and gd["markets"]["next_goal"]["open"] and gd["own"] is False)
check("unknown game is a 404", c.get("/api/games/nope", headers=auth(bob)).status_code == 404)

# ---- placing bets -------------------------------------------------------------------------------------------------------------------
def bet(tok, market="result", pick="home", stake=1000, price="current"):
    cur = {o["pick"]: o["odds"] for o in c.get("/api/games/pitch-01/markets", headers=auth(tok)).json()["markets"][market]["options"]}
    body = {"market": market, "pick": pick, "stake": stake, "odds": cur[pick] if price == "current" else price}
    return c.post("/api/games/pitch-01/bets", json=body, headers=auth(tok))


check("the streamer cannot bet on their own game", bet(alice).status_code == 403)
check("bad market refused", c.post("/api/games/pitch-01/bets", json={"market": "corner", "pick": "home", "stake": 100}, headers=auth(bob)).status_code == 400)
check("bad pick refused", c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "none", "stake": 100}, headers=auth(bob)).status_code == 400)
check("stake below the minimum refused", bet(bob, stake=1).status_code == 400)
check("stake above the maximum refused", bet(bob, stake=999999).status_code == 400)
check("fractional stake refused", c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "home", "stake": "ten"}, headers=auth(bob)).status_code == 400)
r = bet(bob, price=9.99)
check("changed odds are refused with the new price", r.status_code == 409 and r.json()["detail"]["code"] == "odds_changed"
      and r.json()["detail"]["previous"] == 9.99 and r.json()["detail"]["odds"] == o0["home"])
r = bet(bob, "result", "home", 1000)
b1 = r.json()
check("a bet is placed at the current odds", r.status_code == 200 and b1["bet"]["odds"] == o0["home"] and b1["bet"]["status"] == "open"
      and b1["bet"]["potential"] == odds.payout(1000, o0["home"]) and b1["balance"] == 5000)
check("the stake left the wallet as a ledger row", c.get("/api/wallet/transactions", headers=auth(bob)).json()["items"][0]["amount"] == -1000)
r = bet(carol, "result", "away", 800)
check("a second bettor bets the other way", r.status_code == 200)
b_carol = r.json()["bet"]["id"]
r = c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "home", "stake": 50000}, headers=auth(carol))
check("not enough play coins -> 402 with the balance", r.status_code == 402 and r.json()["detail"]["code"] == "insufficient_balance"
      and r.json()["detail"]["balance"] == 4200)
check("a refused bet leaves the balance alone", c.get("/api/wallet", headers=auth(carol)).json()["balance"] == 4200)
r = bet(bob, "next_goal", "home", 500)
b_goal = r.json()["bet"]["id"]
check("a next-goal bet is accepted", r.status_code == 200 and r.json()["bet"]["market"] == "next_goal")
r = bet(carol, "next_goal", "none", 300)
b_none = r.json()["bet"]["id"]

act = c.get("/api/games/pitch-01/activity", headers=auth(bob)).json()
check("betting activity totals", act["bets"] == 4 and act["bettors"] == 2 and act["wagered"] == 2600 and act["recent"][0]["username"] == "carol")
check("my open bets are listed on the game page", len(c.get("/api/games/pitch-01", headers=auth(bob)).json()["my_open"]) == 2)

mb = c.get("/api/bets", headers=auth(bob)).json()
check("my bets: counts and summary", mb["counts"] == {"all": 2, "settled": 0, "active": 2} and mb["summary"]["wagered"] == 1500 and mb["summary"]["won"] == 0)
check("my bets: filter active", len(c.get("/api/bets?status=active", headers=auth(bob)).json()["bets"]) == 2
      and c.get("/api/bets?status=settled", headers=auth(bob)).json()["bets"] == [])
check("open bets show the live score", mb["bets"][0]["live"]["score"] == [0, 0])
d1 = c.get(f"/api/bets/{b1['bet']['id']}", headers=auth(bob)).json()
check("bet detail has a timeline", [s["label"] for s in d1["timeline"]] == ["Bet placed", "Game in progress", "Settlement pending"])
check("another user cannot open my bet", c.get(f"/api/bets/{b1['bet']['id']}", headers=auth(carol)).status_code == 404)
check("bad bet id is a 404", c.get("/api/bets/not-an-id", headers=auth(bob)).status_code == 404)

# ---- market closes ------------------------------------------------------------------------------------------------------------------------
STATE["analysis_active"] = False
import _routes_bets as rb  # noqa: E402
rb._state_cache.clear()
r = c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "home", "stake": 100}, headers=auth(bob))
check("no betting while play is stopped", r.status_code == 409 and r.json()["detail"]["code"] == "market_closed")
STATE["analysis_active"] = True
rb._state_cache.clear()

# ---- in-play settlement: a goal decides the next-goal bets -----------------------------------------------------------------------------------
STATE.update(score=[1, 0], minute="34'", events=[{"event": "goal", "team": "home", "minute": "34'", "score": "1-0"}])
rb._state_cache.clear()
mb = c.get("/api/bets", headers=auth(bob)).json()
by = {b["id"]: b for b in mb["bets"]}
check("a home goal wins the 'home scores next' bet", by[b_goal]["status"] == "won" and by[b_goal]["payout"] == odds.payout(500, by[b_goal]["odds"]))
check("the result bet stays open until full time", by[b1["bet"]["id"]]["status"] == "open")
check("winnings were credited as a ledger row", c.get("/api/wallet/transactions", headers=auth(bob)).json()["items"][0]["kind"] == "bet_win")
bal = c.get("/api/wallet", headers=auth(bob)).json()["balance"]
check("balance = start - stakes + winnings", bal == 6000 - 1500 + by[b_goal]["payout"])
c.get("/api/bets", headers=auth(bob))
check("settling again does not pay twice", c.get("/api/wallet", headers=auth(bob)).json()["balance"] == bal)
cb = {b["id"]: b for b in c.get("/api/bets", headers=auth(carol)).json()["bets"]}
check("the 'no more goals' bet lost", cb[b_none]["status"] == "lost" and cb[b_none]["payout"] == 0)
dd = c.get(f"/api/bets/{b_goal}", headers=auth(bob)).json()
check("a settled bet's timeline ends with the payout", dd["timeline"][-1]["label"].startswith("Settled — won") and dd["timeline"][-1]["tone"] == "ok")
nb = c.get("/api/notifications", headers=auth(bob)).json()
check("bob was told he won", any(n["kind"] == "bet_won" and n["amount"] == by[b_goal]["payout"] and n["ref"] == b_goal for n in nb["items"]))
check("bob was told his rank", any(n["kind"] == "rank_up" for n in nb["items"]))
check("carol was told she lost, with the stake as the amount",
      any(n["kind"] == "bet_lost" and n["amount"] == -300 for n in c.get("/api/notifications", headers=auth(carol)).json()["items"]))

# ---- full time: results settle the result market -----------------------------------------------------------------------------------------------
tok = index.worker_token_for("pitch-01")
summary = {"device_id": "pitch-01", "score": [2, 1], "minute": "90'", "events": [
    {"event": "goal", "team": "home", "minute": "34'", "score": "1-0"}, {"event": "goal", "team": "away", "minute": "60'", "score": "1-1"},
    {"event": "goal", "team": "home", "minute": "80'", "score": "2-1"}]}
r = c.post("/api/device/results", json=summary, headers={"X-Worker-Token": tok})
check("results saved", r.status_code == 200)
mb = {b["id"]: b for b in c.get("/api/bets", headers=auth(bob)).json()["bets"]}
check("home won the match -> bob's result bet won", mb[b1["bet"]["id"]]["status"] == "won")
cb = {b["id"]: b for b in c.get("/api/bets", headers=auth(carol)).json()["bets"]}
check("carol's away bet lost", cb[b_carol]["status"] == "lost")
check("bob is settled in full", c.get("/api/bets", headers=auth(bob)).json()["counts"] == {"all": 2, "settled": 2, "active": 0})
sm = c.get("/api/bets", headers=auth(bob)).json()["summary"]
check("my bets summary: wagered, won, win rate", sm["wagered"] == 1500 and sm["win_rate"] == 100 and sm["won"] == mb[b1["bet"]["id"]]["payout"] + mb[b_goal]["payout"])

# ---- leaderboard ------------------------------------------------------------------------------------------------------------------------------------
lb = c.get("/api/leaderboard", headers=auth(bob)).json()
check("leaderboard ranks by total won", [r["username"] for r in lb["rows"]] == ["bob", "carol"] and lb["rows"][0]["rank"] == 1 and lb["total"] == 2)
check("leaderboard row figures", lb["rows"][0]["wagered"] == 1500 and lb["rows"][0]["win_rate"] == 100 and lb["rows"][1]["win_rate"] == 0
      and lb["rows"][0]["tier"] == "Bronze")
check("podium lists the top three", [p["username"] for p in lb["podium"]] == ["bob", "carol"])
check("my own row is returned", lb["me"]["rank"] == 1 and lb["me_username"] == "bob")
lc = c.get("/api/leaderboard", headers=auth(carol)).json()
check("the second bettor sees their own rank", lc["me"]["rank"] == 2)
check("a user with no settled bets has no row", c.get("/api/leaderboard", headers=auth(alice)).json()["me"] is None)
check("today filter keeps today's bets", c.get("/api/leaderboard?period=today", headers=auth(bob)).json()["total"] == 2)
check("a date range in the past is empty", c.get("/api/leaderboard?since=1&until=100", headers=auth(bob)).json()["total"] == 0)
check("game filter", c.get("/api/leaderboard?game=Football", headers=auth(bob)).json()["total"] == 2
      and c.get("/api/leaderboard?game=Tennis", headers=auth(bob)).json()["total"] == 0)
check("pagination", c.get("/api/leaderboard?per_page=1&page=2", headers=auth(bob)).json()["rows"][0]["username"] == "carol")
bd = c.get("/api/leaderboard/users/bob", headers=auth(carol)).json()
check("bettor details", bd["rank"] == 1 and bd["win_rate"] == 100 and bd["bets_placed"] == 2 and bd["recent"] and bd["total_won"] > 0
      and bd["biggest_win"] > 0 and bd["best_odds"] > 1 and bd["week_rank"] == 1 and "email" not in json.dumps(bd))
check("unknown bettor is a 404", c.get("/api/leaderboard/users/nobody", headers=auth(bob)).status_code == 404)
check("bad username is a 404", c.get("/api/leaderboard/users/a b!", headers=auth(bob)).status_code == 404)

# ---- notifications ------------------------------------------------------------------------------------------------------------------------------------------
nb = c.get("/api/notifications", headers=auth(bob)).json()
check("notifications have unread counts by category", nb["unread"]["all"] >= 3 and nb["unread"]["bets"] >= 3 and nb["unread"]["games"] == 0)
check("category filter", all(n["category"] == "bets" for n in c.get("/api/notifications?category=bets", headers=auth(bob)).json()["items"])
      and c.get("/api/notifications?category=games", headers=auth(bob)).json()["items"] == [])
one = nb["items"][0]["id"]
c.post("/api/notifications/read", json={"id": one}, headers=auth(bob))
check("one notification can be marked read", c.get("/api/notifications", headers=auth(bob)).json()["unread"]["all"] == nb["unread"]["all"] - 1)
c.post("/api/notifications/read", json={}, headers=auth(bob))
check("all can be marked read", c.get("/api/notifications", headers=auth(bob)).json()["unread"]["all"] == 0)
check("a claim of play coins adds a wallet notification",
      any(n["kind"] == "wallet" for n in c.get("/api/notifications?category=wallet", headers=auth(bob)).json()["items"]))
check("notifications are private", c.get("/api/notifications", headers=auth(alice)).json()["items"] == [])

# ---- going live again tells the people who bet before; ending without a result refunds ---------------------------------------------------------
c.post("/api/devices/pitch-01/stop", headers=auth(alice))
c.post("/api/devices/pitch-01/golive", headers=auth(alice))
check("pressing Go Live again while live does not notify twice", len([n for n in c.get("/api/notifications?category=games", headers=auth(bob)).json()["items"]]) == 1)
check("the people who bet before are told the streamer is live again",
      any(n["kind"] == "game_live" and n["ref"] == "pitch-01" for n in c.get("/api/notifications?category=games", headers=auth(bob)).json()["items"]))
STATE.update(score=[0, 0], minute="5'", events=[])
rb._state_cache.clear()
before = c.get("/api/wallet", headers=auth(carol)).json()["balance"]
r = bet(carol, "result", "draw", 400)
check("bet on the new game", r.status_code == 200)
FINISH["saved"] = False
r = c.post("/api/devices/pitch-01/stop", headers=auth(alice))
check("stop answers", r.status_code == 200)
vb = [b for b in c.get("/api/bets", headers=auth(carol)).json()["bets"] if b["status"] == "void"]
check("a bet the stream never decided is refunded", len(vb) == 1 and c.get("/api/wallet", headers=auth(carol)).json()["balance"] == before)
check("the refund is in the ledger and in notifications",
      c.get("/api/wallet/transactions", headers=auth(carol)).json()["items"][0]["kind"] == "bet_refund"
      and any(n["kind"] == "bet_void" for n in c.get("/api/notifications", headers=auth(carol)).json()["items"]))
check("a refunded bet is not counted as wagered", c.get("/api/bets", headers=auth(carol)).json()["summary"]["wagered"] == 1100)
check("a stopped game is no longer listed", c.get("/api/games", headers=auth(bob)).json()["games"] == [])

# ---- corners, throw-ins and free kicks --------------------------------------------------------------------------------------------
SP = {"run": "r1", "markets": ["corner", "throw_in", "free_kick"], "busy": False, "now": 100.0, "waiting": None}
check("a worker without set pieces offers only the two old markets", set(odds.markets(STATE)) == {"result", "next_goal"})
c.post("/api/devices/pitch-01/golive", headers=auth(alice))
STATE.update(score=[0, 0], minute="20'", clock="20:00", events=[], set_pieces=SP, period=1)
rb._state_cache.clear()
mk = c.get("/api/games/pitch-01/markets", headers=auth(bob)).json()["markets"]
check("set-piece markets are offered when the worker can find them", {"next_corner", "next_throw_in", "next_free_kick"} <= set(mk) and mk["next_corner"]["open"])
check("their prices add up to the house margin", all(1.04 < sum(1 / o["odds"] for o in m["options"]) < 1.12 for m in mk.values()))
mk = c.get("/api/games/pitch-01/markets?currency=NGN", headers=auth(bob)).json()["markets"]
check("Naira: corners yes, throw-ins and free kicks play coins only", "next_corner" in mk and "next_throw_in" not in mk and "next_free_kick" not in mk)
check("closed while a set piece is going on", not odds.markets(dict(STATE, set_pieces=dict(SP, busy=True)))["next_corner"]["open"])
check("closed near the end and in extra time", not odds.markets(dict(STATE, minute="86'"))["next_corner"]["open"]
      and not odds.markets(dict(STATE, minute="95'", period=3))["next_corner"]["open"])


def piece(pick, events, final=False, market="next_corner", sp=None, **extra):
    b = {"market": market, "pick": pick, "mark": odds.mark({"set_pieces": SP}, market)}
    r = odds.settle(b, [0, 0], events, final, SP if sp is None else {**SP, **sp})
    return r and r[0]


def ev(event, t, team=None, **k):
    return {"event": event, "time": t, "team": team, **k}


FT = ev("full_time", 900)
check("the next corner decides", piece("home", [ev("corner", 130, "home")]) == "won" and piece("away", [ev("corner", 130, "home")]) == "lost")
check("only events after the bet count", piece("home", [ev("corner", 90, "home")]) is None
      and piece("away", [ev("corner", 90, "home"), ev("corner", 150, "away"), ev("corner", 170, "home")]) == "won")
check("other set pieces do not decide it", piece("home", [ev("throw_in", 130, "away"), ev("offside", 140, "away")]) is None)
check("an event right after the bet is refunded", piece("home", [ev("corner", 103, "home")]) == "void")
check("an unknown side is refunded", piece("home", [ev("free_kick", 130, None)], market="next_free_kick") == "void")
check("a doubtful answer is refunded", piece("home", [ev("corner", 130, "home", maybe=["corner"])]) == "void")
check("a stoppage nobody could name refunds what it may have been",
      piece("home", [ev("set_piece_unknown", 130, maybe=["throw_in", "free_kick"]), ev("throw_in", 150, "home")], market="next_throw_in") == "void"
      and piece("home", [ev("set_piece_unknown", 130, maybe=["throw_in", "free_kick"]), ev("corner", 150, "home")]) == "won")
check("nothing is decided past a stoppage still being looked at", piece("home", [ev("corner", 150, "away")], sp={"waiting": 130}) is None
      and piece("home", [ev("corner", 150, "away")], final=True, sp={"waiting": 130}) == "void"
      and piece("home", [ev("corner", 125, "home")], sp={"waiting": 130}) == "won")
check("no more corners: decided at the end of normal time", piece("none", [FT]) == "won" and piece("home", [FT], True) == "lost"
      and piece("none", [ev("period_end", 800, period=2), ev("corner", 950, "home")]) == "won")
check("half time decides nothing", piece("none", [ev("period_end", 400, period=1), ev("period_start", 420, period=2)]) is None)
check("a game stopped early is refunded, not 'no more corners'", piece("none", [], final=True) == "void")
check("a restarted worker refunds", piece("home", [ev("corner", 130, "home")], sp={"run": "r2"}) == "void")

r1, r2 = bet(carol, "next_corner", "home", 200), bet(carol, "next_throw_in", "away", 200)
check("set-piece bets are placed", r1.status_code == 200 and r2.status_code == 200 and r1.json()["bet"]["market_title"] == "Next corner kick")
was = r2.json()["balance"]
STATE.update(events=[ev("corner", 130.0, "home", score="0-0"), ev("throw_in", 140.0, None, score="0-0")])
rb._state_cache.clear()
got = {b["id"]: b for b in c.get("/api/bets", headers=auth(carol)).json()["bets"]}
g1, g2 = got[r1.json()["bet"]["id"]], got[r2.json()["bet"]["id"]]
check("the corner bet won and the unclear throw-in was refunded", g1["status"] == "won" and g2["status"] == "void"
      and c.get("/api/wallet", headers=auth(carol)).json()["balance"] == was + g1["payout"] + 200)
c.post("/api/devices/pitch-01/stop", headers=auth(alice))
STATE.pop("set_pieces")

# ---- settings -------------------------------------------------------------------------------------------------------------------------------------------------------
me = c.get("/api/me", headers=auth(bob)).json()
check("me has a username and bio", me["username"] == "bob" and me["bio"] == "")
check("username can be changed", c.put("/api/me", json={"username": "BobPlays", "bio": "Weekend baller"}, headers=auth(bob)).status_code == 200
      and c.get("/api/me", headers=auth(bob)).json()["username"] == "BobPlays")
check("username must be unique (any case)", c.put("/api/me", json={"username": "CAROL"}, headers=auth(bob)).status_code == 409)
check("username rules", c.put("/api/me", json={"username": "a b"}, headers=auth(bob)).status_code == 400
      and c.put("/api/me", json={"username": "ab"}, headers=auth(bob)).status_code == 400)
check("leaderboard shows the new username", c.get("/api/leaderboard", headers=auth(bob)).json()["rows"][0]["username"] == "BobPlays")
pf = c.get("/api/me/prefs", headers=auth(bob)).json()
check("default preferences", pf["push"]["bet_settled"] is True and pf["email"]["bet_settled"] is False and pf["interests"] == ["Football"])
r = c.put("/api/me/prefs", json={"push": {"bet_settled": False, "bogus": True}, "sound": False, "interests": ["Tennis", "Nonsense"]}, headers=auth(bob))
check("preferences save; unknown keys and games are ignored", r.json()["push"]["bet_settled"] is False and "bogus" not in r.json()["push"]
      and r.json()["sound"] is False and r.json()["interests"] == ["Tennis"])
check("at least one game must stay selected", c.put("/api/me/prefs", json={"interests": []}, headers=auth(bob)).status_code == 400)
c.put("/api/me/prefs", json={"push": {"bet_settled": True}, "interests": ["Football"]}, headers=auth(bob))

check("password change needs the current password", c.post("/api/me/password", json={"current": "nope", "password": "newpassword1"}, headers=auth(bob)).status_code == 400)
check("new password must be long enough", c.post("/api/me/password", json={"current": "password1", "password": "short"}, headers=auth(bob)).status_code == 400)
r = c.post("/api/me/password", json={"current": "password1", "password": "newpassword1"}, headers=auth(bob))
new_bob = r.json()["token"]
check("password changed; the old session is signed out, the new one works", r.status_code == 200
      and c.get("/api/me", headers=auth(bob)).status_code == 401 and c.get("/api/me", headers=auth(new_bob)).status_code == 200)
check("log in with the new password", c.post("/api/login", json={"email": "bob@example.com", "password": "newpassword1"}).status_code == 200)
r = c.post("/api/me/logout-others", headers=auth(new_bob))
check("log out of other sessions keeps this one", r.status_code == 200 and c.get("/api/me", headers=auth(new_bob)).status_code == 401
      and c.get("/api/me", headers=auth(r.json()["token"])).status_code == 200)
bob = r.json()["token"]

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    r = c.post("/api/me/email/start", json={"email": "bob.new@example.com"}, headers=auth(bob))
ticket = r.json()["ticket"]
code_ = [ln for ln in buf.getvalue().splitlines() if "Your code is" in ln][0].split("Your code is ")[1][:6]
check("email change sends a code to the new address", r.status_code == 200 and r.json()["masked"].startswith("bo") and code_.isdigit())
check("email change refuses an address in use", c.post("/api/me/email/start", json={"email": "carol@example.com"}, headers=auth(bob)).status_code == 409)
check("a wrong code is refused", c.post("/api/me/email/confirm", json={"ticket": ticket, "code": "000000" if code_ != "000000" else "111111"}, headers=auth(bob)).status_code == 400)
check("someone else's ticket does not work", c.post("/api/me/email/confirm", json={"ticket": ticket, "code": code_}, headers=auth(carol)).status_code == 400)
r = c.post("/api/me/email/confirm", json={"ticket": ticket, "code": code_}, headers=auth(bob))
check("the right code changes the email", r.status_code == 200 and c.get("/api/me", headers=auth(bob)).json()["email"] == "bob.new@example.com")
check("the old email no longer logs in", c.post("/api/login", json={"email": "bob@example.com", "password": "newpassword1"}).status_code == 401)

check("deactivate needs the password", c.post("/api/me/deactivate", json={"password": "wrong"}, headers=auth(carol)).status_code == 400)
check("deactivate ok", c.post("/api/me/deactivate", json={"password": "password1"}, headers=auth(carol)).status_code == 200)
check("a deactivated bettor leaves the leaderboard", [r["username"] for r in c.get("/api/leaderboard", headers=auth(bob)).json()["rows"]] == ["BobPlays"])
check("the deactivated session is signed out", c.get("/api/me", headers=auth(carol)).status_code == 401)
r = c.post("/api/login", json={"email": "carol@example.com", "password": "password1"})
check("logging in again reactivates it", r.status_code == 200
      and len(c.get("/api/leaderboard", headers=auth(r.json()["token"])).json()["rows"]) == 2)
carol = r.json()["token"]

check("delete needs the password", c.request("DELETE", "/api/me", json={"password": "wrong"}, headers=auth(carol)).status_code == 400)
c.post("/api/devices/pitch-01/golive", headers=auth(alice))
check("a streamer cannot delete the account while live", c.request("DELETE", "/api/me", json={"password": "password1"}, headers=auth(alice)).status_code == 409)
c.post("/api/devices/pitch-01/stop", headers=auth(alice))
r = c.request("DELETE", "/api/me", json={"password": "password1"}, headers=auth(carol))
check("delete removes the account", r.status_code == 200 and c.get("/api/me", headers=auth(carol)).status_code == 401)
check("a deleted bettor is gone from the leaderboard", [r["username"] for r in c.get("/api/leaderboard", headers=auth(bob)).json()["rows"]] == ["BobPlays"])
r = c.request("DELETE", "/api/me", json={"password": "password1"}, headers=auth(alice))
check("the streamer can delete once offline, and the box goes back to unclaimed", r.status_code == 200
      and index.db.device("pitch-01")["owner_id"] is None)

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed" + (f"; FAILED: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
