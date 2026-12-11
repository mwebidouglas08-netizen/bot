create or replace function public.set_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists strategies_set_updated_at on public.strategies;
create trigger strategies_set_updated_at before update on public.strategies
for each row execute procedure public.set_updated_at();

drop trigger if exists risk_settings_set_updated_at on public.risk_settings;
create trigger risk_settings_set_updated_at before update on public.risk_settings
for each row execute procedure public.set_updated_at();
