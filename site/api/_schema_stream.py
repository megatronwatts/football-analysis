"""Tables for streamer set-up, scheduled streams, chat and reactions, saved bank accounts, sign-in sessions and support."""

SCHEMA_STREAM = [
    """CREATE TABLE IF NOT EXISTS schedules (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, game TEXT NOT NULL, starts_at BIGINT NOT NULL,
        visibility TEXT NOT NULL DEFAULT 'public', created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS schedules_start ON schedules(starts_at)",
    """CREATE TABLE IF NOT EXISTS reminders (
        schedule_id TEXT NOT NULL, user_id TEXT NOT NULL, notified INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (schedule_id, user_id))""",
    "CREATE INDEX IF NOT EXISTS reminders_user ON reminders(user_id, notified)",
    """CREATE TABLE IF NOT EXISTS invites (owner_id TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY (owner_id, user_id))""",
    """CREATE TABLE IF NOT EXISTS streams (
        id TEXT PRIMARY KEY, device_id TEXT NOT NULL, owner_id TEXT NOT NULL, game TEXT NOT NULL,
        started BIGINT NOT NULL, ended BIGINT NOT NULL DEFAULT 0, peak INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS streams_owner ON streams(owner_id, started)",
    "CREATE INDEX IF NOT EXISTS streams_device ON streams(device_id, ended)",
    """CREATE TABLE IF NOT EXISTS stream_viewers (stream_id TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY (stream_id, user_id))""",
    """CREATE TABLE IF NOT EXISTS comments (
        id TEXT PRIMARY KEY, device_id TEXT NOT NULL, user_id TEXT NOT NULL, body TEXT NOT NULL, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS comments_device ON comments(device_id, created)",
    """CREATE TABLE IF NOT EXISTS reactions (
        device_id TEXT NOT NULL, since BIGINT NOT NULL, side TEXT NOT NULL, emoji TEXT NOT NULL, n BIGINT NOT NULL DEFAULT 0,
        PRIMARY KEY (device_id, since, side, emoji))""",
    """CREATE TABLE IF NOT EXISTS bank_accounts (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, bank_code TEXT NOT NULL, bank_name TEXT NOT NULL, account_last4 TEXT NOT NULL,
        account_name TEXT NOT NULL, account_ref TEXT NOT NULL, is_default INTEGER NOT NULL DEFAULT 0, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS bank_accounts_user ON bank_accounts(user_id)",
    """CREATE TABLE IF NOT EXISTS user_sessions (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, agent TEXT NOT NULL DEFAULT '', epoch INTEGER NOT NULL DEFAULT 0,
        created BIGINT NOT NULL, last_seen BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS user_sessions_user ON user_sessions(user_id, created)",
    """CREATE TABLE IF NOT EXISTS user_messages (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, topic TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
        created BIGINT NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS avatars (user_id TEXT PRIMARY KEY, pic TEXT UNIQUE NOT NULL, data BYTEA NOT NULL, created BIGINT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS message_files (
        id TEXT PRIMARY KEY, message_id TEXT NOT NULL, user_id TEXT NOT NULL, name TEXT NOT NULL, mime TEXT NOT NULL,
        size BIGINT NOT NULL, data BYTEA NOT NULL, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS message_files_message ON message_files(message_id)",
    "CREATE INDEX IF NOT EXISTS message_files_user ON message_files(user_id)",
]
MIGRATIONS_STREAM = [
    "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE bets ADD COLUMN mark TEXT",                # set-piece bets: the worker's clock when placed (see _odds.mark)
    "ALTER TABLE users ADD COLUMN ref_code TEXT",
    "CREATE UNIQUE INDEX IF NOT EXISTS users_ref_code ON users(ref_code)",
    "ALTER TABLE users ADD COLUMN referred_by TEXT",
    "CREATE INDEX IF NOT EXISTS users_referred_by ON users(referred_by)",
    "ALTER TABLE devices ADD COLUMN version TEXT NOT NULL DEFAULT ''",      # the box's software, and what its owner asked it to do
    "ALTER TABLE devices ADD COLUMN can TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE devices ADD COLUMN command TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE devices ADD COLUMN command_at BIGINT NOT NULL DEFAULT 0",
    "ALTER TABLE devices ADD COLUMN box_note TEXT NOT NULL DEFAULT ''",
]
# Rows that belong to one account and go when it is deleted: (table, column)
OWNED = [("schedules", "user_id"), ("reminders", "user_id"), ("invites", "owner_id"), ("invites", "user_id"), ("streams", "owner_id"),
         ("stream_viewers", "user_id"), ("comments", "user_id"), ("bank_accounts", "user_id"), ("user_sessions", "user_id"),
         ("user_messages", "user_id"), ("avatars", "user_id"), ("message_files", "user_id")]
