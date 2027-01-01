"""Play-coin betting, wallet, leaderboard, notifications and account settings (routes added to the main app).

Play coins only. There is no payment provider, no deposit or withdrawal of real money and no card or bank detail
anywhere in this file. The wallet is a ledger (`wallet_entries`): every change of the balance is a row, so a real
provider could later add `deposit` / `withdrawal` rows without changing how bets read or write the balance.

setup(app, d) registers the routes; d carries what lives in index.py (login dependency, rate limiter, worker URLs).
The module-level functions at the bottom (settle_device, void_open_bets, notify_went_live) are called by index.py
when a worker posts its results, when a stream is stopped and when Go Live is pressed.
"""
import hashlib
import json
import os
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from fastapi import Depends, HTTPException, Request

import _mail as mail
import _odds as odds
import _cash as cash
import _security as sec
import _store as db

GAMES = ["Football", "Basketball", "Tennis", "Car Racing", "WWE/Fighting", "Volleyball"]
WELCOME_COINS = 5000
DAILY_COINS = int(os.environ.get("DAILY_COINS", "1000"))
DAILY_HOURS = float(os.environ.get("DAILY_HOURS", "24"))
MIN_STAKE, MAX_STAKE = 10, 50_000
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
CATEGORY = {"bets": ["bet_won", "bet_lost", "bet_void", "rank_up"], "games": ["game_live", "reminder"], "wallet": ["wallet"]}
KIND_CATEGORY = {k: c for c, ks in CATEGORY.items() for k in ks}
# Corners were all found with the right side on the reference match. Throw-ins and free kicks are newer and one quick throw-in
# was missed, so they take play coins until CASH_MARKETS says otherwise (comma list of market names).
CASH_MARKETS = [m.strip() for m in os.environ.get("CASH_MARKETS", "result,next_goal,next_corner").split(",") if m.strip()]
VOID_AFTER_SECONDS = 300          # an open bet on a game that is no longer live is refunded after this

DEFAULT_PREFS = {
    "push": {"bet_settled": True, "wallet": True, "game_live": True, "rank": True, "reminder": True},
    "email": {"bet_settled": False, "wallet": False},
    "sound": True, "haptics": True, "language": "en", "interests": ["Football"],
    # bettor: games to suggest, the slip's starting amount (naira or play coins), a review step, being seen on the leaderboard
    "watch": [], "default_stake": 1000, "confirm_bet": False, "public_profile": True,
    # streamer: who can watch, planning ahead, going live when the box connects, reactions over the picture
    "visibility": "public", "schedule_ahead": False, "auto_start": False, "reactions": True, "stream_setup": False, "stream_game": "",
    "invite_v": 1, "role": "", "email_2fa": False,
}


# ---- small helpers -------------------------------------------------------------------------------------------
def prefs_of(u):
    try:
        saved = json.loads(u.get("prefs") or "{}")
    except ValueError:
        saved = {}
    out = json.loads(json.dumps(DEFAULT_PREFS))
    for k, v in saved.items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k].update({kk: vv for kk, vv in v.items() if kk in out[k]})
        elif k in out:
            out[k] = v
    return out


def handle_of(u):
    """The public @name: the chosen username, else the part of the email before the @ (cleaned)."""
    if not u:
        return "unknown"
    h = u.get("username") or u.get("owner_username")
    if h:
        return h
    email = u.get("email") or u.get("owner_email") or ""
    return re.sub(r"[^A-Za-z0-9_]", "", email.split("@")[0])[:20] or "player"


def ensure_username(u):
    """Gives an account a unique @username the first time it is needed. -> the username."""
    if u.get("username"):
        return u["username"]
    base = (re.sub(r"[^A-Za-z0-9_]", "", u["email"].split("@")[0]) or "player")[:16]
    if len(base) < 3:
        base = (base + "player")[:8]
    name = base
    while db.username_taken(name, u["id"]):
        name = f"{base}{secrets.randbelow(10000):04d}"
    db.update_profile(u["id"], username=name)
    u["username"] = name
    return name


def display_of(u):
    return (u.get("name") or "").strip() or handle_of(u)


def game_of(dev):
    try:
        p = json.loads(dev.get("owner_prefs") or "{}")
    except ValueError:
        p = {}
    if p.get("stream_game") in GAMES:                 # chosen when they pressed Go Live
        return p["stream_game"]
    interests = p.get("interests") or []
    return interests[0] if interests else "Football"


def ensure_wallet(uid):
    """Everybody starts with WELCOME_COINS play coins (once, whichever request comes first)."""
    if db.wallet_has(uid, "welcome"):
        return
    try:
        db.run("INSERT INTO wallet_entries (id, user_id, kind, amount, ref, note, created) VALUES (?, ?, 'welcome', ?, NULL, ?, ?)",
               ("0" * 20 + uid[:12], uid, WELCOME_COINS, "Welcome play coins", db.now()))
    except Exception:
        pass                                      # a parallel request already granted it (the id is fixed)


