-- Attach user-entered fairness checks to the authenticated owner. Keep seed
-- preimages server-only while granting callers access to safe evidence fields.
alter table public.fairness_records
  add column if not exists owner_id uuid references auth.users(id) on delete cascade;
create index if not exists fairness_records_owner_created_idx
  on public.fairness_records (owner_id, created_at desc);

alter table public.fairness_records enable row level security;
drop policy if exists fairness_records_owner_read on public.fairness_records;
create policy fairness_records_owner_read on public.fairness_records
  for select to authenticated using (owner_id = (select auth.uid()));

-- Do not grant SELECT on the table as a whole: in particular, server_seed must
-- never be available through the client PostgREST API.
grant select (
  id, owner_id, round_id, server_seed_hash, client_seeds, hash_algorithm,
  calculated_hash, extracted_hex, extracted_decimal, calculated_multiplier,
  recorded_multiplier, verification_status, verification_details, created_at
) on table public.fairness_records to authenticated;

-- This table is deliberately not added to the Realtime publication because it
-- stores a server_seed column. Realtime must not publish that column.

notify pgrst, 'reload schema';
