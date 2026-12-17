-- Run once in Supabase: SQL Editor -> New query -> paste -> Run.
-- (The API also creates these tables on first use; running this first lets you lock them down.)
create table if not exists users (
  id text primary key, email text unique not null, pw_salt text not null, pw_hash text not null,
  created bigint not null);
create table if not exists devices (
  id text primary key, secret_salt text not null, secret_hash text not null, owner_id text,
  name text not null default '', pod_id text, created bigint not null);
create table if not exists matches (
  id text primary key, device_id text not null, owner_id text, created bigint not null,
  score text, summary text not null);
-- Play-coin wallet, bets and notifications (no real money anywhere).
create table if not exists wallet_entries (
  id text primary key, user_id text not null, kind text not null, amount bigint not null,
  ref text, note text not null default '', created bigint not null);
create table if not exists bets (
  id text primary key, user_id text not null, device_id text not null, game text not null default 'Football',
  market text not null, pick text not null, odds double precision not null, stake bigint not null,
  status text not null default 'open', payout bigint not null default 0, goals_at_bet integer not null default 0,
  score_at_bet text, minute_at_bet text, placed_at bigint not null, settled_at bigint,
  note text not null default '', detail text);
create table if not exists notifications (
  id text primary key, user_id text not null, kind text not null, title text not null, body text not null default '',
  amount bigint, ref text, created bigint not null, is_read integer not null default 0);
create table if not exists waitlist (
  email text primary key, created bigint not null, source text not null default '', ip_hash text not null default '');
create index if not exists wallet_user on wallet_entries(user_id, created);
create index if not exists bets_user on bets(user_id, placed_at);
create index if not exists bets_device on bets(device_id, status);
create index if not exists notifications_user on notifications(user_id, created);
-- Columns added after the first release (the API also adds these by itself on first use):
alter table users add column if not exists username text;
alter table users add column if not exists bio text not null default '';
alter table users add column if not exists prefs text not null default '{}';
alter table users add column if not exists deactivated integer not null default 0;
alter table users add column if not exists token_epoch integer not null default 0;
alter table devices add column if not exists live_until bigint not null default 0;
alter table devices add column if not exists last_seen bigint not null default 0;
alter table devices add column if not exists signal integer not null default 0;
alter table devices add column if not exists live_since bigint not null default 0;
create unique index if not exists users_username on users(username);
create index if not exists devices_owner on devices(owner_id);
create index if not exists matches_device on matches(device_id, created);

