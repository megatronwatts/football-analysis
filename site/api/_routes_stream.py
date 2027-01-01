"""Streamer set-up, scheduled streams, invite-only streams, viewers, chat and reactions, support messages.

The functions at the top are used by index.py (Go Live / End Stream / the box's heartbeat) and _routes_bets.py (who may watch).
"""
import hashlib
import hmac
import os
import re
import time

from fastapi import Depends, HTTPException, Request

import _mail as mail
import _routes_bets as rb
import _routes_people as people
import _security as sec
import _store as db

SIDES = ("home", "away")
EMOJI = ("fire", "love", "clap", "zap", "wow")
TOPICS = ("Account", "Deposits and withdrawals", "Bets", "Streaming and FastBox", "Something else")
VIEWER_TTL = 20                        # seconds without a poll before somebody no longer counts as watching
_viewers = {}                          # device id -> {user id: last seen}
_counted = set()                       # (stream id, user id) already stored
_chat = sec.Limiter(limit=12, window=60)
_react = sec.Limiter(limit=60, window=60)
_misc = sec.Limiter(limit=10, window=3600)


# ---- who may watch --------------------------------------------------------------------------------------------
def owner_prefs(dev):
    return rb.prefs_of({"prefs": dev.get("owner_prefs")})


def invite_code(owner_id, version):
    return sec.b64(hmac.new(rb._ctx["view_secret"].encode(), f"invite:{owner_id}:{version}".encode(), hashlib.sha256).digest())[:20]


