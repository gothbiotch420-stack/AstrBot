create or replace function public.kishin_reserve_model_attempt() returns boolean
language plpgsql security invoker set search_path = '' as $$
begin
  perform pg_catalog.pg_advisory_xact_lock(72103429);
  if (select count(*) from public.kishin_model_attempts where attempted_at > clock_timestamp() - interval '24 hours') >= 120 then
    return false;
  end if;
  insert into public.kishin_model_attempts default values;
  return true;
end;
$$;
revoke execute on function public.kishin_reserve_model_attempt() from public, anon, authenticated;
grant execute on function public.kishin_reserve_model_attempt() to service_role;

create or replace function public.kishin_model_budget_status() returns jsonb
language sql stable security invoker set search_path = '' as $$
 select jsonb_build_object('remaining',greatest(0,120-count(*)),'limit',120,
   'seconds_until_slot',case when count(*)>=120 then greatest(0,ceil(extract(epoch from (min(attempted_at)+interval '24 hours'-now())))) else 0 end)
 from public.kishin_model_attempts where attempted_at>now()-interval '24 hours';
$$;
revoke execute on function public.kishin_model_budget_status() from public, anon, authenticated;
grant execute on function public.kishin_model_budget_status() to service_role;
-- Serialize new sales against other sales and the rolling attempt counter.
-- Existing requests retain their original idempotency and ownership checks.
create function public.kishin_square_limited_order(p_user uuid,p_request uuid,p_credits integer,p_policy text,p_location text,p_merchant text)
returns jsonb language plpgsql security invoker set search_path='' as $$
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if p_credits is distinct from 25 then raise exception 'Unsupported launch package'; end if;
 if not exists(select 1 from public.kishin_live_checkout_orders where id=p_request) then
  if (public.kishin_model_budget_status()->>'remaining')::int < 100
    or exists(select 1 from public.kishin_live_checkout_orders where status='pending' and unpaid_terminal_status is null)
    or exists(select 1 from public.kishin_live_credit_balances where balance>0)
  then return jsonb_build_object('capacity_full',true); end if;
 end if;
 return public.kishin_square_reserve_order(p_user,p_request,p_credits,p_policy,p_location,p_merchant);
end $$;
revoke execute on function public.kishin_square_limited_order(uuid,uuid,integer,text,text,text) from public,anon,authenticated;
grant execute on function public.kishin_square_limited_order(uuid,uuid,integer,text,text,text) to service_role;
