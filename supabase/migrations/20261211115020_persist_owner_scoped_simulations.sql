-- Persist simulations through the caller's JWT so Postgres applies owner RLS.
-- Additive only: preserve the existing project schema and historical records.
alter table public.simulation_bets
  add column if not exists source_round_id text,
  add column if not exists bet_index integer not null default 0,
  add column if not exists actual_multiplier numeric(12,4),
  add column if not exists cashed_out boolean not null default false,
  add column if not exists payout numeric(18,2) not null default 0,
  add column if not exists profit numeric(18,2) not null default 0,
  add column if not exists bankroll_after numeric(18,2) not null default 0;

create unique index if not exists simulation_bets_session_bet_index_uidx
  on public.simulation_bets (session_id, bet_index)
  where bet_index > 0;

-- Users may create only their own sessions. Results remain readable only to the owner.
drop policy if exists simulation_sessions_owner_insert on public.simulation_sessions;
create policy simulation_sessions_owner_insert on public.simulation_sessions
  for insert to authenticated with check (user_id = (select auth.uid()));
grant insert on table public.simulation_sessions to authenticated;

-- A result row can only be attached to a session owned by the caller.
drop policy if exists simulation_bets_owner_insert on public.simulation_bets;
create policy simulation_bets_owner_insert on public.simulation_bets
  for insert to authenticated
  with check (exists (
    select 1 from public.simulation_sessions s
    where s.id = simulation_bets.session_id and s.user_id = (select auth.uid())
  ));
grant insert on table public.simulation_bets to authenticated;

-- Audit events are insert-only for the authenticated owner and remain owner-readable.
drop policy if exists audit_logs_owner_insert on public.audit_logs;
create policy audit_logs_owner_insert on public.audit_logs
  for insert to authenticated with check (user_id = (select auth.uid()));
grant insert on table public.audit_logs to authenticated;

-- Atomic, RLS-enforced persistence for a completed simulation and its results.
create or replace function public.save_simulation(p_simulation jsonb)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_session_id uuid;
  v_session jsonb := p_simulation -> 'session';
  v_bet jsonb;
  v_round_id uuid;
begin
  if v_user_id is null then
    raise exception 'authenticated user required' using errcode = '28000';
  end if;
  if jsonb_typeof(v_session) <> 'object' then
    raise exception 'session payload must be an object' using errcode = '22023';
  end if;
  if jsonb_typeof(coalesce(p_simulation -> 'bets', '[]'::jsonb)) <> 'array' then
    raise exception 'bets payload must be an array' using errcode = '22023';
  end if;

  insert into public.simulation_sessions (
    user_id, initial_balance, final_balance, total_bets, total_wins, total_losses,
    net_result, maximum_drawdown, status, started_at, completed_at, metadata
  ) values (
    v_user_id,
    (v_session ->> 'initial_balance')::numeric,
    (v_session ->> 'final_balance')::numeric,
    (v_session ->> 'total_bets')::integer,
    (v_session ->> 'total_wins')::integer,
    (v_session ->> 'total_losses')::integer,
    (v_session ->> 'net_result')::numeric,
    (v_session ->> 'maximum_drawdown')::numeric,
    coalesce(v_session ->> 'status', 'completed'),
    coalesce((v_session ->> 'started_at')::timestamptz, now()),
    coalesce((v_session ->> 'completed_at')::timestamptz, now()),
    coalesce(v_session -> 'metadata', '{}'::jsonb)
  ) returning id into v_session_id;

  for v_bet in select value from jsonb_array_elements(coalesce(p_simulation -> 'bets', '[]'::jsonb))
  loop
    v_round_id := nullif(v_bet ->> 'round_id', '')::uuid;
    insert into public.simulation_bets (
      session_id, round_id, source_round_id, bet_index, simulated_stake,
      cashout_multiplier, simulated_result, actual_multiplier, outcome,
      cashed_out, payout, profit, bankroll_after
    ) values (
      v_session_id,
      v_round_id,
      nullif(v_bet ->> 'source_round_id', ''),
      (v_bet ->> 'bet_index')::integer,
      (v_bet ->> 'simulated_stake')::numeric,
      (v_bet ->> 'cashout_multiplier')::numeric,
      (v_bet ->> 'simulated_result')::numeric,
      (v_bet ->> 'actual_multiplier')::numeric,
      (v_bet ->> 'outcome'),
      coalesce((v_bet ->> 'cashed_out')::boolean, false),
      (v_bet ->> 'payout')::numeric,
      (v_bet ->> 'profit')::numeric,
      (v_bet ->> 'bankroll_after')::numeric
    );
  end loop;

  insert into public.audit_logs (user_id, action, resource_type, resource_id, metadata)
  values (
    v_user_id,
    'simulation_run',
    'simulation_session',
    v_session_id::text,
    jsonb_build_object('bets', (v_session ->> 'total_bets')::integer)
  );

  return v_session_id;
end;
$$;
revoke all on function public.save_simulation(jsonb) from public, anon;
grant execute on function public.save_simulation(jsonb) to authenticated;