def fmt(n):
    return f"{int(n):,}"


def notify(uid, kind, title, body="", amount=None, ref=None, pref=None):
    """Adds an in-app notification unless the user switched that kind off in Settings."""
    u = db.user_by_id(uid)
    if not u:
        return
    if pref and not prefs_of(u)["push"].get(pref, True):
        return
    db.add_notification(uid, kind, title, body, amount, ref)


# ---- worker state (what the game looks like right now) -----------------------------------------------------------
_state_cache = {}      # device id -> (time, state)
_ctx = {}              # filled by setup(): worker_base, view_secret, ...


def view_token(did, minutes=30):
    return sec.sign({"kind": "view", "dev": did, "exp": int(time.time() + minutes * 60)}, _ctx["view_secret"])


def fetch_state(dev, max_age=2.0):
    """The worker's /state for this device, or None when there is no worker or it does not answer."""
    did = dev["id"]
    hit = _state_cache.get(did)
    if hit and time.time() - hit[0] < max_age:
        return hit[1]
    state = None
    base = _ctx["worker_base"](dev)
    if base:
        try:
            r = requests.get(f"{base}/state", params={"vt": view_token(did, 2)}, timeout=2.5)
            state = r.json() if r.ok else None
        except Exception:
            state = None
    _state_cache[did] = (time.time(), state)
    return state


def is_live(dev):
    return bool(dev and dev.get("owner_id") and dev.get("live_until", 0) > time.time())


# ---- settlement (called from index.py as well) ---------------------------------------------------------------------
def all_time_ranks():
    return {r["user_id"]: i + 1 for i, r in enumerate(db.leaderboard_rows())}


def settle_device(did, score, events, final, sp=None):
    """Decide this game's open bets from the score and events. Safe to call again: a bet closes only once."""
    bets = db.open_bets_for_device(did)
    if not bets:
        return 0
    before = all_time_ranks()
    done = {}
    goals = [{"team": e.get("team"), "minute": e.get("minute"), "score": e.get("score")}
             for e in (events or []) if e.get("event") == "goal"]
    sc = f"{int(score[0])}-{int(score[1])}" if score else "0-0"
    for b in bets:
        res = odds.settle(b, score, events, final, sp)
        if not res:
            continue
        status, note = res
        if status == "void":
            void_bet(b, note)
            continue
        pay = odds.payout(b["stake"], b["odds"]) if status == "won" else 0
        detail = {"score": sc, "final": final, "goals": goals if b["market"] not in odds.PIECES else []}
        if b.get("currency") == "NGN":                    # real money: bet row and ledger move in one transaction
            closed = cash.settle_bet(b, status, pay, note, detail)
        else:
            closed = db.settle_bet(b["id"], status, pay, note, detail)
            if closed and pay:
                db.wallet_add(b["user_id"], "bet_win", pay, ref=b["id"], note=f"Bet won: {market_title(b)}")
        if closed:
            done.setdefault(b["user_id"], []).append((b, status, pay, note))
    after = all_time_ranks() if done else {}
    for uid, items in done.items():
        for b, status, pay, note in items:
            title_ = "You Won Your Bet!" if status == "won" else "You Lost Your Bet"
            notify(uid, "bet_won" if status == "won" else "bet_lost", title_,
                   f"{market_title(b)}: {pick_label(b)} · {note}", None if b.get("currency") == "NGN" else (pay if status == "won" else -b["stake"]), b["id"], "bet_settled")
            _email_settled(uid, b, status, pay, note)
        if uid in before and uid in after and after[uid] < before[uid]:
            up = before[uid] - after[uid]
            notify(uid, "rank_up", f"You Moved up {up} Place{'s' if up != 1 else ''}!",
                   f"You're now ranked #{after[uid]} on the all-time leaderboard", None, f"{before[uid]}>{after[uid]}", "rank")
        elif uid not in before and uid in after:
            notify(uid, "rank_up", "You're on the leaderboard!", f"You're now ranked #{after[uid]} on the all-time leaderboard",
                   None, f"new>{after[uid]}", "rank")
    return sum(len(v) for v in done.values())


def void_bet(b, why):
    """Refund one open bet. -> True if this call closed it."""
    if b.get("currency") == "NGN":
        closed = cash.settle_bet(b, "void", b["stake"], why)
    else:
        closed = db.settle_bet(b["id"], "void", b["stake"], why)
        if closed:
            db.wallet_add(b["user_id"], "bet_refund", b["stake"], ref=b["id"], note=f"Bet refunded: {market_title(b)}")
    if closed:
        notify(b["user_id"], "bet_void", "Bet Refunded", f"{market_title(b)}: {pick_label(b)} · {why}", None if b.get("currency") == "NGN" else b["stake"], b["id"], "bet_settled")
    return closed


