-- Keep up to four model attempts available per outstanding credit.
-- Payment reservations and all model callers share the same lock.
create or replace function public.kishin_reserve_model_attempt() returns boolean
language plpgsql security invoker set search_path='' as $$
declare protected bigint;
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 select 4*(coalesce((select sum(greatest(balance,0)) from public.kishin_live_credit_balances),0)
         + coalesce((select sum(credits) from public.kishin_live_checkout_orders
              where status='pending' and unpaid_terminal_status is null),0))
 into protected;
 if (public.kishin_model_budget_status()->>'remaining')::int <= protected then
  return false;
 end if;
 insert into public.kishin_model_attempts default values;
 return true;
end $$;

create function public.kishin_reserve_paid_attempt(p_user uuid) returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if not exists(select 1 from public.kishin_live_credit_balances where user_id=p_user and balance>0)
    or (public.kishin_model_budget_status()->>'remaining')::int < 1 then
  return false;
 end if;
 insert into public.kishin_model_attempts default values;
 return true;
end $$;
revoke execute on function public.kishin_reserve_paid_attempt(uuid) from public,anon,authenticated;
grant execute on function public.kishin_reserve_paid_attempt(uuid) to service_role;