-- Real-money wallets, payments, compliance and the admin panel (see site/api/_schema_cash.py). Amounts are integer kobo.
CREATE TABLE IF NOT EXISTS ledger_accounts ( id TEXT PRIMARY KEY, kind TEXT NOT NULL, owner_id TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'NGN', balance_kobo BIGINT NOT NULL DEFAULT 0, allow_negative INTEGER NOT NULL DEFAULT 0, created BIGINT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_accounts_uq ON ledger_accounts(kind, owner_id, currency);
CREATE TABLE IF NOT EXISTS ledger_txns ( id TEXT PRIMARY KEY, kind TEXT NOT NULL, idempotency_key TEXT NOT NULL, ref_type TEXT NOT NULL DEFAULT '', ref_id TEXT NOT NULL DEFAULT '', memo TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL, created BIGINT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_txns_idem ON ledger_txns(idempotency_key);
CREATE TABLE IF NOT EXISTS ledger_entries ( id TEXT PRIMARY KEY, txn_id TEXT NOT NULL, account_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL, currency TEXT NOT NULL, created BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS ledger_entries_acc ON ledger_entries(account_id, created);
CREATE INDEX IF NOT EXISTS ledger_entries_txn ON ledger_entries(txn_id);
CREATE TABLE IF NOT EXISTS deposits ( id TEXT PRIMARY KEY, user_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL, currency TEXT NOT NULL DEFAULT 'NGN', provider TEXT NOT NULL, provider_ref TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', idempotency_key TEXT NOT NULL, checkout_url TEXT NOT NULL DEFAULT '', failure TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL, updated BIGINT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS deposits_idem ON deposits(user_id, idempotency_key);
CREATE INDEX IF NOT EXISTS deposits_ref ON deposits(provider, provider_ref);
CREATE INDEX IF NOT EXISTS deposits_user ON deposits(user_id, created);
CREATE TABLE IF NOT EXISTS withdrawals ( id TEXT PRIMARY KEY, user_id TEXT NOT NULL, amount_kobo BIGINT NOT NULL, currency TEXT NOT NULL DEFAULT 'NGN', bank_name TEXT NOT NULL DEFAULT '', bank_code TEXT NOT NULL DEFAULT '', account_last4 TEXT NOT NULL DEFAULT '', account_name TEXT NOT NULL DEFAULT '', account_ref TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', reason TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '', provider_ref TEXT NOT NULL DEFAULT '', idempotency_key TEXT NOT NULL, reviewed_by TEXT, reviewed_at BIGINT, created BIGINT NOT NULL, updated BIGINT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS withdrawals_idem ON withdrawals(user_id, idempotency_key);
CREATE INDEX IF NOT EXISTS withdrawals_status ON withdrawals(status, created);
CREATE TABLE IF NOT EXISTS payment_events ( id TEXT PRIMARY KEY, provider TEXT NOT NULL, kind TEXT NOT NULL, provider_ref TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS kyc ( user_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'none', full_name TEXT NOT NULL DEFAULT '', id_type TEXT NOT NULL DEFAULT '', id_last4 TEXT NOT NULL DEFAULT '', doc_ref TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', submitted BIGINT, reviewed_by TEXT, reviewed_at BIGINT, updated BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS rg_limits ( user_id TEXT PRIMARY KEY, daily_deposit_kobo BIGINT, weekly_deposit_kobo BIGINT, daily_stake_kobo BIGINT, pending_json TEXT NOT NULL DEFAULT '', pending_effective BIGINT NOT NULL DEFAULT 0, updated BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS self_exclusions ( id TEXT PRIMARY KEY, user_id TEXT NOT NULL, until BIGINT NOT NULL, reason TEXT NOT NULL DEFAULT '', by_admin TEXT, created BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS self_exclusions_user ON self_exclusions(user_id, until);
CREATE TABLE IF NOT EXISTS account_flags ( id TEXT PRIMARY KEY, user_id TEXT NOT NULL, reason TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'system', status TEXT NOT NULL DEFAULT 'pending', created BIGINT NOT NULL, resolved_by TEXT, resolved_at BIGINT, resolution TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS account_flags_status ON account_flags(status, created);
CREATE TABLE IF NOT EXISTS disputes ( id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, ref_type TEXT NOT NULL DEFAULT '', ref_id TEXT NOT NULL DEFAULT '', claim TEXT NOT NULL DEFAULT '', amount_kobo BIGINT NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'pending', resolution TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', resolved_by TEXT, resolved_at BIGINT, created BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS disputes_status ON disputes(status, created);
CREATE TABLE IF NOT EXISTS admins ( id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'support', pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL, totp_secret TEXT NOT NULL DEFAULT '', totp_enabled INTEGER NOT NULL DEFAULT 0, backup_codes TEXT NOT NULL DEFAULT '[]', notif_prefs TEXT NOT NULL DEFAULT '{}', disabled INTEGER NOT NULL DEFAULT 0, created BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS admin_sessions ( id TEXT PRIMARY KEY, admin_id TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL, ip TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL DEFAULT '', created BIGINT NOT NULL, last_seen BIGINT NOT NULL, expires BIGINT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS admin_sessions_admin ON admin_sessions(admin_id);
CREATE TABLE IF NOT EXISTS admin_resets ( token_hash TEXT PRIMARY KEY, admin_id TEXT NOT NULL, expires BIGINT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit_log ( seq BIGINT NOT NULL, id TEXT PRIMARY KEY, ts BIGINT NOT NULL, admin_id TEXT NOT NULL DEFAULT '', admin_email TEXT NOT NULL DEFAULT '', action TEXT NOT NULL, target_type TEXT NOT NULL DEFAULT '', target_id TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '{}', ip TEXT NOT NULL DEFAULT '', prev_hash TEXT NOT NULL DEFAULT '', row_hash TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS audit_log_seq ON audit_log(seq);
CREATE TABLE IF NOT EXISTS support_messages ( id TEXT PRIMARY KEY, admin_id TEXT NOT NULL, topic TEXT NOT NULL, message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created BIGINT NOT NULL);
ALTER TABLE bets ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'PLAY';
ALTER TABLE bets ADD COLUMN IF NOT EXISTS idempotency_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS bets_idem ON bets(user_id, idempotency_key);
ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
ALTER TABLE users ADD COLUMN IF NOT EXISTS dob TEXT;

-- Supabase also publishes tables through its public REST API. The site never uses that API (it connects
-- with the database password), so switch row-level security on with no policies: the public API then
-- returns nothing, while the site's direct connection is unaffected.
alter table users enable row level security;
alter table devices enable row level security;
alter table matches enable row level security;
alter table wallet_entries enable row level security;
alter table bets enable row level security;
alter table notifications enable row level security;
alter table waitlist enable row level security;
alter table ledger_accounts enable row level security;
alter table ledger_txns enable row level security;
alter table ledger_entries enable row level security;
alter table deposits enable row level security;
alter table withdrawals enable row level security;
alter table payment_events enable row level security;
alter table kyc enable row level security;
alter table rg_limits enable row level security;
alter table self_exclusions enable row level security;
alter table account_flags enable row level security;
alter table disputes enable row level security;
alter table admins enable row level security;
alter table admin_sessions enable row level security;
alter table admin_resets enable row level security;
alter table audit_log enable row level security;
alter table support_messages enable row level security;