def void_open_bets(did, why="The game ended before this bet could be decided."):
    """Refund every open bet on this game (stream ended without a result, or the game vanished)."""
    return sum(1 for b in db.open_bets_for_device(did) if void_bet(b, why))


def notify_went_live(dev):
    """Tell the people who have bet on this streamer before that the game is on again."""
    streamer = handle_of(dev)
    for uid in set(db.device_bettors(dev["id"])) | set(rs.reminded_about(dev.get("owner_id"))):
        if uid == dev.get("owner_id") or not rs.may_watch(dev, {"id": uid}) or db.notification_exists(uid, "game_live", dev["id"], db.now() - 1800):
            continue
        notify(uid, "game_live", f"@{streamer} Just Went Live", f"{game_of(dev)} · tap to watch and bet", None, dev["id"], "game_live")


def _email_settled(uid, b, status, pay, note):
    u = db.user_by_id(uid)
    if not u or not prefs_of(u)["email"].get("bet_settled"):
        return
    try:
        res = f"You won {fmt(pay)} play coins" if status == "won" else f"You lost {fmt(b['stake'])} play coins"
        mail.send(u["email"], "Your bet was settled", f"{market_title(b)}: {pick_label(b)} at {b['odds']:.2f}\n{note}\n{res}\n")
    except Exception as e:
        print("could not send bet email:", e, flush=True)


def market_title(b):
    return odds.MARKETS.get(b["market"], {}).get("title", b["market"])


def pick_label(b):
    return odds.MARKETS.get(b["market"], {}).get("picks", {}).get(b["pick"], b["pick"])


def refresh_device(dev):
    """Lazy settlement for games people are betting on: use the worker's live score, void bets on dead games."""
    open_bets = db.open_bets_for_device(dev["id"])
    if not open_bets:
        return
    state = fetch_state(dev) if is_live(dev) else None
    if state and state.get("score") is not None:
        settle_device(dev["id"], state["score"], state.get("events") or [], final=state.get("phase") == "full_time", sp=state.get("set_pieces"))
    elif not is_live(dev) and time.time() - min(b["placed_at"] for b in open_bets) > VOID_AFTER_SECONDS:
        void_open_bets(dev["id"])


# ---- views -----------------------------------------------------------------------------------------------------------
def bet_view(b, dev=None, state=None):
    out = {"id": b["id"], "device_id": b["device_id"], "game": b["game"], "market": b["market"],
           "market_title": market_title(b), "pick": b["pick"], "pick_label": pick_label(b), "odds": b["odds"],
           "stake": b["stake"], "currency": b.get("currency") or "PLAY", "status": b["status"], "potential": odds.payout(b["stake"], b["odds"]),
           "payout": b["payout"], "placed_at": b["placed_at"], "settled_at": b.get("settled_at"),
           "minute_at_bet": b.get("minute_at_bet"), "note": b.get("note", ""),
           "stream": (dev or {}).get("name") or b["device_id"], "streamer": handle_of(dev) if dev else None}
    if b["status"] == "open" and state:
        sc = state.get("score") or [0, 0]
        out["live"] = {"score": [sc[0], sc[1]], "minute": state.get("minute") or state.get("clock")}
    return out


def week_start():
    t = time.localtime()
    return int(time.time()) - t.tm_wday * 86400 - (t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec)


def day_start():
    t = time.localtime()
    return int(time.time()) - (t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec)


