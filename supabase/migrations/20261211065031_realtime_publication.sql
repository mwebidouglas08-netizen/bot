-- RLS is evaluated by Supabase Realtime against the subscriber's JWT.
-- Add only the data tables needed for UI change notifications.
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='rounds') then
      alter publication supabase_realtime add table public.rounds;
    end if;
    if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='simulation_sessions') then
      alter publication supabase_realtime add table public.simulation_sessions;
    end if;
  end if;
end $$;
