"""Database: Postgres (Supabase) when DATABASE_URL is set, otherwise a local SQLite file for development.

Tables (also in site/schema.sql for the Supabase SQL editor):
  users    id, email, pw_salt, pw_hash, created
  devices  id (device id printed on the Pi), secret_salt, secret_hash, owner_id, name, pod_id, created
  matches  id, device_id, owner_id, created, score, summary (JSON text)
Ids are generated in Python (no autoincrement differences between the two databases).
"""
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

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
    "CREATE INDEX IF NOT EXISTS devices_owner ON devices(owner_id)",
    "CREATE INDEX IF NOT EXISTS matches_device ON matches(device_id, created)",
]

_lock = threading.Lock()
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


def run(q, args=()):
    """Execute and return all rows as dicts."""
    global _ready, _conn
    with _lock:
        for attempt in (0, 1):
            try:
                c = _connect()
                if not _ready:
                    for s in SCHEMA:
                        c.execute(s)
                    _ready = True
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


# ---- devices ---------------------------------------------------------------------------------------
def device(did):
    return one("SELECT * FROM devices WHERE id = ?", (did,))


def devices_of(uid):
    return run("SELECT id, name, pod_id, created FROM devices WHERE owner_id = ? ORDER BY created", (uid,))


def create_device(did, salt, secret_hash, name=""):
    run("INSERT INTO devices (id, secret_salt, secret_hash, owner_id, name, pod_id, created) VALUES (?, ?, ?, NULL, ?, NULL, ?)",
        (did, salt, secret_hash, name, now()))


def set_owner(did, uid, name):
    run("UPDATE devices SET owner_id = ?, name = ? WHERE id = ?", (uid, name, did))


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
