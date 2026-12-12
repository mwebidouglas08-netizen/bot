-- Runtime support for the read-only OdiBet monitor. Apply only after the base
-- odibet_readonly_monitoring migration; no credentials/session data are stored.

create table if not exists public.odibet_monitor_configurations (
  owner_id uuid primary key references public.profiles(id) on delete cascade,
  monitor_enabled boolean not null default false,
  observation_authorized boolean not null default false,
  cloud_session_authorized boolean not null default false,
  notification_channels text[] not null default array['dashboard']::text[],
  updated_at timestamptz not null default now(),
  check (notification_channels <@ array['dashboard','telegram']::text[])
);

create table if not exists public.odibet_promotion_state_changes (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  event_id text not null,
  previous_status text check (previous_status is null or previous_status in ('announced','available','claimed','expired','unavailable','unknown')),
  new_status text not null check (new_status in ('announced','available','claimed','expired','unavailable','unknown')),
  source_kind text not null check (source_kind in ('live_ui','owner_confirmed','operator_confirmed','system')),
  observed_at timestamptz not null,
  evidence_summary text not null default '' check (length(evidence_summary) <= 240),
  created_at timestamptz not null default now(),
  foreign key (owner_id, event_id)
    references public.odibet_promotion_events(owner_id, event_id) on delete cascade
);
create index if not exists odibet_promotion_state_changes_owner_event_idx
  on public.odibet_promotion_state_changes (owner_id, event_id, created_at desc);

