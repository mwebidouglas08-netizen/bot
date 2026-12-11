-- Initial application schema; additive only. Existing tables are not dropped or rewritten.
create extension if not exists pgcrypto with schema extensions;

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text,
  username text unique,
  role text not null default 'user' check (role in ('user','operator','admin')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create or replace function public.handle_new_auth_user()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, email, username)
  values (new.id, new.email, nullif(new.raw_user_meta_data ->> 'username', ''))
  on conflict (id) do update set email = excluded.email;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
for each row execute procedure public.handle_new_auth_user();

create or replace function public.protect_profile_role()
returns trigger language plpgsql set search_path = '' as $$
begin
  if new.role is distinct from old.role and auth.role() <> 'service_role' then
    raise exception 'profile role may only be changed by a trusted operator';
  end if;
  new.updated_at := now();
  return new;
end;
$$;
drop trigger if exists protect_profile_role on public.profiles;
create trigger protect_profile_role before update on public.profiles
for each row execute procedure public.protect_profile_role();

create table if not exists public.rounds (
  id uuid primary key default gen_random_uuid(),
  external_round_id text not null unique check (length(external_round_id) between 1 and 128),
  crash_multiplier numeric(12,4) check (crash_multiplier is null or crash_multiplier >= 1),
  round_status text not null default 'completed' check (round_status in ('bet','run','end','completed','unknown')),
  source_type text not null default 'import' check (source_type in ('authorized_live','historical_import','simulation','unknown')),
  source_timestamp timestamptz,
  received_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  payload jsonb not null default '{}'::jsonb
);

create table if not exists public.fairness_records (
  id uuid primary key default gen_random_uuid(),
  round_id uuid references public.rounds(id) on delete cascade,
  server_seed text,
  server_seed_hash text,
  client_seeds jsonb not null default '[]'::jsonb check (jsonb_typeof(client_seeds) = 'array'),
  hash_algorithm text,
  calculated_hash text,
  extracted_hex text,
  extracted_decimal numeric(78,0),
  calculated_multiplier numeric(12,4),
  recorded_multiplier numeric(12,4),
  verification_status text not null default 'INSUFFICIENT_DATA' check (verification_status in ('VERIFIED','FAILED','INSUFFICIENT_DATA')),
  verification_details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.server_seed_commitments (
  id uuid primary key default gen_random_uuid(),
  commitment_hash text not null,
  commitment_algorithm text not null default 'SHA-256',
  commitment_status text not null default 'published' check (commitment_status in ('published','revealed','verified','failed','unknown')),
  associated_round_id uuid references public.rounds(id) on delete set null,
  published_at timestamptz,
  revealed_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.monitoring_events (
  id uuid primary key default gen_random_uuid(),
  event_id text not null unique check (length(event_id) between 1 and 256),
  event_type text not null,
  round_id uuid references public.rounds(id) on delete set null,
  event_payload jsonb not null default '{}'::jsonb,
  source_type text not null default 'system',
  received_at timestamptz not null default now(),
  processed_at timestamptz
);