def may_watch(dev, user, code=""):
    """Public streams: everybody. Invite-only: the streamer, and whoever once opened the streamer's invite link."""
    if dev["owner_id"] == user["id"]:
        return True
    p = owner_prefs(dev)
    if p["visibility"] != "invite":
        return True
    if db.one("SELECT user_id FROM invites WHERE owner_id = ? AND user_id = ?", (dev["owner_id"], user["id"])):
        return True
    if code and hmac.compare_digest(code.encode(), invite_code(dev["owner_id"], p["invite_v"]).encode()):
        db.run("INSERT INTO invites (owner_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (dev["owner_id"], user["id"]))
        return True
    return False


# ---- one row per stream ----------------------------------------------------------------------------------------
def open_stream(did):
    return db.one("SELECT * FROM streams WHERE device_id = ? AND ended = 0 ORDER BY started DESC", (did,))


def begin_stream(dev):
    now = db.now()
    db.run("UPDATE streams SET ended = ? WHERE device_id = ? AND ended = 0", (now, dev["id"]))    # one that ran out without End Stream
    db.run("INSERT INTO streams (id, device_id, owner_id, game, started) VALUES (?, ?, ?, ?, ?)",
           (db.ordered_id(), dev["id"], dev["owner_id"], rb.game_of(dev), now))
    _viewers.pop(dev["id"], None)


def end_stream(did):
    """Close the running stream. -> its figures for the Stream Ended pop-up, or None."""
    s = open_stream(did)
    if not s:
        return None
    now = db.now()
    db.run("UPDATE streams SET ended = ? WHERE id = ?", (now, s["id"]))
    _viewers.pop(did, None)
    return {"duration": now - s["started"], "peak_viewers": s["peak"], "play": db.device_bet_totals(did, s["started"]),
            "cash": db.device_bet_totals(did, s["started"], "NGN")}


def watching(did):
    t = time.time()
    seen = _viewers.get(did) or {}
    return sum(1 for x in list(seen.values()) if t - x < VIEWER_TTL)


def saw(dev, uid):
    """Somebody other than the streamer is looking at this game right now."""
    _viewers.setdefault(dev["id"], {})[uid] = time.time()
    s = open_stream(dev["id"])
    if not s:
        return
    if (s["id"], uid) not in _counted:
        db.run("INSERT INTO stream_viewers (stream_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (s["id"], uid))
        _counted.add((s["id"], uid))
    n = watching(dev["id"])
    if n > s["peak"]:
        db.run("UPDATE streams SET peak = ? WHERE id = ? AND peak < ?", (n, s["id"], n))


def should_auto_start(dev):
    """The box has just come back (it was away for two minutes or more) and its owner asked for streams to start by themselves."""
    if not dev.get("owner_id") or dev.get("live_until", 0) > time.time() or time.time() - dev.get("last_seen", 0) < 120:
        return False
    return bool(rb.prefs_of(db.user_by_id(dev["owner_id"]) or {})["auto_start"])


# ---- reminders ---------------------------------------------------------------------------------------------------
def due_reminders(uid):
    """Called when the user's notifications are read: turns reminders that are due into notifications."""
    now = db.now()
    for r in db.run("SELECT r.schedule_id, s.game, s.starts_at, s.user_id AS owner FROM reminders r JOIN schedules s ON s.id = r.schedule_id "
                    "WHERE r.user_id = ? AND r.notified = 0 AND s.starts_at <= ? AND s.starts_at > ?", (uid, now + 300, now - 1800)):
        if not db.run("UPDATE reminders SET notified = 1 WHERE schedule_id = ? AND user_id = ? AND notified = 0 RETURNING user_id", (r["schedule_id"], uid)):
            continue
        devs = db.devices_of(r["owner"])
        mins = max(0, round((r["starts_at"] - now) / 60))
        rb.notify(uid, "reminder", f"Game Starting in {mins} Minute{'' if mins == 1 else 's'}" if mins else "Game Starting Now",
                  f"{r['game']} · @{rb.handle_of(db.user_by_id(r['owner']))} · You set a reminder", None, devs[0]["id"] if devs else None, "reminder")


def reminded_about(owner_id):
    """Users who asked to be reminded of a stream this streamer planned for about now."""
    now = db.now()
    return [r["user_id"] for r in db.run("SELECT DISTINCT r.user_id FROM reminders r JOIN schedules s ON s.id = r.schedule_id "
                                         "WHERE s.user_id = ? AND s.starts_at BETWEEN ? AND ?", (owner_id, now - 7200, now + 3600))]


# ---- chat and reactions -----------------------------------------------------------------------------------------------
def social(dev):
    since = dev.get("live_since", 0)
    rows = db.run("SELECT c.id, c.body, c.created, c.user_id, u.username, u.email FROM comments c JOIN users u ON u.id = c.user_id "
                  "WHERE c.device_id = ? AND c.created >= ? ORDER BY c.created DESC, c.id DESC LIMIT 40", (dev["id"], since))
    counts = {s: {e: 0 for e in EMOJI} for s in SIDES}
    for r in db.run("SELECT side, emoji, n FROM reactions WHERE device_id = ? AND since = ?", (dev["id"], since)):
        if r["side"] in counts and r["emoji"] in EMOJI:
            counts[r["side"]][r["emoji"]] = int(r["n"])
    return {"comments": [{"id": r["id"], "username": rb.handle_of(r), "body": r["body"], "created": r["created"]} for r in rows],
            "reactions": counts, "reactions_on": owner_prefs(dev)["reactions"]}


def setup(app, d):
    me = Depends(d.current_user)

    def watchable(did, user):
        dev = db.device_with_owner(did)
        if not dev or not dev.get("owner_id"):
            raise HTTPException(404, "no such game")
        if not may_watch(dev, user):
            raise HTTPException(403, {"code": "invite_only", "message": "This stream is only for people the streamer invited."})
        return dev

    # ---------------- scheduled streams ----------------
    def view(s, uid, owner=None):
        n = db.one("SELECT COUNT(*) AS n FROM reminders WHERE schedule_id = ?", (s["id"],))
        mine = db.one("SELECT user_id FROM reminders WHERE schedule_id = ? AND user_id = ?", (s["id"], uid))
        return {"id": s["id"], "game": s["game"], "starts_at": s["starts_at"], "visibility": s["visibility"], "interested": int(n["n"]),
                "reminded": bool(mine), "own": s["user_id"] == uid, "streamer": rb.handle_of(owner or db.user_by_id(s["user_id"]))}

    @app.get("/api/schedules")
    def upcoming(user=me):
        rows = db.run("SELECT * FROM schedules WHERE starts_at > ? ORDER BY starts_at LIMIT 100", (db.now() - 900,))
        invited = {r["owner_id"] for r in db.run("SELECT owner_id FROM invites WHERE user_id = ?", (user["id"],))}
        return {"items": [view(s, user["id"]) for s in rows if s["visibility"] == "public" or s["user_id"] == user["id"] or s["user_id"] in invited]}

    @app.post("/api/schedules")
    async def add_schedule(request: Request, user=me):
        body = await request.json()
        game, vis = str(body.get("game", "")), str(body.get("visibility", "public"))
        try:
            at = int(body.get("starts_at"))
        except (TypeError, ValueError):
            raise HTTPException(400, "choose a date and time")
        if game not in rb.GAMES or vis not in ("public", "invite"):
            raise HTTPException(400, "choose a game and who can watch")
        if not db.now() + 60 <= at <= db.now() + 180 * 86400:
            raise HTTPException(400, "choose a time in the future, within six months")
        if not db.devices_of(user["id"]):
            raise HTTPException(409, "set up your FastBox first")
        n = db.one("SELECT COUNT(*) AS n FROM schedules WHERE user_id = ? AND starts_at > ?", (user["id"], db.now()))
        if int(n["n"]) >= 20:
            raise HTTPException(409, "you already have 20 streams planned; remove one first")
        sid = db.ordered_id()
        db.run("INSERT INTO schedules (id, user_id, game, starts_at, visibility, created) VALUES (?, ?, ?, ?, ?, ?)",
               (sid, user["id"], game, at, vis, db.now()))
        return view(db.one("SELECT * FROM schedules WHERE id = ?", (sid,)), user["id"], user)

    def schedule(sid, user):
        s = db.one("SELECT * FROM schedules WHERE id = ?", (sid,))
        if not s or not (s["visibility"] == "public" or s["user_id"] == user["id"]
                         or db.one("SELECT user_id FROM invites WHERE owner_id = ? AND user_id = ?", (s["user_id"], user["id"]))):
            raise HTTPException(404, "no such stream")
        return s

    @app.delete("/api/schedules/{sid}")
    def drop_schedule(sid: str, user=me):
        if schedule(sid, user)["user_id"] != user["id"]:
            raise HTTPException(404, "no such stream")
        db.run("DELETE FROM reminders WHERE schedule_id = ?", (sid,))
        db.run("DELETE FROM schedules WHERE id = ?", (sid,))
        return {"ok": True}

    @app.post("/api/schedules/{sid}/reminder")
    def remind(sid: str, user=me):
        s = schedule(sid, user)
        db.run("INSERT INTO reminders (schedule_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING", (sid, user["id"]))
        return view(s, user["id"])

    @app.delete("/api/schedules/{sid}/reminder")
    def unremind(sid: str, user=me):
        s = schedule(sid, user)
        db.run("DELETE FROM reminders WHERE schedule_id = ? AND user_id = ?", (sid, user["id"]))
        return view(s, user["id"])

    # ---------------- the streamer's own hub ----------------
    @app.get("/api/me/streaming")
    def streaming(user=me):
        rows = db.run("SELECT game, COUNT(*) AS n FROM streams WHERE owner_id = ? GROUP BY game ORDER BY n DESC", (user["id"],))
        v = db.one("SELECT COUNT(*) AS n FROM stream_viewers v JOIN streams s ON s.id = v.stream_id WHERE s.owner_id = ?", (user["id"],))
        return {"streams": sum(int(r["n"]) for r in rows), "viewers": int(v["n"]), "most_played": rows[0]["game"] if rows else None,
                "invite": invite_code(user["id"], rb.prefs_of(user)["invite_v"])}

    @app.post("/api/me/invite/reset")
    def reset_invite(user=me):
        """A new invite link. The old one stops working and everybody who used it is removed."""
        p = rb.prefs_of(user)
        p["invite_v"] += 1
        db.set_prefs(user["id"], p)
        db.run("DELETE FROM invites WHERE owner_id = ?", (user["id"],))
        return {"invite": invite_code(user["id"], p["invite_v"])}

    # ---------------- chat and reactions ----------------
    @app.post("/api/games/{device_id}/comments")
    async def comment(device_id: str, request: Request, user=me):
        text = re.sub(r"\s+", " ", str((await request.json()).get("body", ""))).strip()[:200]
        dev = watchable(device_id, user)
        if not text:
            raise HTTPException(400, "write something first")
        if not rb.is_live(dev):
            raise HTTPException(409, "this game is not live")
        if user.get("status") == "suspended":
            raise HTTPException(403, "this account is suspended")
        if _chat.blocked(user["id"]):
            raise HTTPException(429, "you are sending messages too fast")
        _chat.failed(user["id"])
        rb.ensure_username(user)
        db.run("INSERT INTO comments (id, device_id, user_id, body, created) VALUES (?, ?, ?, ?, ?)",
               (db.ordered_id(), device_id, user["id"], text, db.now()))
        return social(dev)

    @app.delete("/api/games/{device_id}/comments/{cid}")
    def drop_comment(device_id: str, cid: str, user=me):
        """The writer or the streamer can take a message down."""
        dev = watchable(device_id, user)
        c = db.one("SELECT * FROM comments WHERE id = ? AND device_id = ?", (cid, device_id))
        if not c or user["id"] not in (c["user_id"], dev["owner_id"]):
            raise HTTPException(404, "no such message")
        db.run("DELETE FROM comments WHERE id = ?", (cid,))
        return social(dev)

    @app.post("/api/games/{device_id}/reactions")
    async def react(device_id: str, request: Request, user=me):
        body = await request.json()
        side, emoji = str(body.get("side", "")), str(body.get("emoji", ""))
        if side not in SIDES or emoji not in EMOJI:
            raise HTTPException(400, "unknown reaction")
        dev = watchable(device_id, user)
        if not rb.is_live(dev):
            raise HTTPException(409, "this game is not live")
        if _react.blocked(user["id"]):
            raise HTTPException(429, "slow down a little")
        _react.failed(user["id"])
        db.run("INSERT INTO reactions (device_id, since, side, emoji, n) VALUES (?, ?, ?, ?, 1) "
               "ON CONFLICT (device_id, since, side, emoji) DO UPDATE SET n = reactions.n + 1", (device_id, dev.get("live_since", 0), side, emoji))
        return social(dev)

    # ---------------- support ----------------
    @app.post("/api/support")
    async def support(request: Request, user=me):
        body = await people.json_body(request, people.FILES_BYTES * 3 // 2)
        topic, text = str(body.get("topic", "")), str(body.get("message", "")).strip()[:4000]
        if topic not in TOPICS or len(text) < 5:
            raise HTTPException(400, "choose a topic and tell us what is going on")
        if _misc.blocked("support:" + user["id"]):
            raise HTTPException(429, "you have sent several messages already; we will get back to you")
        files = people.read_files(user["id"], body.get("files"))
        _misc.failed("support:" + user["id"])
        mid = db.ordered_id()
        db.run("INSERT INTO user_messages (id, user_id, topic, body, created) VALUES (?, ?, ?, ?, ?)",
               (mid, user["id"], topic, text, db.now()))
        people.keep_files(user["id"], mid, files)
        to = os.environ.get("SUPPORT_EMAIL", "")
        if to:
            try:
                mail.send(to, f"FastBet support: {topic}", f"From {user['email']}\n\n{text}"
                          + (f"\n\n{len(files)} file(s) attached: open them in the admin panel, Messages." if files else ""))
            except Exception as e:
                print("support email not sent:", type(e).__name__, flush=True)      # it is stored either way
        return {"ok": True}
