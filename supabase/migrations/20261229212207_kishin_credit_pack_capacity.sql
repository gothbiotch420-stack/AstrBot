-- One rolling allocation per active or pending pack. Never treat an entire
-- multi-day balance as payable out of one day of provider capacity.
create function public.kishin_pack_reserve()
returns bigint language sql stable security invoker set search_path='' as $$
 select coalesce(sum(n),0)::bigint from (
  select least(50,2*balance) as n from public.kishin_live_credit_balances where balance>0
  union all
  select least(50,2*credits) from public.kishin_live_checkout_orders
    where status='pending' and unpaid_terminal_status is null
 ) active;
$$;
revoke all on function public.kishin_pack_reserve() from public,anon,authenticated;
grant execute on function public.kishin_pack_reserve() to service_role;

create or replace function public.kishin_square_limited_order(p_user uuid,p_request uuid,p_credits integer,p_policy text,p_location text,p_merchant text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare committed bigint;
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if p_credits is null or p_credits not in (25,75,200,500) then raise exception 'Unsupported launch package'; end if;
 if not exists(select 1 from public.kishin_live_checkout_orders where id=p_request) then
  committed:=public.kishin_pack_reserve();
  if committed+50>200 or (public.kishin_model_budget_status()->>'remaining')::int < committed+50
     or exists(select 1 from public.kishin_live_checkout_orders where user_id=p_user and status='pending' and unpaid_terminal_status is null)
     or exists(select 1 from public.kishin_live_credit_balances where user_id=p_user and balance>0)
  then return jsonb_build_object('capacity_full',true); end if;
 end if;
 return public.kishin_square_reserve_order(p_user,p_request,p_credits,p_policy,p_location,p_merchant);
end $$;

-- Protect up to 50 attempts per open pack in each rolling window.
-- Longer replies, failed generations and retries may need a later window.
create or replace function public.kishin_reserve_model_attempt() returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if (public.kishin_model_budget_status()->>'remaining')::int <= public.kishin_pack_reserve() then return false; end if;
 insert into public.kishin_model_attempts default values;
 return true;
end $$;

create or replace function public.kishin_reserve_paid_attempt(p_user uuid) returns boolean
language plpgsql security invoker set search_path='' as $$
declare pack uuid; protected bigint;
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 select id into pack from public.kishin_live_checkout_orders
 where user_id=p_user and status='verified' order by created_at desc,id desc limit 1;
 if pack is null or not exists(select 1 from public.kishin_live_credit_balances where user_id=p_user and balance>0) then return false; end if;
 -- A buyer who has already used their share must not keep it locked a second time.
 select coalesce(sum(needed),0) into protected from (
   select least(2*b.balance,greatest(0,50-(select count(*) from public.kishin_model_attempts a
     where a.pack_id=o.id and a.attempted_at>now()-interval '24 hours'))) as needed
   from public.kishin_live_credit_balances b
   left join lateral (select id from public.kishin_live_checkout_orders
     where user_id=b.user_id and status='verified' order by created_at desc,id desc limit 1) o on true
   where b.balance>0 and b.user_id<>p_user
   union all
   select least(50,2*credits) from public.kishin_live_checkout_orders where status='pending' and unpaid_terminal_status is null
 ) reservations;
 if (public.kishin_model_budget_status()->>'remaining')::int <= protected then return false; end if;
 insert into public.kishin_model_attempts(pack_id) values(pack);
 return true;
end $$;
