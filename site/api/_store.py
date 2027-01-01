"""Database: Postgres (Supabase) when DATABASE_URL is set, otherwise a local SQLite file for development.

Tables (also in site/schema.sql for the Supabase SQL editor):
  users    id, email, pw_salt, pw_hash, created
  devices  id (device id printed on the Pi), secret_salt, secret_hash, owner_id, name, pod_id, created
  matches  id, device_id, owner_id, created, score, summary (JSON text)
  wallet_entries  id, user_id, kind, amount (signed play coins), ref, note, created   (a ledger: balance = SUM(amount))
  bets            id, user_id, device_id, game, market, pick, odds, stake, status, payout, ...   (play coins only)
  notifications   id, user_id, kind, title, body, amount, ref, created, is_read
Columns added later (live_until, last_seen, signal, users.name/username/bio/prefs/...) are applied by MIGRATIONS on first use.
Ids are generated in Python (no autoincrement differences between the two databases).
"""
import contextlib
import json
import os
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _schema_cash import MIGRATIONS_CASH, SCHEMA_CASH  # noqa: E402
from _schema_stream import MIGRATIONS_STREAM, OWNED, SCHEMA_STREAM

DATABASE_URL = os.environ.get("DATABASE_URL", "")
SQLITE_PATH = os.environ.get("SQLITE_PATH", str(Path(__file__).resolve().parent.parent / "local.db"))

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL,
        created BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS devices (
        id TEXT PRIMARY KEY, secret_salt TEXT NOT NULL, secret_hash TEXT NOT NULL, owner_id TEXT,
        name TEXT NOT NULL DEFAULT '', pod_id TEXT, created BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS matches (
        id TEXT PRIMARY KEY, device_id TEXT NOT NULL, owner_id TEXT, created BIGINT NOT NULL,
        score TEXT, summary TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS wallet_entries (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, amount BIGINT NOT NULL,
        ref TEXT, note TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS bets (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, device_id TEXT NOT NULL, game TEXT NOT NULL DEFAULT 'Football',
        market TEXT NOT NULL, pick TEXT NOT NULL, odds DOUBLE PRECISION NOT NULL, stake BIGINT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open', payout BIGINT NOT NULL DEFAULT 0, goals_at_bet INTEGER NOT NULL DEFAULT 0,
        score_at_bet TEXT, minute_at_bet TEXT, placed_at BIGINT NOT NULL, settled_at BIGINT,
        note TEXT NOT NULL DEFAULT '', detail TEXT)""",
    """CREATE TABLE IF NOT EXISTS notifications (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
        amount BIGINT, ref TEXT, created BIGINT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS waitlist (
        email TEXT PRIMARY KEY, created BIGINT NOT NULL, source TEXT NOT NULL DEFAULT '', ip_hash TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS wallet_user ON wallet_entries(user_id, created)",
    "CREATE INDEX IF NOT EXISTS bets_user ON bets(user_id, placed_at)",
    "CREATE INDEX IF NOT EXISTS bets_device ON bets(device_id, status)",
    "CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, created)",
    "CREATE INDEX IF NOT EXISTS devices_owner ON devices(owner_id)",
    "CREATE INDEX IF NOT EXISTS matches_device ON matches(device_id, created)",
]

# Run once per process, each ignored if it fails because the column is already there (works on SQLite and Postgres).
MIGRATIONS = [
    "ALTER TABLE devices ADD COLUMN live_until BIGINT NOT NULL DEFAULT 0",   # Go Live pressed: pod allowed until
    "ALTER TABLE devices ADD COLUMN last_seen BIGINT NOT NULL DEFAULT 0",    # last heartbeat from the box
    "ALTER TABLE devices ADD COLUMN signal INTEGER NOT NULL DEFAULT 0",      # box sees a video picture
    "ALTER TABLE users ADD COLUMN name TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE users ADD COLUMN username TEXT",                              # public @handle (unique)
    "ALTER TABLE users ADD COLUMN bio TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE users ADD COLUMN prefs TEXT NOT NULL DEFAULT '{}'",           # settings toggles (JSON)
    "ALTER TABLE users ADD COLUMN deactivated INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE users ADD COLUMN token_epoch INTEGER NOT NULL DEFAULT 0",     # bumped by "log out everywhere"
    "ALTER TABLE devices ADD COLUMN live_since BIGINT NOT NULL DEFAULT 0",     # when Go Live was last pressed
    "CREATE UNIQUE INDEX IF NOT EXISTS users_username ON users(username)",
]

SCHEMA += SCHEMA_CASH + SCHEMA_STREAM
MIGRATIONS += MIGRATIONS_CASH + MIGRATIONS_STREAM

_lock = threading.RLock()          # re-entrant: a stray db.run() inside transaction() joins it instead of deadlocking
_conn = None
_ready = False


def _connect():
    global _conn
    if _conn is not None:
        return _conn
    if DATABASE_URL:
        import psycopg                       # only needed on Vercel / with Postgres
        from psycopg.rows import dict_row
        # Supabase "transaction pooler" URLs (port 6543) do not support prepared statements
        _conn = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row, prepare_threshold=None)
    else:
        _conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
    return _conn


def _sql(q):
    return q.replace("?", "%s") if DATABASE_URL else q


def _prepare(c):
    """Create the tables and apply the column migrations, once per process (the caller holds the lock)."""
    global _ready
    if _ready:
        return
    for s in SCHEMA:
        c.execute(s)
    for m in MIGRATIONS:
        try:
            c.execute(m)
        except Exception:
            pass                                     # already applied
    _ready = True


class Tx:
    """One open database transaction (see transaction()). Use it instead of run()/one() inside the `with` block."""

    def __init__(self, conn):
        self.c = conn

    def execute(self, q, args=()):
        """-> (rows as dicts, rows changed)"""
        cur = self.c.execute(_sql(q), args)
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        return rows, cur.rowcount

    def run(self, q, args=()):
        return self.execute(q, args)[0]

    def one(self, q, args=()):
        rows = self.run(q, args)
        return rows[0] if rows else None


@contextlib.contextmanager
def transaction():
    """Several statements that all happen or none do (money moves). The usual run()/one() must not be called
    inside the block (it would wait for the same lock): use the Tx it yields.

        with db.transaction() as t:
            t.run("UPDATE ...")
    """
    with _lock:
        c = _connect()
        _prepare(c)
        if DATABASE_URL:
            with c.transaction():
                yield Tx(c)
        else:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield Tx(c)
            except BaseException:
                c.execute("ROLLBACK")
                raise
            else:
                c.execute("COMMIT")


def run(q, args=()):
    """Execute and return all rows as dicts."""
    global _conn
    with _lock:
        for attempt in (0, 1):
            try:
                c = _connect()
                _prepare(c)
                cur = c.execute(_sql(q), args)
                rows = cur.fetchall() if cur.description else []
                return [dict(r) for r in rows]
            except Exception as e:
                # a serverless instance can find its pooled Postgres connection closed: reconnect once
                if DATABASE_URL and attempt == 0 and "closed" in str(e).lower():
                    _conn = None
                    continue
                raise


def one(q, args=()):
    rows = run(q, args)
    return rows[0] if rows else None


def new_id():
    return uuid.uuid4().hex


def now():
    return int(time.time())


def ordered_id():
    """32 hex characters that sort by creation time, so rows made in the same second keep their order."""
    return f"{time.time_ns():020x}{uuid.uuid4().hex[:12]}"


# ---- users -----------------------------------------------------------------------------------------
def user_by_email(email):
    return one("SELECT * FROM users WHERE email = ?", (email.lower(),))


def user_by_id(uid):
    return one("SELECT * FROM users WHERE id = ?", (uid,))


def create_user(email, salt, pw_hash):
    uid = new_id()
    run("INSERT INTO users (id, email, pw_salt, pw_hash, created) VALUES (?, ?, ?, ?, ?)",
        (uid, email.lower(), salt, pw_hash, now()))
    return uid


def set_password(uid, salt, pw_hash):
    run("UPDATE users SET pw_salt = ?, pw_hash = ? WHERE id = ?", (salt, pw_hash, uid))


def set_name(uid, name):
    run("UPDATE users SET name = ? WHERE id = ?", (name, uid))


# ---- devices ---------------------------------------------------------------------------------------
def device(did):
    return one("SELECT * FROM devices WHERE id = ?", (did,))


def device_any_case(did):
    """The same box however its id was typed ("fb-7k2m9q" for FB-7K2M9Q)."""
    return device(did) or one("SELECT * FROM devices WHERE LOWER(id) = LOWER(?)", (did,))


def devices_of(uid):
    return run("SELECT id, name, pod_id, created, live_until, last_seen, signal, version, can, command, command_at, box_note FROM devices WHERE owner_id = ? ORDER BY created",
               (uid,))


def create_device(did, salt, secret_hash, name=""):
    run("INSERT INTO devices (id, secret_salt, secret_hash, owner_id, name, pod_id, created) VALUES (?, ?, ?, NULL, ?, NULL, ?)",
        (did, salt, secret_hash, name, now()))


def set_owner(did, uid, name):
    run("UPDATE devices SET owner_id = ?, name = ?, command = '' WHERE id = ?", (uid, name, did))


def box_says(did, signal=None, version=None, can=None, note=None):
    """A heartbeat. None = the box did not mention it."""
    given = {"signal": None if signal is None else int(signal), "version": version, "can": can, "box_note": note}
    cols = {k: v for k, v in given.items() if v is not None}
    run("UPDATE devices SET last_seen = ?" + "".join(f", {k} = ?" for k in cols) + " WHERE id = ?", [now(), *cols.values(), did])


def set_command(did, command):
    run("UPDATE devices SET command = ?, command_at = ?, box_note = '' WHERE id = ?", (command, now(), did))


def take_command(did, max_age):
    """The waiting command, handed out once; an old one is dropped instead of surprising somebody later."""
    d = device(did)
    if not d or not d.get("command"):
        return ""
    if not run("UPDATE devices SET command = '' WHERE id = ? AND command = ? RETURNING id", (did, d["command"])):
        return ""
    return d["command"] if now() - d["command_at"] <= max_age else ""


def set_live(did, until):
    run("UPDATE devices SET live_until = ? WHERE id = ?", (until, did))


def set_pod(did, pod_id):
    run("UPDATE devices SET pod_id = ? WHERE id = ?", (pod_id, did))


def count_pods():
    return one("SELECT COUNT(*) AS n FROM devices WHERE pod_id IS NOT NULL")["n"]


# ---- matches ---------------------------------------------------------------------------------------
def save_match(did, owner, summary):
    mid = new_id()
    sc = summary.get("score")
    run("INSERT INTO matches (id, device_id, owner_id, created, score, summary) VALUES (?, ?, ?, ?, ?, ?)",
        (mid, did, owner, now(), f"{sc[0]}-{sc[1]}" if sc else None, json.dumps(summary)))
    return mid


def matches_of(did, owner, limit=100):
    """Only the matches recorded while this user owned the box (a resold box does not show old matches)."""
    return run("SELECT id, created, score FROM matches WHERE device_id = ? AND owner_id = ? ORDER BY created DESC LIMIT ?",
               (did, owner, limit))


def match(mid):
    m = one("SELECT * FROM matches WHERE id = ?", (mid,))
    if m:
        m["summary"] = json.loads(m["summary"])
    return m


# ---- profile, settings ---------------------------------------------------------------------------------
def update_profile(uid, **fields):
    """fields: name, username, bio (only these columns can be set here)."""
    cols = [k for k in fields if k in ("name", "username", "bio")]
    if cols:
        run(f"UPDATE users SET {', '.join(k + ' = ?' for k in cols)} WHERE id = ?", [fields[k] for k in cols] + [uid])


def username_taken(username, except_uid=None):
    r = one("SELECT id FROM users WHERE lower(username) = ?", (username.lower(),))
    return bool(r and r["id"] != except_uid)


def set_prefs(uid, prefs):
    run("UPDATE users SET prefs = ? WHERE id = ?", (json.dumps(prefs), uid))


def set_email(uid, email):
    run("UPDATE users SET email = ? WHERE id = ?", (email.lower(), uid))


def set_deactivated(uid, flag):
    run("UPDATE users SET deactivated = ? WHERE id = ?", (1 if flag else 0, uid))


def bump_epoch(uid):
    run("UPDATE users SET token_epoch = token_epoch + 1 WHERE id = ?", (uid,))


def user_by_username(username):
    return one("SELECT * FROM users WHERE lower(username) = ?", (username.lower(),))


def delete_user(uid):
    """Removes the account and everything tied to it. Boxes go back to unclaimed."""
    run("UPDATE devices SET owner_id = NULL WHERE owner_id = ?", (uid,))
    for t in ("wallet_entries", "bets", "notifications", "matches"):
        col = "owner_id" if t == "matches" else "user_id"
        run(f"DELETE FROM {t} WHERE {col} = ?", (uid,))
    for t, col in OWNED:
        run(f"DELETE FROM {t} WHERE {col} = ?", (uid,))
    run("UPDATE users SET referred_by = NULL WHERE referred_by = ?", (uid,))
    run("DELETE FROM users WHERE id = ?", (uid,))


def set_live_since(did, ts):
    run("UPDATE devices SET live_since = ? WHERE id = ?", (ts, did))


def live_devices():
    """Boxes whose owner pressed Go Live and that have reported in recently (the pod is checked by the caller)."""
    return run("SELECT d.*, u.username AS owner_username, u.name AS owner_name, u.email AS owner_email, u.prefs AS owner_prefs "
               "FROM devices d JOIN users u ON u.id = d.owner_id WHERE d.live_until > ? AND d.last_seen > ?",
               (now(), now() - 90))


def device_with_owner(did):
    return one("SELECT d.*, u.username AS owner_username, u.name AS owner_name, u.email AS owner_email, u.prefs AS owner_prefs "
               "FROM devices d LEFT JOIN users u ON u.id = d.owner_id WHERE d.id = ?", (did,))


# ---- wallet (play coins; a ledger, never a stored balance) ---------------------------------------------
def wallet_balance(uid):
    return int(one("SELECT COALESCE(SUM(amount), 0) AS n FROM wallet_entries WHERE user_id = ?", (uid,))["n"])


def wallet_add(uid, kind, amount, ref=None, note=""):
    wid = ordered_id()
    run("INSERT INTO wallet_entries (id, user_id, kind, amount, ref, note, created) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (wid, uid, kind, int(amount), ref, note, now()))
    return wid


def wallet_spend(uid, kind, amount, ref=None, note=""):
    """Debit `amount` only if the balance covers it, in one statement. -> entry id, or None when short."""
    wid = ordered_id()
    rows = run("INSERT INTO wallet_entries (id, user_id, kind, amount, ref, note, created) "
               "SELECT CAST(? AS TEXT), CAST(? AS TEXT), CAST(? AS TEXT), CAST(? AS BIGINT), CAST(? AS TEXT), CAST(? AS TEXT), "
               "CAST(? AS BIGINT) WHERE (SELECT COALESCE(SUM(amount), 0) FROM wallet_entries WHERE user_id = ?) >= ? "
               "RETURNING id", (wid, uid, kind, -int(amount), ref, note, now(), uid, int(amount)))
    return wid if rows else None


def wallet_has(uid, kind):
    return bool(one("SELECT id FROM wallet_entries WHERE user_id = ? AND kind = ?", (uid, kind)))


def wallet_last(uid, kind):
    r = one("SELECT MAX(created) AS t FROM wallet_entries WHERE user_id = ? AND kind = ?", (uid, kind))
    return int(r["t"]) if r and r["t"] else 0


def wallet_entries(uid, since=0, until=None, q="", limit=200):
    sql, args = "SELECT * FROM wallet_entries WHERE user_id = ? AND created >= ?", [uid, since]
    if until:
        sql += " AND created <= ?"
        args.append(until)
    if q:
        sql += " AND lower(note) LIKE ?"
        args.append("%" + q.lower() + "%")
    return run(sql + " ORDER BY created DESC, id DESC LIMIT ?", args + [limit])


# ---- bets ----------------------------------------------------------------------------------------------------
def create_bet(uid, did, game, market, pick, odds, stake, goals, score, minute, mark=None):
    bid = ordered_id()
    run("INSERT INTO bets (id, user_id, device_id, game, market, pick, odds, stake, status, payout, goals_at_bet, "
        "score_at_bet, minute_at_bet, placed_at, mark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', 0, ?, ?, ?, ?, ?)",
        (bid, uid, did, game, market, pick, odds, stake, goals, score, minute, now(), mark))
    return bid


def bet(bid):
    b = one("SELECT * FROM bets WHERE id = ?", (bid,))
    if b and b.get("detail"):
        b["detail"] = json.loads(b["detail"])
    return b


def bets_of(uid, status=None, since=0, until=None, limit=300):
    sql, args = "SELECT * FROM bets WHERE user_id = ? AND placed_at >= ?", [uid, since]
    if until:
        sql += " AND placed_at <= ?"
        args.append(until)
    if status == "open":
        sql += " AND status = 'open'"
    elif status == "settled":
        sql += " AND status <> 'open'"
    return run(sql + " ORDER BY placed_at DESC, id DESC LIMIT ?", args + [limit])


def open_bets_for_device(did):
    return run("SELECT * FROM bets WHERE device_id = ? AND status = 'open' ORDER BY placed_at", (did,))


def settle_bet(bid, status, payout, note, detail=None):
    """Closes a bet exactly once. -> True if this call closed it (so credits and messages are not repeated)."""
    rows = run("UPDATE bets SET status = ?, payout = ?, note = ?, detail = ?, settled_at = ? "
               "WHERE id = ? AND status = 'open' RETURNING id",
               (status, payout, note, json.dumps(detail) if detail else None, now(), bid))
    return bool(rows)


def device_bet_totals(did, since, currency="PLAY"):
    r = one("SELECT COALESCE(SUM(stake), 0) AS wagered, COUNT(*) AS bets, COUNT(DISTINCT user_id) AS bettors "
            "FROM bets WHERE device_id = ? AND placed_at >= ? AND status <> 'void' AND currency = ?", (did, since, currency))
    return {"wagered": int(r["wagered"]), "bets": int(r["bets"]), "bettors": int(r["bettors"])}


def recent_bets_for_device(did, since, limit=6, currency="PLAY"):
    return run("SELECT b.*, u.username, u.name, u.email FROM bets b JOIN users u ON u.id = b.user_id "
               "WHERE b.device_id = ? AND b.placed_at >= ? AND b.currency = ? ORDER BY b.placed_at DESC, b.id DESC LIMIT ?", (did, since, currency, limit))


def device_bettors(did):
    return [r["user_id"] for r in run("SELECT DISTINCT user_id FROM bets WHERE device_id = ?", (did,))]


def leaderboard_rows(since=0, until=None, game=None, currency="PLAY"):
    """One row per bettor with a settled (won or lost) bet in the window. Ranked by total won, then wagered."""
    sql = ("SELECT b.user_id AS user_id, u.username AS username, u.name AS name, u.email AS email, u.prefs AS prefs, "
           "SUM(b.stake) AS wagered, SUM(CASE WHEN b.status = 'won' THEN b.payout ELSE 0 END) AS won, "
           "COUNT(*) AS settled, SUM(CASE WHEN b.status = 'won' THEN 1 ELSE 0 END) AS wins, "
           "MAX(CASE WHEN b.status = 'won' THEN b.odds ELSE 0 END) AS best_odds, "
           "MAX(CASE WHEN b.status = 'won' THEN b.payout - b.stake ELSE 0 END) AS biggest_win "
           "FROM bets b JOIN users u ON u.id = b.user_id "
           "WHERE b.status IN ('won', 'lost') AND b.currency = ? AND b.settled_at >= ? AND u.deactivated = 0")
    args = [currency, since]
    if until:
        sql += " AND b.settled_at <= ?"
        args.append(until)
    if game:
        sql += " AND b.game = ?"
        args.append(game)
    sql += " GROUP BY b.user_id, u.username, u.name, u.email, u.prefs ORDER BY won DESC, wagered DESC, b.user_id"
    return run(sql, args)


# ---- notifications ---------------------------------------------------------------------------------------------
def add_notification(uid, kind, title, body="", amount=None, ref=None):
    nid = ordered_id()
    run("INSERT INTO notifications (id, user_id, kind, title, body, amount, ref, created, is_read) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
        (nid, uid, kind, title, body, amount, ref, now()))
    return nid


def notifications_of(uid, kinds=None, limit=100):
    sql, args = "SELECT * FROM notifications WHERE user_id = ?", [uid]
    if kinds:
        sql += " AND kind IN (" + ",".join("?" * len(kinds)) + ")"
        args += list(kinds)
    return run(sql + " ORDER BY created DESC, id DESC LIMIT ?", args + [limit])


def unread_by_kind(uid):
    return {r["kind"]: int(r["n"]) for r in run(
        "SELECT kind, COUNT(*) AS n FROM notifications WHERE user_id = ? AND is_read = 0 GROUP BY kind", (uid,))}


def mark_read(uid, nid=None):
    if nid:
        run("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND id = ?", (uid, nid))
    else:
        run("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (uid,))


def notification_exists(uid, kind, ref, since):
    return bool(one("SELECT id FROM notifications WHERE user_id = ? AND kind = ? AND ref = ? AND created >= ?",
                    (uid, kind, ref, since)))


# ---- early-access waitlist (landing page "leave your email") -----------------------------------------------
def waitlist_add(email, source="", ip_hash=""):
    """Returns True when the address is new, False when it was already on the list."""
    if one("SELECT email FROM waitlist WHERE email = ?", (email,)):
        return False
    run("INSERT INTO waitlist (email, created, source, ip_hash) VALUES (?, ?, ?, ?)", (email, now(), source[:40], ip_hash[:64]))
    return True


def waitlist_count():
    return int((one("SELECT COUNT(*) AS n FROM waitlist") or {}).get("n", 0))
