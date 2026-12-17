"""Tables for real-money (Naira) wallets, payments, the admin panel and compliance. Pure data: _store.py runs these.

Money rules used everywhere in this schema:
  * every amount is an INTEGER number of kobo (1 NGN = 100 kobo) in a BIGINT column, never a float;
  * every amount sits next to a `currency` (3-letter code, 'NGN' for cash);
  * the balance of a cash wallet is never edited directly: it only moves through ledger_txns / ledger_entries
    (double entry: the entries of one txn add up to zero) and ledger_accounts.balance_kobo is a cache kept in the
    same database transaction, which `_ledger.reconcile()` checks against the entries.
Play coins (wallet_entries, bets.currency = 'PLAY') are unchanged and stay the demo mode.
"""

SCHEMA_CASH = [
    # ---- ledger --------------------------------------------------------------------------------------------------
    """CREATE TABLE IF NOT EXISTS ledger_accounts (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, owner_id TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'NGN',
        balance_kobo BIGINT NOT NULL DEFAULT 0, allow_negative INTEGER NOT NULL DEFAULT 0, created BIGINT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ledger_accounts_uq ON ledger_accounts(kind, owner_id, currency)",
    """CREATE TABLE IF NOT EXISTS ledger_txns (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, idempotency_key TEXT NOT NULL, ref_type TEXT NOT NULL DEFAULT '',
        ref_id TEXT NOT NULL DEFAULT '', memo TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL,
        created BIGINT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ledger_txns_idem ON ledger_txns(idempotency_key)",
    """CREATE TABLE IF NOT EXISTS ledger_entries (
        id TEXT PRIMARY KEY, txn_id TEXT NOT NULL, account_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL,
        currency TEXT NOT NULL, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS ledger_entries_acc ON ledger_entries(account_id, created)",
    "CREATE INDEX IF NOT EXISTS ledger_entries_txn ON ledger_entries(txn_id)",
    # ---- payments ------------------------------------------------------------------------------------------------
    """CREATE TABLE IF NOT EXISTS deposits (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL, currency TEXT NOT NULL DEFAULT 'NGN',
        provider TEXT NOT NULL, provider_ref TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
        idempotency_key TEXT NOT NULL, checkout_url TEXT NOT NULL DEFAULT '', failure TEXT NOT NULL DEFAULT '',
        created BIGINT NOT NULL, updated BIGINT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS deposits_idem ON deposits(user_id, idempotency_key)",
    "CREATE INDEX IF NOT EXISTS deposits_ref ON deposits(provider, provider_ref)",
    "CREATE INDEX IF NOT EXISTS deposits_user ON deposits(user_id, created)",
    """CREATE TABLE IF NOT EXISTS withdrawals (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL, currency TEXT NOT NULL DEFAULT 'NGN',
        bank_name TEXT NOT NULL DEFAULT '', bank_code TEXT NOT NULL DEFAULT '', account_last4 TEXT NOT NULL DEFAULT '',
        account_name TEXT NOT NULL DEFAULT '', account_ref TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
        reason TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '', provider_ref TEXT NOT NULL DEFAULT '',
        idempotency_key TEXT NOT NULL, reviewed_by TEXT, reviewed_at BIGINT, created BIGINT NOT NULL, updated BIGINT NOT NULL)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS withdrawals_idem ON withdrawals(user_id, idempotency_key)",
    "CREATE INDEX IF NOT EXISTS withdrawals_status ON withdrawals(status, created)",
    """CREATE TABLE IF NOT EXISTS payment_events (
        id TEXT PRIMARY KEY, provider TEXT NOT NULL, kind TEXT NOT NULL, provider_ref TEXT NOT NULL DEFAULT '',
        outcome TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL)""",
    # ---- compliance ----------------------------------------------------------------------------------------------
    """CREATE TABLE IF NOT EXISTS kyc (
        user_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'none', full_name TEXT NOT NULL DEFAULT '',
        id_type TEXT NOT NULL DEFAULT '', id_last4 TEXT NOT NULL DEFAULT '', doc_ref TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '', submitted BIGINT, reviewed_by TEXT, reviewed_at BIGINT, updated BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS rg_limits (
        user_id TEXT PRIMARY KEY, daily_deposit_kobo BIGINT, weekly_deposit_kobo BIGINT, daily_stake_kobo BIGINT,
        pending_json TEXT NOT NULL DEFAULT '', pending_effective BIGINT NOT NULL DEFAULT 0, updated BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS self_exclusions (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, until BIGINT NOT NULL, reason TEXT NOT NULL DEFAULT '',
        by_admin TEXT, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS self_exclusions_user ON self_exclusions(user_id, until)",
    """CREATE TABLE IF NOT EXISTS account_flags (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, reason TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'system',
        status TEXT NOT NULL DEFAULT 'pending', created BIGINT NOT NULL, resolved_by TEXT, resolved_at BIGINT,
        resolution TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS account_flags_status ON account_flags(status, created)",
    """CREATE TABLE IF NOT EXISTS disputes (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, ref_type TEXT NOT NULL DEFAULT '',
        ref_id TEXT NOT NULL DEFAULT '', claim TEXT NOT NULL DEFAULT '', amount_kobo BIGINT NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending', resolution TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
        resolved_by TEXT, resolved_at BIGINT, created BIGINT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS disputes_status ON disputes(status, created)",
    # ---- admin panel ---------------------------------------------------------------------------------------------
    """CREATE TABLE IF NOT EXISTS admins (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'support',
        pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL, totp_secret TEXT NOT NULL DEFAULT '', totp_enabled INTEGER NOT NULL DEFAULT 0,
        backup_codes TEXT NOT NULL DEFAULT '[]', notif_prefs TEXT NOT NULL DEFAULT '{}', disabled INTEGER NOT NULL DEFAULT 0,
        created BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS admin_sessions (
        id TEXT PRIMARY KEY, admin_id TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL, ip TEXT NOT NULL DEFAULT '',
        agent TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL, last_seen BIGINT NOT NULL, expires BIGINT NOT NULL,
        revoked INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS admin_sessions_admin ON admin_sessions(admin_id)",
    """CREATE TABLE IF NOT EXISTS admin_resets (
        token_hash TEXT PRIMARY KEY, admin_id TEXT NOT NULL, expires BIGINT NOT NULL, used INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS audit_log (
        seq BIGINT NOT NULL, id TEXT PRIMARY KEY, ts BIGINT NOT NULL, admin_id TEXT NOT NULL DEFAULT '',
        admin_email TEXT NOT NULL DEFAULT '', action TEXT NOT NULL, target_type TEXT NOT NULL DEFAULT '',
        target_id TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '{}', ip TEXT NOT NULL DEFAULT '',
        prev_hash TEXT NOT NULL DEFAULT '', row_hash TEXT NOT NULL DEFAULT '')""",
    "CREATE UNIQUE INDEX IF NOT EXISTS audit_log_seq ON audit_log(seq)",
    """CREATE TABLE IF NOT EXISTS support_messages (
        id TEXT PRIMARY KEY, admin_id TEXT NOT NULL, topic TEXT NOT NULL, message TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open', created BIGINT NOT NULL)""",
]

# applied once per process, each ignored if the column already exists
MIGRATIONS_CASH = [
    "ALTER TABLE bets ADD COLUMN currency TEXT NOT NULL DEFAULT 'PLAY'",        # 'PLAY' coins, or 'NGN' (stake / payout in kobo)
    "ALTER TABLE bets ADD COLUMN idempotency_key TEXT",
    "CREATE UNIQUE INDEX IF NOT EXISTS bets_idem ON bets(user_id, idempotency_key)",
    "ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'",       # active | suspended
    "ALTER TABLE users ADD COLUMN dob TEXT",                                    # date of birth, for the 18+ check
]
