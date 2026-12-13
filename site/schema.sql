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
create index if not exists devices_owner on devices(owner_id);
create index if not exists matches_device on matches(device_id, created);

-- Supabase also publishes tables through its public REST API. The site never uses that API (it connects
-- with the database password), so switch row-level security on with no policies: the public API then
-- returns nothing, while the site's direct connection is unaffected.
alter table users enable row level security;
alter table devices enable row level security;
alter table matches enable row level security;
