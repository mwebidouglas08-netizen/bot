-- Ensure newly registered Auth users receive safe default risk controls as well as a profile.
create or replace function public.handle_new_auth_user()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, email, username)
  values (new.id, new.email, nullif(new.raw_user_meta_data ->> 'username', ''))
  on conflict (id) do update set email = excluded.email;
  insert into public.risk_settings (user_id) values (new.id)
  on conflict (user_id) do nothing;
  return new;
end;
$$;
