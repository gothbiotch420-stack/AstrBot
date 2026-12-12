alter table public.kishin_live_checkout_orders alter column provider_order_id drop not null;
alter table public.kishin_live_checkout_orders add constraint kishin_live_verified_provider_id check(status='pending' or provider_order_id is not null);
create function public.kishin_live_reserve_order(p_user uuid,p_request uuid,p_credits integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; cents integer;
begin
 cents:=case p_credits when 25 then 499 when 75 then 999 when 200 then 1999 when 500 then 3999 else null end;
 if p_user is null or p_request is null or cents is null then raise exception 'Invalid order'; end if;
 insert into public.kishin_live_checkout_orders(id,user_id,provider,provider_order_id,amount_cents,credits)
 values(p_request,p_user,'paypal',null,cents,p_credits) on conflict(id) do nothing;
 select * into o from public.kishin_live_checkout_orders where id=p_request;
 if o.user_id<>p_user or o.credits<>p_credits then raise exception 'Order mismatch'; end if;
 return to_jsonb(o);
end $$;
create function public.kishin_live_bind_order(p_user uuid,p_request uuid,p_provider_order text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if not found or o.user_id<>p_user or p_provider_order is null or length(p_provider_order) not between 1 and 128 then raise exception 'Order mismatch'; end if;
 if o.provider_order_id is not null and o.provider_order_id<>p_provider_order then raise exception 'Order mismatch'; end if;
 update public.kishin_live_checkout_orders set provider_order_id=p_provider_order where id=p_request returning * into o;
 return to_jsonb(o);
end $$;
revoke execute on function public.kishin_live_reserve_order(uuid,uuid,integer),public.kishin_live_bind_order(uuid,uuid,text) from public,anon,authenticated;
grant execute on function public.kishin_live_reserve_order(uuid,uuid,integer),public.kishin_live_bind_order(uuid,uuid,text) to service_role;
create or replace function public.kishin_live_settle(p_order uuid,p_provider_order text,p_capture text,p_cents integer,p_credits integer)
returns integer language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; b integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.provider_order_id is null or o.provider_order_id is distinct from p_provider_order or o.amount_cents is distinct from p_cents or o.credits is distinct from p_credits or p_capture is null or length(p_capture) not between 1 and 128 then
   raise exception 'Capture mismatch';
 end if;
 if o.status='refunded' then raise exception 'Order refunded'; end if;
 if o.status='verified' then
   if o.capture_id<>p_capture then raise exception 'Capture mismatch'; end if;
 else
   update public.kishin_live_checkout_orders set status='verified',capture_id=p_capture where id=p_order;
   insert into public.kishin_live_credit_balances(user_id,balance) values(o.user_id,o.credits)
   on conflict(user_id) do update set balance=public.kishin_live_credit_balances.balance+excluded.balance;
   insert into public.kishin_live_credit_events(order_id,user_id,kind,delta) values(p_order,o.user_id,'purchase',o.credits);
 end if;
 select balance into b from public.kishin_live_credit_balances where user_id=o.user_id;
 return b;
end $$;
revoke execute on function public.kishin_live_settle(uuid,text,text,integer,integer) from public,anon,authenticated;
grant execute on function public.kishin_live_settle(uuid,text,text,integer,integer) to service_role;