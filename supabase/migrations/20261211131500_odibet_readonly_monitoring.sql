-- Additive, not applied automatically: read-only OdiBet monitoring foundation.
-- Browser credentials, cookies, tokens, raw page HTML, and claim attempts are not stored.

create table if not exists public.odibet_promotion_events (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  event_id text not null check (length(event_id) = 64),
  source_kind text not null check (source_kind in ('live_ui','historical_import','simulated','static_bundle','fixture')),
  promotion_type text not null check (promotion_type in ('rain','free_bet','unknown')),
  promotion_status text not null check (promotion_status in ('announced','available','claimed','expired','unavailable','unknown')),
  confidence text not null check (confidence in ('high','medium','low')),
  identity_quality text not null check (identity_quality in ('visible_id','fingerprint_only')),
  display_text text not null default '' check (length(display_text) <= 520),
  amount_display text check (amount_display is null or length(amount_display) <= 80),
  visible_timestamp timestamptz,
  expires_at timestamptz,
  observed_at timestamptz not null,
  evidence jsonb not null default '{}'::jsonb check (jsonb_typeof(evidence) = 'object'),
  created_at timestamptz not null default now(),
  unique (owner_id, event_id)
);
create index if not exists odibet_promotion_events_owner_observed_idx
  on public.odibet_promotion_events (owner_id, observed_at desc);
create index if not exists odibet_promotion_events_owner_status_idx
  on public.odibet_promotion_events (owner_id, promotion_status, observed_at desc);

create table if not exists public.odibet_notifications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  event_id text not null,
  channel text not null check (channel in ('dashboard')),
  delivery_status text not null default 'queued' check (delivery_status in ('queued','delivered','failed')),
  title text not null check (length(title) <= 120),
  body text not null check (length(body) <= 600),
  attempt_count integer not null default 0 check (attempt_count >= 0),
  last_error_code text check (last_error_code is null or length(last_error_code) <= 80),
  created_at timestamptz not null default now(),
  delivered_at timestamptz,
  unique (owner_id, event_id, channel),
  foreign key (owner_id, event_id)
    references public.odibet_promotion_events(owner_id, event_id) on delete cascade
);
create index if not exists odibet_notifications_owner_created_idx
  on public.odibet_notifications (owner_id, created_at desc);

create table if not exists public.odibet_credit_verifications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  event_id text not null,
  verification_id text not null check (length(verification_id) = 64),
  evidence_source text not null check (evidence_source in ('live_ui','fixture')),
  verification_status text not null check (verification_status in ('unconfirmed','credit_confirmed_available','credit_confirmed_expired')),
  value_type text not null check (value_type in ('free_bet','cash','unknown')),
  amount numeric(18,4) check (amount is null or amount >= 0),
  currency text check (currency is null or length(currency) <= 12),
  account_entry_id_hash text,
  expires_at timestamptz,
  observed_at timestamptz not null,
  evidence jsonb not null default '{}'::jsonb check (jsonb_typeof(evidence) = 'object'),
  created_at timestamptz not null default now(),
  unique (owner_id, verification_id),
  foreign key (owner_id, event_id)
    references public.odibet_promotion_events(owner_id, event_id) on delete cascade
);
create index if not exists odibet_credit_verifications_owner_observed_idx
  on public.odibet_credit_verifications (owner_id, observed_at desc);

create table if not exists public.odibet_worker_status (
  owner_id uuid primary key references public.profiles(id) on delete cascade,
  worker_id text,
  worker_state text not null default 'not_configured'
    check (worker_state in ('not_configured','starting','observing','reauth_required','degraded','stopped')),
  auth_state text not null default 'unknown'
    check (auth_state in ('unknown','valid','expired','reauth_required','blocked')),
  last_heartbeat timestamptz,
  last_observed_at timestamptz,
  last_error_code text check (last_error_code is null or length(last_error_code) <= 80),
  updated_at timestamptz not null default now()
);

alter table public.odibet_promotion_events enable row level security;
alter table public.odibet_notifications enable row level security;
alter table public.odibet_credit_verifications enable row level security;
alter table public.odibet_worker_status enable row level security;

revoke all on public.odibet_promotion_events from anon, authenticated;
revoke all on public.odibet_notifications from anon, authenticated;
revoke all on public.odibet_credit_verifications from anon, authenticated;
revoke all on public.odibet_worker_status from anon, authenticated;
grant select on public.odibet_promotion_events to authenticated;
grant select on public.odibet_notifications to authenticated;
grant select on public.odibet_credit_verifications to authenticated;
grant select on public.odibet_worker_status to authenticated;
grant all on public.odibet_promotion_events to service_role;
grant all on public.odibet_notifications to service_role;
grant all on public.odibet_credit_verifications to service_role;
grant all on public.odibet_worker_status to service_role;

create policy odibet_promotion_events_owner_read on public.odibet_promotion_events
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_notifications_owner_read on public.odibet_notifications
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_credit_verifications_owner_read on public.odibet_credit_verifications
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_worker_status_owner_read on public.odibet_worker_status
  for select to authenticated using (owner_id = (select auth.uid()));

-- Realtime is only for owner-readable, sanitized records; RLS still applies per subscriber.
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_promotion_events') then
      alter publication supabase_realtime add table public.odibet_promotion_events;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_notifications') then
      alter publication supabase_realtime add table public.odibet_notifications;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_credit_verifications') then
      alter publication supabase_realtime add table public.odibet_credit_verifications;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_worker_status') then
      alter publication supabase_realtime add table public.odibet_worker_status;
    end if;
  end if;
end $$;

notify pgrst, 'reload schema';
