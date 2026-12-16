-- Candidate only. Record independently verified unpaid terminal evidence.
-- Keep the original order and attempt marker for audit and replay protection.
alter table public.kishin_live_checkout_orders
 add column unpaid_terminal_status text,
 add column unpaid_terminal_verified_at timestamptz,
 add constraint kishin_unpaid_terminal_consistent check (
  (unpaid_terminal_status is null and unpaid_terminal_verified_at is null)
  or (unpaid_terminal_status is not null and unpaid_terminal_verified_at is not null
   and status='pending' and capture_id is null and provider_order_id is not null
   and ((provider='square' and unpaid_terminal_status in ('square_failed','square_canceled'))
    or (provider='paypal' and unpaid_terminal_status='paypal_voided')))
 );
create function public.kishin_close_unpaid_order(p_order uuid,p_provider_order text,p_terminal text) returns jsonb
language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or p_provider_order is null or o.provider_order_id is distinct from p_provider_order
 or o.status<>'pending' or o.capture_id is not null
 or o.policy_version is distinct from '2026-12-11-final-sale' or o.policy_accepted_at is null
 or p_terminal is null or not ((o.provider='square' and p_terminal in ('square_failed','square_canceled'))
 or (o.provider='paypal' and p_terminal='paypal_voided')) then raise exception 'Unpaid terminal evidence mismatch'; end if;
 if o.unpaid_terminal_status is not null and o.unpaid_terminal_status<>p_terminal then raise exception 'Unpaid terminal evidence mismatch'; end if;
 if o.unpaid_terminal_status is null then
  update public.kishin_live_checkout_orders set unpaid_terminal_status=p_terminal,unpaid_terminal_verified_at=now() where id=p_order;
 end if;
 return jsonb_build_object('order',p_order,'closed_unpaid',true);
end $$;
revoke execute on function public.kishin_close_unpaid_order(uuid,text,text) from public,anon,authenticated;
grant execute on function public.kishin_close_unpaid_order(uuid,text,text) to service_role;

CREATE OR REPLACE FUNCTION public.kishin_finish_account_closure(p_request uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r public.kishin_privacy_requests;
begin
 if pg_catalog.current_setting('transaction_isolation')<>'read committed' then raise exception 'Closure guards require READ COMMITTED'; end if;
 select * into r from public.kishin_privacy_requests where id=p_request for update;
 if not found or r.status<>'pending' or r.processing_started_at is null then raise exception 'Prepared deletion request required'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(r.user_id::text,771903));
 if not exists(select 1 from auth.users where id=r.user_id and deleted_at is not null) then raise exception 'Auth soft deletion not confirmed'; end if;
 if exists(select 1 from public.kishin_live_checkout_orders where user_id=r.user_id and status='pending' and unpaid_terminal_status is null) or exists(select 1 from public.kishin_live_credit_balances where user_id=r.user_id and balance>0) then raise exception 'Outstanding paid credits or payments'; end if;
 delete from public.conversations where user_id=r.user_id;
 delete from public.customer_memories where user_id=r.user_id;
 delete from public.customer_profiles where user_id=r.user_id;
 update public.kishin_privacy_requests set status='completed',completed_at=now() where id=p_request;
 return jsonb_build_object('status','completed','id',p_request);
end $function$
;
CREATE OR REPLACE FUNCTION public.kishin_prepare_account_closure(p_request uuid)
 RETURNS uuid
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r public.kishin_privacy_requests;
begin
 if pg_catalog.current_setting('transaction_isolation')<>'read committed' then raise exception 'Closure guards require READ COMMITTED'; end if;
 select * into r from public.kishin_privacy_requests where id=p_request for update;
 if not found or r.status<>'pending' then raise exception 'Pending deletion request required'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(r.user_id::text,771903));
 if exists(select 1 from public.kishin_live_checkout_orders where user_id=r.user_id and status='pending' and unpaid_terminal_status is null) or exists(select 1 from public.kishin_live_credit_balances where user_id=r.user_id and balance>0) then raise exception 'Resolve outstanding paid credits or payments before closure'; end if;
 update public.kishin_privacy_requests set processing_started_at=coalesce(processing_started_at,now()) where id=p_request;
 return r.user_id;
end $function$
;
revoke execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) from public,anon,authenticated;
grant execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) to service_role;
