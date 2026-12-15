-- Candidate only. Apply after reviewing against the existing production schema.
-- This extends the live ledger without changing balances or enabling checkout.
alter table public.kishin_live_checkout_orders
 add column if not exists policy_version text,
 add column if not exists policy_accepted_at timestamptz,
 add column if not exists provider_location_id text,
 add column if not exists provider_merchant_id text;
alter table public.kishin_live_checkout_orders drop constraint kishin_live_checkout_orders_provider_check;
alter table public.kishin_live_checkout_orders add constraint kishin_live_checkout_orders_provider_check check(provider in ('paypal','square'));
alter table public.kishin_live_checkout_orders add constraint kishin_square_merchant_binding check(provider<>'square' or (provider_location_id is not null and provider_merchant_id is not null));

create function public.kishin_square_reserve_order(p_user uuid,p_request uuid,p_credits integer,p_policy text,p_location text,p_merchant text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; cents integer;
begin
 cents:=case p_credits when 25 then 499 when 75 then 999 when 200 then 1999 when 500 then 3999 else null end;
 if p_user is null or p_request is null or cents is null then raise exception 'Invalid order'; end if;
 if p_policy is distinct from '2026-12-11-final-sale' then raise exception 'Policy acknowledgment required'; end if;
 if p_location is null or p_merchant is null or p_location !~ '^[A-Za-z0-9_-]{1,128}$' or p_merchant !~ '^[A-Za-z0-9_-]{1,128}$' then raise exception 'Invalid merchant binding'; end if;
 if exists(select 1 from public.kishin_privacy_requests where user_id=p_user and (processing_started_at is not null or status='completed')) then raise exception 'Account closure in progress or completed'; end if;
 insert into public.kishin_live_checkout_orders(id,user_id,provider,provider_order_id,amount_cents,credits,policy_version,policy_accepted_at,provider_location_id,provider_merchant_id)
 values(p_request,p_user,'square',null,cents,p_credits,p_policy,now(),p_location,p_merchant) on conflict(id) do nothing;
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if o.user_id is distinct from p_user or o.provider<>'square' or o.credits<>p_credits or o.amount_cents<>cents or o.status not in ('pending','verified') or o.provider_location_id is distinct from p_location or o.provider_merchant_id is distinct from p_merchant or o.policy_version is distinct from p_policy or o.policy_accepted_at is null then raise exception 'Order mismatch'; end if;
 return to_jsonb(o);
end $$;
revoke execute on function public.kishin_square_reserve_order(uuid,uuid,integer,text,text,text) from public,anon,authenticated;
grant execute on function public.kishin_square_reserve_order(uuid,uuid,integer,text,text,text) to service_role;

-- Square identifiers can exceed the original PayPal-oriented 128-character bound.
alter table public.kishin_live_checkout_orders drop constraint kishin_live_checkout_orders_provider_order_id_check;
alter table public.kishin_live_checkout_orders add constraint kishin_live_checkout_orders_provider_order_id_check check(length(provider_order_id) between 1 and 255);
alter table public.kishin_live_refunds drop constraint kishin_live_refunds_provider_refund_id_check;
alter table public.kishin_live_refunds add constraint kishin_live_refunds_provider_refund_id_check check(length(provider_refund_id) between 1 and 255);
CREATE OR REPLACE FUNCTION public.kishin_live_bind_order(p_user uuid, p_request uuid, p_provider_order text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare o public.kishin_live_checkout_orders;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if not found or o.user_id<>p_user or p_provider_order is null or length(p_provider_order) not between 1 and 255 then raise exception 'Order mismatch'; end if;
 if o.provider_order_id is not null and o.provider_order_id<>p_provider_order then raise exception 'Order mismatch'; end if;
 update public.kishin_live_checkout_orders set provider_order_id=p_provider_order where id=p_request returning * into o;
 return to_jsonb(o);
end $function$
;
CREATE OR REPLACE FUNCTION public.kishin_live_record_refund(p_order uuid, p_capture text, p_refund text, p_cents integer)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare o public.kishin_live_checkout_orders; r public.kishin_live_refunds; b integer; revoked integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.status not in ('verified','refunded') or o.capture_id<>p_capture or o.amount_cents<>p_cents or p_refund is null or length(p_refund) not between 1 and 255 then raise exception 'Refund mismatch'; end if;
 select * into r from public.kishin_live_refunds where order_id=p_order;
 if found then
  if r.provider_refund_id<>p_refund then raise exception 'Refund mismatch'; end if;
  return to_jsonb(r);
 end if;
 select balance into b from public.kishin_live_credit_balances where user_id=o.user_id for update;
 if not found then raise exception 'Balance unavailable'; end if;
 revoked:=least(b,o.credits);
 update public.kishin_live_credit_balances set balance=b-revoked where user_id=o.user_id;
 if revoked>0 then insert into public.kishin_live_credit_events(order_id,user_id,kind,delta) values(p_order,o.user_id,'refund',-revoked); end if;
 insert into public.kishin_live_refunds(order_id,provider_refund_id,amount_cents,credits_revoked,credit_shortfall) values(p_order,p_refund,p_cents,revoked,o.credits-revoked) returning * into r;
 update public.kishin_live_checkout_orders set status='refunded' where id=p_order;
 return to_jsonb(r);
end $function$
;
CREATE OR REPLACE FUNCTION public.kishin_live_settle(p_order uuid, p_provider_order text, p_capture text, p_cents integer, p_credits integer)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare o public.kishin_live_checkout_orders; b integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.provider_order_id is null or o.provider_order_id is distinct from p_provider_order or o.amount_cents is distinct from p_cents or o.credits is distinct from p_credits or p_capture is null or length(p_capture) not between 1 and 255 then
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
end $function$
;

-- Do not permit PayPal to reuse an intent reserved for a different provider.
create or replace function public.kishin_live_reserve_order(p_user uuid,p_request uuid,p_credits integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; cents integer;
begin
 cents:=case p_credits when 25 then 499 when 75 then 999 when 200 then 1999 when 500 then 3999 else null end;
 if p_user is null or p_request is null or cents is null then raise exception 'Invalid order'; end if;
 insert into public.kishin_live_checkout_orders(id,user_id,provider,provider_order_id,amount_cents,credits)
 values(p_request,p_user,'paypal',null,cents,p_credits) on conflict(id) do nothing;
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if o.user_id is distinct from p_user or o.provider<>'paypal' or o.credits<>p_credits or o.amount_cents<>cents then raise exception 'Order mismatch'; end if;
 return to_jsonb(o);
end $$;

-- Reconcile a verified full refund atomically, including a refund received before
-- the completion webhook. Never expose temporarily spendable refunded credits.
create function public.kishin_square_reconcile_refund(p_order uuid,p_payment text,p_refund text,p_cents integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.provider<>'square' or o.policy_version is distinct from '2026-12-11-final-sale' or o.policy_accepted_at is null or o.amount_cents is distinct from p_cents or p_payment is null or length(p_payment) not between 1 and 255 or (o.provider_order_id is not null and o.provider_order_id<>p_payment) then raise exception 'Refund mismatch'; end if;
 if o.status='pending' then
  if o.provider_order_id is null then update public.kishin_live_checkout_orders set provider_order_id=p_payment where id=p_order; end if;
  perform public.kishin_live_settle(p_order,p_payment,p_payment,p_cents,o.credits);
 end if;
 return public.kishin_live_record_refund(p_order,p_payment,p_refund,p_cents);
end $$;
revoke execute on function public.kishin_square_reconcile_refund(uuid,text,text,integer) from public,anon,authenticated;
grant execute on function public.kishin_square_reconcile_refund(uuid,text,text,integer) to service_role;