def board_row(r, rank, currency="PLAY"):
    won, settled = int(r["won"]), int(r["settled"])
    return {"rank": rank, "username": handle_of(r), "name": (r.get("name") or "").strip() or handle_of(r),
            "wagered": int(r["wagered"]), "won": won, "tier": odds.tier(won // 100 if currency == "NGN" else won),
            "win_rate": round(100 * int(r["wins"]) / settled) if settled else 0}


def window(period, since, until):
    if period == "today":
        return day_start(), until
    if period == "week":
        return week_start(), until
    return int(since or 0), until


# ---- routes ------------------------------------------------------------------------------------------------------------
def setup(app, d):
    _ctx.update(worker_base=d.worker_base, view_secret=d.view_secret)
    me = Depends(d.current_user)

    def int_arg(v, default=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    # ---------------- wallet ----------------
    def wallet_info(u):
        ensure_wallet(u["id"])
        last = db.wallet_last(u["id"], "daily")
        nxt = last + int(DAILY_HOURS * 3600)
        return {"balance": db.wallet_balance(u["id"]), "claim_amount": DAILY_COINS,
                "can_claim": time.time() >= nxt, "next_claim_at": nxt if time.time() < nxt else None,
                "currency": "play coins"}

    @app.get("/api/wallet")
    def wallet(user=me):
        return wallet_info(user)

    @app.post("/api/wallet/claim")
    def claim_coins(user=me):
        info = wallet_info(user)
        if not info["can_claim"]:
            raise HTTPException(409, {"code": "too_soon", "message": "You already claimed today's play coins.",
                                      "next_claim_at": info["next_claim_at"]})
        db.wallet_add(user["id"], "daily", DAILY_COINS, note="Daily play coins")
        notify(user["id"], "wallet", "Play Coins Added", f"{fmt(DAILY_COINS)} play coins were added to your wallet", DAILY_COINS, None, "wallet")
        return wallet_info(user)

    LABEL = {"welcome": "Welcome play coins", "daily": "Daily play coins", "bet_stake": "Bet placed",
             "bet_win": "Bet won", "bet_refund": "Bet refunded", "referral": "Referral reward"}

    @app.get("/api/wallet/transactions")
    def transactions(q: str = "", since: int = 0, until: int = 0, limit: int = 200, user=me):
        ensure_wallet(user["id"])
        rows = db.wallet_entries(user["id"], since, until or None, q.strip()[:60], min(max(limit, 1), 500))
        return {"balance": db.wallet_balance(user["id"]), "items": [
            {"id": r["id"], "kind": r["kind"], "label": LABEL.get(r["kind"], r["kind"]), "note": r["note"],
             "amount": r["amount"], "created": r["created"], "status": "Completed", "ref": r["ref"]} for r in rows]}

    # ---------------- games ----------------
    def game_card(dev, state, currency="PLAY"):
        sc = (state or {}).get("score") or [0, 0]
        tot = db.device_bet_totals(dev["id"], dev.get("live_since", 0), currency)
        return {"device_id": dev["id"], "name": dev["name"], "streamer": handle_of(dev), "game": game_of(dev),
                "score": [sc[0], sc[1]], "minute": (state or {}).get("minute") or (state or {}).get("clock"),
                "stream_live": bool((state or {}).get("stream_live")), "betting_open": odds.market_state(state)[0],
                "bets": tot["bets"], "bettors": tot["bettors"], "wagered": tot["wagered"], "viewers": rs.watching(dev["id"]),
                "invite_only": rs.owner_prefs(dev)["visibility"] == "invite", "since": dev.get("live_since", 0),
                "home": ((state or {}).get("home_team") or {}).get("name"), "away": ((state or {}).get("away_team") or {}).get("name")}

    def allowed(currency):
        """Naira only on markets whose results are dependable (CASH_MARKETS); play coins on all of them."""
        return CASH_MARKETS if currency == "NGN" else None

    def money(currency):
        return "NGN" if currency.upper() == "NGN" else "PLAY"

    @app.get("/api/games")
    def games(currency: str = "PLAY", user=me):
        """Every game that is live right now (any streamer's) and that this user may watch, with its score."""
        devs = [x for x in db.live_devices() if d.worker_base(x) and rs.may_watch(x, user)]
        with ThreadPoolExecutor(max_workers=8) as ex:
            states = list(ex.map(fetch_state, devs))
        return {"games": [game_card(x, s, money(currency)) for x, s in zip(devs, states) if s and s.get("ready", True)]}

    def live_device(did, user, invite=""):
        dev = db.device_with_owner(did)
        if not dev or not dev.get("owner_id"):
            raise HTTPException(404, "no such game")
        if not rs.may_watch(dev, user, invite):
            raise HTTPException(403, {"code": "invite_only", "message": "This stream is only for people the streamer invited. Ask them for their link."})
        return dev

    @app.get("/api/games/{device_id}")
    def game(device_id: str, currency: str = "PLAY", invite: str = "", user=me):
        dev = live_device(device_id, user, invite)
        ensure_wallet(user["id"])
        refresh_device(dev)
        live = is_live(dev)
        base = d.worker_base(dev) if live else None
        state = fetch_state(dev) if base else None
        if live and dev["owner_id"] != user["id"]:
            rs.saw(dev, user["id"])
        out = game_card(dev, state, money(currency))
        out.update(live=live, status="ready" if state else ("starting" if live else "offline"), own=dev["owner_id"] == user["id"],
                   markets=odds.markets(state, allowed(money(currency))), balance=db.wallet_balance(user["id"]),
                   my_open=[bet_view(b, dev, state) for b in db.bets_of(user["id"], "open") if b["device_id"] == dev["id"]],
                   min_stake=MIN_STAKE, max_stake=MAX_STAKE)
        if state:
            exp = int(time.time() + 30 * 60)
            vt = view_token(dev["id"])
            out.update(view_expires=exp, state_url=f"{base}/state?vt={vt}", summary_url=f"{base}/summary?vt={vt}",
                       stream_url=f"{base}/stream.mjpg?vt={vt}")
        return out

    @app.get("/api/games/{device_id}/markets")
    def game_markets(device_id: str, currency: str = "PLAY", user=me):
        dev = live_device(device_id, user)
        state = fetch_state(dev) if is_live(dev) else None
        return {"markets": odds.markets(state, allowed(money(currency))), "score": ((state or {}).get("score") or [0, 0]),
                "minute": (state or {}).get("minute"), "betting_open": odds.market_state(state)[0]}

    @app.get("/api/games/{device_id}/activity")
    def game_activity(device_id: str, currency: str = "PLAY", user=me):
        dev = live_device(device_id, user)
        since = dev.get("live_since", 0)
        recent = db.recent_bets_for_device(dev["id"], since, currency=money(currency))
        return {**db.device_bet_totals(dev["id"], since, money(currency)), **rs.social(dev), "viewers": rs.watching(dev["id"]),
                "recent": [{"username": handle_of(r), "stake": r["stake"], "pick_label": pick_label(r),
                            "market_title": market_title(r), "placed_at": r["placed_at"]} for r in recent]}

    @app.post("/api/games/{device_id}/bets")
    async def place_bet(device_id: str, request: Request, user=me):
        body = await request.json()
        market, pick = str(body.get("market", "")), str(body.get("pick", ""))
        if market not in odds.MARKETS or pick not in odds.MARKETS[market]["picks"]:
            raise HTTPException(400, "unknown bet")
        is_cash = str(body.get("currency", "PLAY")).upper() == "NGN"      # real money: the stake is whole kobo
        try:
            stake = int(body.get("stake_kobo" if is_cash else "stake"))
        except (TypeError, ValueError):
            raise HTTPException(400, "enter a whole number of kobo" if is_cash else "enter a whole number of play coins")
        if is_cash:
            if not cash.MIN_STAKE <= stake <= cash.MAX_STAKE:
                raise HTTPException(400, {"code": "bad_stake", "message": "That stake is outside the allowed range."})
        elif not MIN_STAKE <= stake <= MAX_STAKE:
            raise HTTPException(400, f"stakes run from {fmt(MIN_STAKE)} to {fmt(MAX_STAKE)} play coins")
        dev = live_device(device_id, user)
        if dev["owner_id"] == user["id"]:
            raise HTTPException(403, {"code": "own_game", "message": "You can't bet on your own stream."})
        state = fetch_state(dev, max_age=0) if is_live(dev) else None      # always the live picture: never price from a cached one
        current = odds.odds_for(state, market, pick, allowed("NGN" if is_cash else "PLAY"))
        if current is None:
            raise HTTPException(409, {"code": "market_closed", "message": "Betting on this market has closed. New markets open as the game continues."})
        try:
            seen = float(body["odds"]) if body.get("odds") is not None else None
        except (TypeError, ValueError):
            raise HTTPException(400, "bad odds")
        if seen is not None and abs(seen - current) > 0.004:
            raise HTTPException(409, {"code": "odds_changed", "message": "The odds changed.", "previous": seen, "odds": current,
                                      "potential": odds.payout(stake, current)})
        sc = state.get("score") or [0, 0]
        if is_cash:
            try:
                bid, replayed = cash.place_bet(user, dev, market, pick, current, stake, game_of(dev), int(sc[0]) + int(sc[1]),
                                               f"{int(sc[0])}-{int(sc[1])}", state.get("minute") or state.get("clock"),
                                               request.headers.get("idempotency-key", ""), odds.mark(state, market))
            except cash.CashError as e:
                raise HTTPException(e.status, {"code": e.code, "message": e.message, **e.extra})
            ensure_username(user)
            people.reward(user)
            import _ledger
            return {"bet": bet_view(db.bet(bid), dev, state), "balance_kobo": _ledger.balance(user["id"]), "replayed": replayed}
        ensure_wallet(user["id"])
        entry = db.wallet_spend(user["id"], "bet_stake", stake, note=f"Bet placed: {odds.MARKETS[market]['title']}")
        if not entry:
            raise HTTPException(402, {"code": "insufficient_balance", "message": "Insufficient balance.",
                                      "balance": db.wallet_balance(user["id"]), "stake": stake})
        ensure_username(user)
        bid = db.create_bet(user["id"], dev["id"], game_of(dev), market, pick, current, stake, int(sc[0]) + int(sc[1]),
                            f"{int(sc[0])}-{int(sc[1])}", state.get("minute") or state.get("clock"), odds.mark(state, market))
        db.run("UPDATE wallet_entries SET ref = ? WHERE id = ?", (bid, entry))
        people.reward(user)
        return {"bet": bet_view(db.bet(bid), dev, state), "balance": db.wallet_balance(user["id"])}

    # ---------------- my bets ----------------
    @app.get("/api/bets")
    def my_bets(status: str = "all", since: int = 0, until: int = 0, currency: str = "", user=me):
        for did in {b["device_id"] for b in db.bets_of(user["id"], "open")}:
            dev = db.device_with_owner(did)
            if dev:
                refresh_device(dev)
        rows = db.bets_of(user["id"], None, since, until or None)
        if currency:
            rows = [b for b in rows if (b.get("currency") or "PLAY") == money(currency)]
        devs, states = {}, {}
        for b in rows:
            if b["device_id"] not in devs:
                devs[b["device_id"]] = db.device_with_owner(b["device_id"])
                states[b["device_id"]] = (_state_cache.get(b["device_id"]) or (0, None))[1] if b["status"] == "open" else None
        counted = [b for b in rows if b["status"] != "void"]
        settled = [b for b in counted if b["status"] in ("won", "lost")]
        shown = [b for b in rows if status == "all" or (status == "active" and b["status"] == "open")
                 or (status == "settled" and b["status"] != "open")]
        wins = sum(1 for b in settled if b["status"] == "won")
        return {"summary": {"wagered": sum(b["stake"] for b in counted), "won": sum(b["payout"] for b in settled if b["status"] == "won"),
                            "win_rate": round(100 * wins / len(settled)) if settled else 0},
                "counts": {"all": len(rows), "settled": sum(1 for b in rows if b["status"] != "open"),
                           "active": sum(1 for b in rows if b["status"] == "open")},
                "bets": [bet_view(b, devs[b["device_id"]], states[b["device_id"]]) for b in shown]}

    @app.get("/api/bets/{bet_id}")
    def bet_detail(bet_id: str, user=me):
        b = db.bet(bet_id) if re.fullmatch(r"[0-9a-f]{32}", bet_id) else None
        if not b or b["user_id"] != user["id"]:
            raise HTTPException(404, "no such bet")
        dev = db.device_with_owner(b["device_id"])
        if b["status"] == "open" and dev:
            refresh_device(dev)
            b = db.bet(bet_id)
        state = (_state_cache.get(b["device_id"]) or (0, None))[1] if b["status"] == "open" else None
        out = bet_view(b, dev, state)
        steps = [{"label": "Bet placed", "at": b["placed_at"], "tone": "ok", "note": f"{fmt(b['stake'])} on {pick_label(b)} at {b['odds']:.2f}"}]
        det = b.get("detail") or {}
        if b["status"] == "open":
            sc = (state or {}).get("score")
            steps.append({"label": "Game in progress", "tone": "warn",
                          "note": f"Score {sc[0]}-{sc[1]}" if sc else f"Score when placed {b.get('score_at_bet') or '0-0'}"})
            steps.append({"label": "Settlement pending", "tone": "muted", "note": "Settles when the event happens or at full time"})
        else:
            for g in det.get("goals", [])[int(b["goals_at_bet"]):]:
                steps.append({"label": f"{(g.get('team') or '').capitalize()} scored" + (f" — {g['score']}" if g.get("score") else ""),
                              "tone": "muted", "note": g.get("minute") or ""})
            tone = "ok" if b["status"] == "won" else "bad" if b["status"] == "lost" else "muted"
            label = {"won": f"Settled — won · {fmt(b['payout'])} added", "lost": f"Settled — lost · {fmt(b['stake'])} deducted",
                     "void": f"Refunded · {fmt(b['stake'])} returned"}[b["status"]]
            steps.append({"label": label, "at": b["settled_at"], "tone": tone, "note": b.get("note", "")})
        out["timeline"] = steps
        live_sc = (state or {}).get("score")
        out["final_score"] = det.get("score") if b["status"] != "open" else ("-".join(map(str, live_sc)) if live_sc else None)
        return out

    # ---------------- leaderboard ----------------
    @app.get("/api/leaderboard")
    def leaderboard(period: str = "all", game: str = "", since: int = 0, until: int = 0, page: int = 1, per_page: int = 12,
                    currency: str = "PLAY", user=me):
        lo, hi = window(period, since, until or None)
        rows = [r for r in db.leaderboard_rows(lo, hi, game if game in GAMES else None, money(currency))
                if r["user_id"] == user["id"] or prefs_of(r)["public_profile"]]
        ranked = [board_row(r, i + 1, money(currency)) for i, r in enumerate(rows)]
        per_page = min(max(per_page, 1), 50)
        page = max(page, 1)
        mine = next((board_row(r, i + 1, money(currency)) for i, r in enumerate(rows) if r["user_id"] == user["id"]), None)
        return {"podium": ranked[:3], "rows": ranked[(page - 1) * per_page: page * per_page], "total": len(ranked),
                "page": page, "per_page": per_page, "me": mine, "me_username": ensure_username(user)}

    @app.get("/api/leaderboard/users/{username}")
    def bettor(username: str, currency: str = "PLAY", user=me):
        u = db.user_by_username(username) if USERNAME_RE.match(username) else None
        if not u or u.get("deactivated") or (u["id"] != user["id"] and not prefs_of(u)["public_profile"]):
            raise HTTPException(404, "no such bettor")
        cur = money(currency)
        rows = [r for r in db.leaderboard_rows(currency=cur) if r["user_id"] == u["id"] or prefs_of(r)["public_profile"]]
        mine = next(((i + 1, r) for i, r in enumerate(rows) if r["user_id"] == u["id"]), None)
        wk = [r for r in db.leaderboard_rows(week_start(), currency=cur) if r["user_id"] == u["id"] or prefs_of(r)["public_profile"]]
        wk_rank = next((i + 1 for i, r in enumerate(wk) if r["user_id"] == u["id"]), None)
        all_bets = [b for b in db.bets_of(u["id"], None, 0, None, 1000) if (b.get("currency") or "PLAY") == cur]
        row = mine[1] if mine else None
        settled = [b for b in all_bets if b["status"] in ("won", "lost")]
        recent = []
        for b in settled[:5]:
            dev = db.device_with_owner(b["device_id"])
            recent.append(bet_view(b, dev))
        return {"username": handle_of(u), "name": display_of(u), "bio": u.get("bio", ""),
                "tier": odds.tier(int(row["won"]) // (100 if cur == "NGN" else 1)) if row else "Bronze", "rank": mine[0] if mine else None, "week_rank": wk_rank,
                "total_won": int(row["won"]) if row else 0,
                "win_rate": round(100 * int(row["wins"]) / int(row["settled"])) if row and int(row["settled"]) else 0,
                "bets_placed": sum(1 for b in all_bets if b["status"] != "void"),
                "best_odds": float(row["best_odds"]) if row else 0, "biggest_win": int(row["biggest_win"]) if row else 0,
                "recent": recent, "you": u["id"] == user["id"]}

    # ---------------- notifications ----------------
    @app.get("/api/notifications")
    def notifications(category: str = "all", limit: int = 100, user=me):
        rs.due_reminders(user["id"])
        kinds = CATEGORY.get(category)
        rows = db.notifications_of(user["id"], kinds, min(max(limit, 1), 200))
        unread = db.unread_by_kind(user["id"])
        counts = {c: sum(unread.get(k, 0) for k in ks) for c, ks in CATEGORY.items()}
        counts["all"] = sum(counts.values())
        return {"unread": counts, "items": [{"id": r["id"], "kind": r["kind"], "category": KIND_CATEGORY.get(r["kind"], "bets"),
                                              "title": r["title"], "body": r["body"], "amount": r["amount"], "ref": r["ref"],
                                              "created": r["created"], "is_read": bool(r["is_read"])} for r in rows]}

    @app.post("/api/notifications/read")
    async def read_notifications(request: Request, user=me):
        raw = await request.body()
        body = json.loads(raw) if raw else {}
        db.mark_read(user["id"], str(body["id"]) if body.get("id") else None)
        return {"ok": True}

    # ---------------- account settings ----------------
    def check_password(u, pw):
        if not sec.check_secret(str(pw or ""), u["pw_salt"], u["pw_hash"]):
            if d.limiter.blocked("pw:" + u["id"]):
                raise HTTPException(429, "too many wrong passwords; wait a few minutes")
            d.limiter.failed("pw:" + u["id"])
            raise HTTPException(400, "that password is not right")

    @app.get("/api/me/prefs")
    def get_prefs(user=me):
        return prefs_of(user)

    @app.put("/api/me/prefs")
    async def put_prefs(request: Request, user=me):
        body = await request.json()
        p = prefs_of(user)
        for grp in ("push", "email"):
            for k, v in (body.get(grp) or {}).items():
                if k in p[grp]:
                    p[grp][k] = bool(v)
        for k in ("sound", "haptics", "confirm_bet", "public_profile", "schedule_ahead", "auto_start", "reactions", "stream_setup"):
            if k in body:
                p[k] = bool(body[k])
        if "watch" in body:
            p["watch"] = [g for g in GAMES if g in (body["watch"] or [])]
        if body.get("visibility") in ("public", "invite"):
            p["visibility"] = body["visibility"]
        if body.get("role") in ("bettor", "streamer"):
            p["role"] = body["role"]
        if "default_stake" in body:
            try:
                p["default_stake"] = min(max(int(body["default_stake"]), 1), 500_000)
            except (TypeError, ValueError):
                raise HTTPException(400, "enter a whole number")
        if "interests" in body:
            picks = [g for g in GAMES if g in (body["interests"] or [])]
            if not picks:
                raise HTTPException(400, "select at least one game")
            p["interests"] = picks
        db.set_prefs(user["id"], p)
        return p

    @app.post("/api/me/password")
    async def change_password(request: Request, user=me):
        body = await request.json()
        check_password(user, body.get("current"))
        new = str(body.get("password", ""))
        if len(new) < 8:
            raise HTTPException(400, "password must be at least 8 characters")
        salt = sec.new_salt()
        db.set_password(user["id"], salt, sec.hash_secret(new, salt))
        db.bump_epoch(user["id"])                               # every other device is signed out
        return d.session_for(db.user_by_id(user["id"]), request)

    @app.post("/api/me/logout-others")
    def logout_others(request: Request, user=me):
        db.bump_epoch(user["id"])
        return d.session_for(db.user_by_id(user["id"]), request)

    def code_hash(code):
        return hashlib.sha256((d.session_secret + "email:" + code).encode()).hexdigest()[:20]

    @app.post("/api/me/email/start")
    async def email_start(request: Request, user=me):
        body = await request.json()
        email = str(body.get("email", "")).strip().lower()
        if not d.email_re.match(email) or len(email) > 200:
            raise HTTPException(400, "enter a valid email address")
        if email == user["email"]:
            raise HTTPException(400, "that is already your email address")
        if db.user_by_email(email):
            raise HTTPException(409, "an account with this email already exists")
        if d.limiter.blocked("emailchg:" + user["id"]):
            raise HTTPException(429, "too many attempts; wait a few minutes")
        d.limiter.failed("emailchg:" + user["id"])
        code = f"{secrets.randbelow(1_000_000):06d}"
        ticket = sec.sign({"kind": "email_change", "uid": user["id"], "email": email, "h": code_hash(code),
                           "exp": int(time.time() + 600)}, d.session_secret)
        mail.send(email, "Your FastBet verification code", f"Your code is {code}. It works for 10 minutes.\n\n"
                  "If you did not ask to change your email address, ignore this message.")
        a, _, dom = email.partition("@")
        return {"ticket": ticket, "masked": f"{a[:2]}{'*' * max(len(a) - 2, 3)}@{dom}"}

    @app.post("/api/me/email/confirm")
    async def email_confirm(request: Request, user=me):
        body = await request.json()
        if d.limiter.blocked("emailcode:" + user["id"]):
            raise HTTPException(429, "too many wrong codes; ask for a new one in a few minutes")
        p = sec.verify(str(body.get("ticket", "")), d.session_secret)
        ok = (p and p.get("kind") == "email_change" and p["uid"] == user["id"]
              and secrets.compare_digest(p["h"], code_hash(str(body.get("code", "")).strip())))
        if not ok:
            d.limiter.failed("emailcode:" + user["id"])
            raise HTTPException(400, "that code is wrong or has expired")
        if db.user_by_email(p["email"]):
            raise HTTPException(409, "an account with this email already exists")
        db.set_email(user["id"], p["email"])
        db.run("UPDATE users SET email_verified = 1 WHERE id = ?", (user["id"],))
        return {"email": p["email"]}

    def note_reason(user, what, body):
        """Why somebody leaves (optional), kept with the support messages."""
        why = str(body.get("reason", "")).strip()[:200]
        if why:
            db.run("INSERT INTO user_messages (id, user_id, topic, body, status, created) VALUES (?, ?, ?, ?, 'closed', ?)",
                   (db.ordered_id(), user["id"], what, why, db.now()))

    @app.post("/api/me/deactivate")
    async def deactivate(request: Request, user=me):
        body = await request.json()
        check_password(user, body.get("password"))
        note_reason(user, "Deactivated", body)
        db.set_deactivated(user["id"], True)
        db.bump_epoch(user["id"])
        return {"ok": True}

    @app.delete("/api/me")
    async def delete_account(request: Request, user=me):
        body = await request.json()
        check_password(user, body.get("password"))
        if any(x["live_until"] > time.time() for x in db.devices_of(user["id"])):
            raise HTTPException(409, "end your live stream first")
        db.delete_user(user["id"])
        return {"ok": True}


import _routes_people as people  # noqa: E402  (at the end: they import this module)
import _routes_stream as rs  # noqa: E402
