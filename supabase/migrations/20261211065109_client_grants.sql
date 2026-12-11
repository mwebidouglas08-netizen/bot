-- Supabase's default table grants commonly grant broad DML to anon/authenticated.
-- RLS does not protect TRUNCATE or REFERENCES privileges; grant only required operations.
revoke all privileges on table public.profiles from anon, authenticated;
revoke all privileges on table public.rounds from anon, authenticated;
revoke all privileges on table public.fairness_records from anon, authenticated;
revoke all privileges on table public.server_seed_commitments from anon, authenticated;
revoke all privileges on table public.monitoring_events from anon, authenticated;
revoke all privileges on table public.strategies from anon, authenticated;
revoke all privileges on table public.simulation_sessions from anon, authenticated;
revoke all privileges on table public.simulation_bets from anon, authenticated;
revoke all privileges on table public.risk_settings from anon, authenticated;
revoke all privileges on table public.audit_logs from anon, authenticated;

-- Explicit least-privilege client grants; policies further scope rows by auth.uid().
grant select on table public.profiles to authenticated;
grant update (username) on table public.profiles to authenticated;
grant select on table public.rounds to authenticated;
-- Fairness records, monitoring events: server-only (revealed seeds remain confidential).
grant select on table public.server_seed_commitments to authenticated;
grant select, insert, update, delete on table public.strategies to authenticated;
grant select on table public.simulation_sessions to authenticated;
grant select on table public.simulation_bets to authenticated;
grant select, insert, update, delete on table public.risk_settings to authenticated;
grant select on table public.audit_logs to authenticated;

grant all privileges on table public.profiles, public.rounds, public.fairness_records,
  public.server_seed_commitments, public.monitoring_events, public.strategies,
  public.simulation_sessions, public.simulation_bets, public.risk_settings, public.audit_logs
  to service_role;
