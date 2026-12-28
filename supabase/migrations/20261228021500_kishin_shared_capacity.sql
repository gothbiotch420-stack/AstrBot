-- All admission decisions share the existing rolling budget lock. Read pending
-- orders and settled balances in one snapshot so settlement never creates a gap.
create or replace function public.kishin_outstanding_credits(excluding_user uuid)
returns bigint language sql stable security invoker set search_path='' as $$
 select coalesce(sum(n),0)::bigint from (
  select balance as n from public.kishin_live_credit_balances
    where balance>0 and user_id is distinct from excluding_user
  union all
  select credits from public.kishin_live_checkout_orders
    where status='pending' and unpaid_terminal_status is null and user_id is distinct from excluding_user
 ) outstanding;
$$;
revoke execute on function public.kishin_outstanding_credits(uuid) from public,anon,authenticated;
grant execute on function public.kishin_outstanding_credits(uuid) to service_role;

create or replace function public.kishin_square_limited_order(p_user uuid,p_request uuid,p_credits integer,p_policy text,p_location text,p_merchant text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare committed bigint;
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if p_credits is distinct from 25 then raise exception 'Unsupported launch package'; end if;
 if not exists(select 1 from public.kishin_live_checkout_orders where id=p_request) then
  committed:=public.kishin_outstanding_credits(null);
  if committed+25>50 or (public.kishin_model_budget_status()->>'remaining')::int < 2*(committed+25)
     or exists(select 1 from public.kishin_live_checkout_orders where user_id=p_user and status='pending' and unpaid_terminal_status is null)
     or exists(select 1 from public.kishin_live_credit_balances where user_id=p_user and balance>0)
  then return jsonb_build_object('capacity_full',true); end if;
 end if;
 return public.kishin_square_reserve_order(p_user,p_request,p_credits,p_policy,p_location,p_merchant);
end $$;

-- Protect two attempts per other outstanding credit in this rolling window.
-- Longer replies, failed generations and retries may need a later window.
create or replace function public.kishin_reserve_model_attempt() returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 perform pg_catalog.pg_advisory_xact_lock(72103429);
 if (public.kishin_model_budget_status()->>'remaining')::int <= 2*public.kishin_outstanding_credits(null) then return false; end if;
 insert into public.kishin_model_attempts default values;
 return true;
end $$;

-- Attribute only the reservation to a pack, never store prompts or card data.
alter table public.kishin_model_attempts add column pack_id uuid;
create index kishin_pack_attempts on public.kishin_model_attempts(pack_id,attempted_at) where pack_id is not null;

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
   select 2*credits from public.kishin_live_checkout_orders where status='pending' and unpaid_terminal_status is null
 ) reservations;
 if (public.kishin_model_budget_status()->>'remaining')::int <= protected then return false; end if;
 insert into public.kishin_model_attempts(pack_id) values(pack);
 return true;
end $$;

-- A definite provider rejection can arrive before Square assigns a payment ID.
-- Preserve attempted intents. Unknown outcomes must remain pending.
alter table public.kishin_live_checkout_orders
 drop constraint kishin_unpaid_terminal_consistent,
 add constraint kishin_unpaid_terminal_consistent check (
  (unpaid_terminal_status is null and unpaid_terminal_verified_at is null)
  or (unpaid_terminal_status is not null and unpaid_terminal_verified_at is not null
   and status='pending' and capture_id is null and (
    (provider_order_id is not null and ((provider='square' and unpaid_terminal_status in ('square_failed','square_canceled'))
     or (provider='paypal' and unpaid_terminal_status='paypal_voided')))
    or (provider='square' and unpaid_terminal_status='square_declined' and provider_order_id is null and provider_create_started_at is not null)
   ))
 );
create function public.kishin_square_declined(p_user uuid,p_request uuid)
returns boolean language plpgsql security invoker set search_path='' as $$
begin
 update public.kishin_live_checkout_orders set unpaid_terminal_status='square_declined',unpaid_terminal_verified_at=now()
 where id=p_request and user_id=p_user and provider='square' and status='pending' and provider_order_id is null
 and provider_create_started_at is not null and capture_id is null and unpaid_terminal_status is null;
 return found;
end $$;
revoke execute on function public.kishin_square_declined(uuid,uuid) from public,anon,authenticated;
grant execute on function public.kishin_square_declined(uuid,uuid) to service_role;