create table if not exists public.odibet_monitoring_errors (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  worker_id uuid,
  error_code text not null check (error_code ~ '^[a-z0-9_.-]{1,80}$'),
  error_category text not null check (error_category in ('browser','authentication','network','database','notification','configuration','unknown')),
  occurred_at timestamptz not null default now(),
  recovered_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists odibet_monitoring_errors_owner_occurred_idx
  on public.odibet_monitoring_errors (owner_id, occurred_at desc);

create table if not exists public.odibet_audit_events (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  event_code text not null check (event_code in (
    'monitor_started','monitor_stopped','lease_acquired','lease_lost',
    'reauth_required','promotion_detected','notification_queued',
    'notification_delivered','notification_failed','credit_confirmed',
    'owner_state_confirmed'
  )),
  actor_kind text not null check (actor_kind in ('worker','owner','operator','system')),
  event_id text,
  occurred_at timestamptz not null default now(),
  details jsonb not null default '{}'::jsonb check (jsonb_typeof(details) = 'object'),
  foreign key (owner_id, event_id)
    references public.odibet_promotion_events(owner_id, event_id) on delete cascade
);
create index if not exists odibet_audit_events_owner_occurred_idx
  on public.odibet_audit_events (owner_id, occurred_at desc);

create table if not exists public.odibet_worker_leases (
  owner_id uuid primary key references public.profiles(id) on delete cascade,
  worker_id uuid not null,
  acquired_at timestamptz not null default now(),
  expires_at timestamptz not null,
  updated_at timestamptz not null default now()
);
create index if not exists odibet_worker_leases_expires_idx
  on public.odibet_worker_leases (expires_at);

alter table public.odibet_notifications
  drop constraint if exists odibet_notifications_channel_check;
alter table public.odibet_notifications
  add constraint odibet_notifications_channel_check check (channel in ('dashboard','telegram'));
alter table public.odibet_worker_status
  add column if not exists browser_state text not null default 'unknown'
    check (browser_state in ('unknown','starting','connected','disconnected','blocked')),
  add column if not exists worker_process_alive boolean not null default false,
  add column if not exists worker_started_at timestamptz,
  add column if not exists last_successful_observation_at timestamptz,
  add column if not exists reconnect_count integer not null default 0 check (reconnect_count >= 0);

alter table public.odibet_notifications
  add column if not exists next_attempt_at timestamptz not null default now(),
  add column if not exists last_attempt_at timestamptz,
  add column if not exists locked_by uuid,
  add column if not exists locked_until timestamptz,
  add column if not exists max_attempts integer not null default 6 check (max_attempts between 1 and 10);
create index if not exists odibet_notifications_delivery_queue_idx
  on public.odibet_notifications (channel, delivery_status, next_attempt_at, created_at)
  where delivery_status = 'queued';

alter table public.odibet_monitor_configurations enable row level security;
alter table public.odibet_promotion_state_changes enable row level security;
alter table public.odibet_monitoring_errors enable row level security;
alter table public.odibet_audit_events enable row level security;
alter table public.odibet_worker_leases enable row level security;

revoke all on public.odibet_monitor_configurations from anon, authenticated;
revoke all on public.odibet_promotion_state_changes from anon, authenticated;
revoke all on public.odibet_monitoring_errors from anon, authenticated;
revoke all on public.odibet_audit_events from anon, authenticated;
revoke all on public.odibet_worker_leases from anon, authenticated;
grant select on public.odibet_monitor_configurations to authenticated;
grant select on public.odibet_promotion_state_changes to authenticated;
grant select on public.odibet_monitoring_errors to authenticated;
grant select on public.odibet_audit_events to authenticated;
grant all on public.odibet_monitor_configurations to service_role;
grant all on public.odibet_promotion_state_changes to service_role;
grant all on public.odibet_monitoring_errors to service_role;
grant all on public.odibet_audit_events to service_role;
grant all on public.odibet_worker_leases to service_role;

create policy odibet_monitor_configurations_owner_read on public.odibet_monitor_configurations
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_promotion_state_changes_owner_read on public.odibet_promotion_state_changes
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_monitoring_errors_owner_read on public.odibet_monitoring_errors
  for select to authenticated using (owner_id = (select auth.uid()));
create policy odibet_audit_events_owner_read on public.odibet_audit_events
  for select to authenticated using (owner_id = (select auth.uid()));

-- Atomic per-owner lease acquisition/renewal prevents accidental duplicate observers.
create or replace function public.try_acquire_odibet_worker_lease(
  p_owner_id uuid, p_worker_id uuid, p_lease_seconds integer default 90
) returns boolean
language plpgsql security definer set search_path = public, pg_temp as $$
declare acquired boolean := false;
begin
  if p_lease_seconds < 30 or p_lease_seconds > 300 then
    raise exception 'lease_duration_out_of_range';
  end if;
  insert into public.odibet_worker_leases (owner_id, worker_id, acquired_at, expires_at, updated_at)
  values (p_owner_id, p_worker_id, now(), now() + make_interval(secs => p_lease_seconds), now())
  on conflict (owner_id) do update
    set worker_id = excluded.worker_id,
        acquired_at = case when public.odibet_worker_leases.worker_id = excluded.worker_id
          then public.odibet_worker_leases.acquired_at else now() end,
        expires_at = excluded.expires_at,
        updated_at = now()
    where public.odibet_worker_leases.expires_at <= now()
       or public.odibet_worker_leases.worker_id = excluded.worker_id
  returning true into acquired;
  return coalesce(acquired, false);
end;
$$;

create or replace function public.release_odibet_worker_lease(p_owner_id uuid, p_worker_id uuid)
returns boolean language plpgsql security definer set search_path = public, pg_temp as $$
declare released_count integer := 0;
begin
  delete from public.odibet_worker_leases where owner_id = p_owner_id and worker_id = p_worker_id;
  get diagnostics released_count = row_count;
  return released_count > 0;
end;
$$;

create or replace function public.claim_odibet_notifications(p_worker_id uuid, p_limit integer default 10)
returns setof public.odibet_notifications
language plpgsql security definer set search_path = public, pg_temp as $$
begin
  update public.odibet_notifications
     set delivery_status = 'failed',
         locked_by = null,
         locked_until = null,
         last_error_code = 'max_attempts_exhausted'
   where channel = 'telegram'
     and delivery_status = 'queued'
     and attempt_count >= max_attempts
     and (locked_until is null or locked_until <= now());

  return query
  with selected as (
    select id from public.odibet_notifications
    where channel = 'telegram'
      and delivery_status = 'queued'
      and next_attempt_at <= now()
      and attempt_count < max_attempts
      and (locked_until is null or locked_until <= now())
    order by created_at
    for update skip locked
    limit least(greatest(coalesce(p_limit, 10), 1), 25)
  )
  update public.odibet_notifications n
     set locked_by = p_worker_id,
         locked_until = now() + interval '90 seconds',
         last_attempt_at = now(),
         attempt_count = n.attempt_count + 1
    from selected s
   where n.id = s.id
  returning n.*;
end;
$$;

create or replace function public.finish_odibet_notification(
  p_notification_id uuid, p_worker_id uuid, p_delivered boolean,
  p_error_code text default null, p_retry_seconds integer default 60
) returns boolean
language plpgsql security definer set search_path = public, pg_temp as $$
declare changed_count integer := 0;
begin
  if p_error_code is not null and p_error_code !~ '^[a-z0-9_.-]{1,80}$' then
    raise exception 'invalid_error_code';
  end if;
  update public.odibet_notifications
     set delivery_status = case
           when p_delivered then 'delivered'
           when attempt_count >= max_attempts then 'failed'
           else 'queued' end,
         delivered_at = case when p_delivered then now() else null end,
         last_error_code = case when p_delivered then null else coalesce(p_error_code, 'provider_error') end,
         next_attempt_at = case when p_delivered or attempt_count >= max_attempts then next_attempt_at
           else now() + make_interval(secs => least(greatest(coalesce(p_retry_seconds, 60), 5), 3600)) end,
         locked_by = null,
         locked_until = null
   where id = p_notification_id and locked_by = p_worker_id and channel = 'telegram';
  get diagnostics changed_count = row_count;
  return changed_count > 0;
end;
$$;

revoke all on function public.try_acquire_odibet_worker_lease(uuid, uuid, integer) from public, anon, authenticated;
revoke all on function public.release_odibet_worker_lease(uuid, uuid) from public, anon, authenticated;
revoke all on function public.claim_odibet_notifications(uuid, integer) from public, anon, authenticated;
revoke all on function public.finish_odibet_notification(uuid, uuid, boolean, text, integer) from public, anon, authenticated;
grant execute on function public.try_acquire_odibet_worker_lease(uuid, uuid, integer) to service_role;
grant execute on function public.release_odibet_worker_lease(uuid, uuid) to service_role;
grant execute on function public.claim_odibet_notifications(uuid, integer) to service_role;
grant execute on function public.finish_odibet_notification(uuid, uuid, boolean, text, integer) to service_role;

-- Include newly added owner-readable records in Realtime only if publication exists.
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_promotion_state_changes') then
      alter publication supabase_realtime add table public.odibet_promotion_state_changes;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_audit_events') then
      alter publication supabase_realtime add table public.odibet_audit_events;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_monitoring_errors') then
      alter publication supabase_realtime add table public.odibet_monitoring_errors;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='odibet_worker_status') then
      alter publication supabase_realtime add table public.odibet_worker_status;
    end if;
  end if;
end $$;

notify pgrst, 'reload schema';
