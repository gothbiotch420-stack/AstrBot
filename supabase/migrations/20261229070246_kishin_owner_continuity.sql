-- Store only keyed fingerprints. Sessions have a fixed lifetime, no sliding refresh.
create table public.kishin_owner_sessions (
 fingerprint text primary key check (fingerprint ~ '^[0-9a-f]{64}$'),
 expires_at timestamptz not null default (now()+interval '8 hours')
);
alter table public.kishin_owner_sessions enable row level security;
revoke all on public.kishin_owner_sessions from public, anon, authenticated, service_role;
grant select, insert, delete on public.kishin_owner_sessions to service_role;
create policy owner_backend on public.kishin_owner_sessions to service_role
 using (true) with check (true);

create function public.kishin_owner_session(p_action text, p_fingerprint text)
returns boolean language plpgsql security invoker set search_path='' as $$
begin
 if p_action='open' then
  delete from public.kishin_owner_sessions where expires_at<=now();
  insert into public.kishin_owner_sessions(fingerprint) values(p_fingerprint);
  return true;
 elsif p_action='close' then
  delete from public.kishin_owner_sessions where fingerprint=p_fingerprint;
  return true;
 elsif p_action='check' then
  return exists(select from public.kishin_owner_sessions where fingerprint=p_fingerprint and expires_at>now());
 end if;
 return false;
end $$;
revoke all on function public.kishin_owner_session(text,text) from public, anon, authenticated;
grant execute on function public.kishin_owner_session(text,text) to service_role;

-- Serialize with order admission. A pack requires 25 credits x two attempts.
create function public.kishin_reserve_owner_attempt() returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if (public.kishin_model_budget_status()->>'remaining')::int <= 50 then return false; end if;
 return public.kishin_reserve_model_attempt();
end $$;
revoke all on function public.kishin_reserve_owner_attempt() from public, anon, authenticated;
grant execute on function public.kishin_reserve_owner_attempt() to service_role;
