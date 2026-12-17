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
