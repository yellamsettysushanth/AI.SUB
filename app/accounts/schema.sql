-- Runs on every start. Every statement can be repeated safely.
-- The tables live in their own schema, which Supabase does not publish through its public API.
-- Row level security without any policy is a second lock: only the server's own connection can read them.
create schema if not exists studio;

create table if not exists studio.users (
  id uuid primary key,
  email text not null,
  name text not null default '',
  role text not null default 'user' check (role in ('user', 'admin')),
  status text not null default 'active' check (status in ('active', 'disabled')),
  bonus_characters integer not null default 0 check (bonus_characters >= 0),
  created_at timestamptz not null default now(),
  last_login_at timestamptz
);
create index if not exists users_email on studio.users (lower(email));

create table if not exists studio.sessions (
  token_hash text primary key,
  user_id uuid not null references studio.users on delete cascade,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null
);
create index if not exists sessions_user on studio.sessions (user_id);

create table if not exists studio.plans (
  id text primary key check (id in ('free', 'pro', 'premium')),
  name text not null,
  price_inr integer not null check (price_inr >= 0),
  monthly_characters integer not null check (monthly_characters >= 0),
  max_characters integer not null check (max_characters > 0),
  monthly_generations integer check (monthly_generations > 0),
  history_limit integer check (history_limit > 0),
  downloads boolean not null,
  all_voices boolean not null,
  premium_controls boolean not null,
  priority integer not null default 0,
  position integer not null,
  razorpay_plan_id text,
  razorpay_plan_price integer
);

create table if not exists studio.voices (
  id text primary key,
  name text not null,
  tagline text not null default '',
  style text not null default '',
  suited_for text[] not null default '{}',
  provider_voice_id text,
  provider_name text,
  enabled boolean not null default true,
  on_free_plan boolean not null default false,
  position integer not null default 100,
  updated_at timestamptz not null default now()
);

create table if not exists studio.generations (
  id uuid primary key,
  user_id uuid not null references studio.users on delete cascade,
  request_key text not null,
  voice_id text not null,
  voice_name text not null,
  provider_voice_id text not null,
  text text not null,
  characters integer not null,
  settings jsonb not null,
  model text not null,
  status text not null check (status in ('queued', 'processing', 'done', 'failed')),
  progress real not null default 0,
  error text,
  error_detail text,
  duration real,
  bytes bigint,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  unique (user_id, request_key)
);
create index if not exists generations_user on studio.generations (user_id, created_at desc);

-- Kept separately, so deleting a recording doesn't give the characters back.
create table if not exists studio.usage (
  id bigint generated always as identity primary key,
  user_id uuid not null,
  generation_id uuid not null unique,
  voice_id text not null,
  characters integer not null,
  provider_characters integer not null default 0,
  created_at timestamptz not null default now()
);
create index if not exists usage_user on studio.usage (user_id, created_at);
create index if not exists usage_time on studio.usage (created_at);

create table if not exists studio.subscriptions (
  id uuid primary key,
  user_id uuid not null references studio.users on delete cascade,
  plan_id text not null references studio.plans,
  razorpay_id text not null unique,
  status text not null default 'created',
  price_inr integer not null,
  period_start timestamptz,
  period_end timestamptz,
  starts_at timestamptz,
  cancel_at_end boolean not null default false,
  superseded boolean not null default false,
  replaces uuid,
  created_at timestamptz not null default now(),
  synced_at timestamptz not null default now()
);
create index if not exists subscriptions_user on studio.subscriptions (user_id, created_at desc);

create table if not exists studio.payments (
  id text primary key,
  user_id uuid references studio.users on delete set null,
  email text not null default '',
  plan_id text,
  razorpay_subscription_id text,
  amount_paise bigint not null,
  currency text not null,
  status text not null,
  method text,
  created_at timestamptz not null default now()
);
create index if not exists payments_user on studio.payments (user_id, created_at desc);

create table if not exists studio.webhook_events (
  id text primary key,
  event text not null,
  received_at timestamptz not null default now()
);

create table if not exists studio.settings (
  key text primary key,
  value text not null
);

do $$
declare t text;
begin
  foreach t in array array['users','sessions','plans','voices','generations','usage','subscriptions','payments','webhook_events','settings'] loop
    execute format('alter table studio.%I enable row level security', t);
  end loop;
end $$;

insert into studio.settings (key, value) values ('model', 'eleven_multilingual_v2'), ('usd_per_1000_characters', '0.08')
on conflict (key) do nothing;
