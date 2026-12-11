-- Durable rolling 24h provider-attempt budget. No customer data or model text.
create table public.kishin_model_attempts (
  id bigint generated always as identity primary key,
  attempted_at timestamptz not null default clock_timestamp()
);
alter table public.kishin_model_attempts enable row level security;
revoke all on public.kishin_model_attempts from public, anon, authenticated;
grant select, insert on public.kishin_model_attempts to service_role;
grant usage, select on sequence public.kishin_model_attempts_id_seq to service_role;
create index kishin_model_attempts_at_idx on public.kishin_model_attempts(attempted_at);
create function public.kishin_reserve_model_attempt() returns boolean
language plpgsql security invoker set search_path = '' as $$
begin
  perform pg_catalog.pg_advisory_xact_lock(72103429);
  if (select count(*) from public.kishin_model_attempts where attempted_at > clock_timestamp() - interval '24 hours') >= 20 then
    return false;
  end if;
  insert into public.kishin_model_attempts default values;
  return true;
end;
$$;
revoke execute on function public.kishin_reserve_model_attempt() from public, anon, authenticated;
grant execute on function public.kishin_reserve_model_attempt() to service_role;
