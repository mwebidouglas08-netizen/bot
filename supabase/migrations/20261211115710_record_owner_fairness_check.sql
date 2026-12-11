-- Narrow owner-scoped writer for commitment checks. The function never stores
-- a server-seed preimage and refuses caller-supplied VERIFIED states.
create or replace function public.record_fairness_check(p_record jsonb)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_record_id uuid;
  v_round_id uuid := nullif(p_record ->> 'round_id', '')::uuid;
  v_status text := coalesce(p_record ->> 'verification_status', 'INSUFFICIENT_DATA');
begin
  if v_user_id is null then
    raise exception 'authenticated user required' using errcode = '28000';
  end if;
  if v_status not in ('FAILED', 'INSUFFICIENT_DATA') then
    raise exception 'caller cannot assert a verified crash outcome' using errcode = '22023';
  end if;

  insert into public.fairness_records (
    owner_id, round_id, server_seed, server_seed_hash, client_seeds,
    hash_algorithm, calculated_hash, extracted_hex, extracted_decimal,
    calculated_multiplier, recorded_multiplier, verification_status,
    verification_details
  ) values (
    v_user_id,
    v_round_id,
    null,
    nullif(p_record ->> 'server_seed_hash', ''),
    '[]'::jsonb,
    nullif(p_record ->> 'hash_algorithm', ''),
    null,
    null,
    null,
    null,
    nullif(p_record ->> 'recorded_multiplier', '')::numeric,
    v_status,
    coalesce(p_record -> 'verification_details', '{}'::jsonb)
  ) returning id into v_record_id;

  insert into public.audit_logs (user_id, action, resource_type, resource_id, metadata)
  values (
    v_user_id,
    'fairness_check',
    'fairness_record',
    v_record_id::text,
    jsonb_build_object('verification_status', v_status)
  );

  return v_record_id;
end;
$$;
revoke all on function public.record_fairness_check(jsonb) from public, anon;
grant execute on function public.record_fairness_check(jsonb) to authenticated;
notify pgrst, 'reload schema';
