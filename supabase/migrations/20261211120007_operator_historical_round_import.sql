-- Trusted, idempotent historical import. The caller can never label imported
-- observations as authorized_live; the operator role is checked in the database.
create or replace function public.import_historical_rounds(p_rounds jsonb)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_role text;
  v_round jsonb;
  v_external_id text;
  v_status text;
  v_multiplier numeric;
  v_source_timestamp timestamptz;
  v_round_uuid uuid;
  v_created integer := 0;
  v_duplicates integer := 0;
  v_total integer := 0;
begin
  if v_user_id is null then
    raise exception 'authenticated user required' using errcode = '28000';
  end if;
  select role into v_role from public.profiles where id = v_user_id;
  if coalesce(v_role, '') not in ('operator', 'admin') then
    raise exception 'operator role required for historical imports' using errcode = '42501';
  end if;
  if jsonb_typeof(p_rounds) <> 'array' or jsonb_array_length(p_rounds) = 0 then
    raise exception 'rounds must be a non-empty JSON array' using errcode = '22023';
  end if;
  if jsonb_array_length(p_rounds) > 5000 then
    raise exception 'historical import is limited to 5000 rows per request' using errcode = '22023';
  end if;

  for v_round in select value from jsonb_array_elements(p_rounds)
  loop
    v_total := v_total + 1;
    v_external_id := btrim(coalesce(v_round ->> 'external_round_id', ''));
    if length(v_external_id) < 1 or length(v_external_id) > 128 then
      raise exception 'external_round_id must contain 1 to 128 characters' using errcode = '22023';
    end if;
    v_status := coalesce(nullif(v_round ->> 'round_status', ''), 'completed');
    if v_status not in ('bet', 'run', 'end', 'completed', 'unknown') then
      raise exception 'unsupported round_status' using errcode = '22023';
    end if;
    v_multiplier := nullif(v_round ->> 'crash_multiplier', '')::numeric;
    if v_multiplier is not null and v_multiplier < 1 then
      raise exception 'crash_multiplier must be at least 1' using errcode = '22023';
    end if;
    v_source_timestamp := nullif(v_round ->> 'source_timestamp', '')::timestamptz;

    insert into public.rounds (
      external_round_id, crash_multiplier, round_status, source_type, source_timestamp, payload
    ) values (
      v_external_id,
      v_multiplier,
      v_status,
      'historical_import',
      v_source_timestamp,
      coalesce(v_round -> 'payload', '{}'::jsonb)
    ) on conflict (external_round_id) do nothing
    returning id into v_round_uuid;

    if v_round_uuid is not null then
      v_created := v_created + 1;
      insert into public.monitoring_events (
        event_id, event_type, round_id, event_payload, source_type
      ) values (
        'history-import:' || v_external_id,
        'historical_round_imported',
        v_round_uuid,
        jsonb_build_object('external_round_id', v_external_id, 'provenance', 'historical_import'),
        'historical_import'
      ) on conflict (event_id) do nothing;
    else
      v_duplicates := v_duplicates + 1;
    end if;
    v_round_uuid := null;
  end loop;

  insert into public.audit_logs (user_id, action, resource_type, metadata)
  values (
    v_user_id,
    'historical_rounds_imported',
    'rounds',
    jsonb_build_object('total', v_total, 'created', v_created, 'duplicates', v_duplicates)
  );

  return jsonb_build_object(
    'imported', v_total,
    'created', v_created,
    'duplicates', v_duplicates,
    'source_type', 'historical_import'
  );
end;
$$;
revoke all on function public.import_historical_rounds(jsonb) from public, anon;
grant execute on function public.import_historical_rounds(jsonb) to authenticated;
notify pgrst, 'reload schema';
