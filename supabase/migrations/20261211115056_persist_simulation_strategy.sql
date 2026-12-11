-- Keep the strategy configuration used by each saved simulation in the
-- authenticated user's strategy list. All writes remain under caller RLS.
create or replace function public.save_simulation(p_simulation jsonb)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_session_id uuid;
  v_strategy_id uuid;
  v_strategy jsonb := p_simulation -> 'session' -> 'metadata' -> 'strategy';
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

  if jsonb_typeof(v_strategy) = 'object' and nullif(v_strategy ->> 'name', '') is not null then
    insert into public.strategies (user_id, name, strategy_type, configuration, is_active)
    values (
      v_user_id,
      left(v_strategy ->> 'name', 128),
      'simulation',
      v_strategy,
      false
    )
    on conflict (user_id, name) do update
      set strategy_type = excluded.strategy_type,
          configuration = excluded.configuration,
          updated_at = now()
    returning id into v_strategy_id;
  end if;

  insert into public.simulation_sessions (
    user_id, strategy_id, initial_balance, final_balance, total_bets, total_wins,
    total_losses, net_result, maximum_drawdown, status, started_at, completed_at, metadata
  ) values (
    v_user_id,
    v_strategy_id,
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
    jsonb_build_object('bets', (v_session ->> 'total_bets')::integer, 'strategy_id', v_strategy_id)
  );

  return v_session_id;
end;
$$;
revoke all on function public.save_simulation(jsonb) from public, anon;
grant execute on function public.save_simulation(jsonb) to authenticated;
notify pgrst, 'reload schema';
