create index if not exists rounds_source_timestamp_idx on public.rounds (source_timestamp desc);
create index if not exists rounds_created_at_idx on public.rounds (created_at desc);
create index if not exists rounds_status_timestamp_idx on public.rounds (round_status, source_timestamp desc);
create index if not exists fairness_records_round_created_idx on public.fairness_records (round_id, created_at desc);
create index if not exists fairness_records_status_idx on public.fairness_records (verification_status, created_at desc);
create index if not exists commitments_round_idx on public.server_seed_commitments (associated_round_id, created_at desc);
create index if not exists monitoring_events_received_idx on public.monitoring_events (received_at desc);
create index if not exists monitoring_events_type_idx on public.monitoring_events (event_type, received_at desc);
create index if not exists strategies_user_created_idx on public.strategies (user_id, created_at desc);
create index if not exists simulations_user_started_idx on public.simulation_sessions (user_id, started_at desc);
create index if not exists simulation_bets_session_created_idx on public.simulation_bets (session_id, created_at);
create index if not exists audit_logs_user_created_idx on public.audit_logs (user_id, created_at desc);

alter table public.profiles enable row level security;
alter table public.rounds enable row level security;
alter table public.fairness_records enable row level security;
alter table public.server_seed_commitments enable row level security;
alter table public.monitoring_events enable row level security;
alter table public.strategies enable row level security;
alter table public.simulation_sessions enable row level security;
alter table public.simulation_bets enable row level security;
alter table public.risk_settings enable row level security;
alter table public.audit_logs enable row level security;

-- Profiles: self-only. Role changes are separately rejected by a trigger.
drop policy if exists profiles_select_self on public.profiles;
create policy profiles_select_self on public.profiles for select to authenticated using (id = (select auth.uid()));
drop policy if exists profiles_update_self on public.profiles;
create policy profiles_update_self on public.profiles for update to authenticated using (id = (select auth.uid())) with check (id = (select auth.uid()));
revoke update on table public.profiles from anon, authenticated;
grant update (username) on table public.profiles to authenticated;

-- Trust-owned monitoring and historical evidence tables are read-only through the public API.
drop policy if exists rounds_read_public on public.rounds;
drop policy if exists rounds_read_authenticated on public.rounds;
create policy rounds_read_authenticated on public.rounds for select to authenticated using (true);
-- Fairness rows contain revealed seed material and remain server-only. The verifier
-- returns only the requested calculation to the authenticated caller.
drop policy if exists commitments_read_authenticated on public.server_seed_commitments;
create policy commitments_read_authenticated on public.server_seed_commitments for select to authenticated using (true);

-- Monitoring events and audit records are server-only; no client policies are granted.

-- Owner policies for private application records.
drop policy if exists strategies_owner_all on public.strategies;
create policy strategies_owner_all on public.strategies for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists simulation_sessions_owner_all on public.simulation_sessions;
drop policy if exists simulation_sessions_owner_read on public.simulation_sessions;
create policy simulation_sessions_owner_read on public.simulation_sessions for select to authenticated
  using (user_id = (select auth.uid()));
drop policy if exists simulation_bets_owner_all on public.simulation_bets;
drop policy if exists simulation_bets_owner_read on public.simulation_bets;
create policy simulation_bets_owner_read on public.simulation_bets for select to authenticated
  using (exists (select 1 from public.simulation_sessions s where s.id = session_id and s.user_id = (select auth.uid())));
drop policy if exists risk_settings_owner_all on public.risk_settings;
create policy risk_settings_owner_all on public.risk_settings for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists audit_logs_owner_read on public.audit_logs;
create policy audit_logs_owner_read on public.audit_logs for select to authenticated
  using (user_id = (select auth.uid()));

-- No INSERT/UPDATE/DELETE policies for rounds, fairness, commitments, monitoring or audit.
