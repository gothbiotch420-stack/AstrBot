-- Candidate only. Serialize closure preparation with new customer-owned rows.
-- Trigger is invoker-only. Customer access uses the existing private RLS helper;
-- service_role may read closure metadata but no new browser privileges are added.
create function kishin_private.guard_customer_insert() returns trigger
language plpgsql volatile security invoker set search_path='' as $$
begin
 if pg_catalog.current_setting('transaction_isolation')<>'read committed' then raise exception 'Closure guards require READ COMMITTED'; end if;
 if new.user_id is null then raise exception 'Customer identity required'; end if;
 if current_user='authenticated' and auth.uid() is distinct from new.user_id then
  raise exception 'Customer identity mismatch' using errcode='42501';
 end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(new.user_id::text,771903));
 -- This is a new SQL statement after the lock, so a closure that just committed
 -- is visible at READ COMMITTED rather than relying on a pre-lock check.
 if current_user='authenticated' then
  if not kishin_private.customer_open() then
   raise exception 'Account closure in progress or completed' using errcode='42501';
  end if;
 elsif exists(select 1 from public.kishin_privacy_requests where user_id=new.user_id and (processing_started_at is not null or status='completed')) then
  raise exception 'Account closure in progress or completed';
 end if;
 return new;
end $$;
revoke execute on function kishin_private.guard_customer_insert() from public,anon;
grant usage on schema kishin_private to service_role;
grant execute on function kishin_private.guard_customer_insert() to authenticated,service_role;
create trigger kishin_customer_insert_guard before insert on public.kishin_live_checkout_orders for each row execute function kishin_private.guard_customer_insert();
create trigger kishin_customer_insert_guard before insert on public.conversations for each row execute function kishin_private.guard_customer_insert();
create trigger kishin_customer_insert_guard before insert on public.chat_messages for each row execute function kishin_private.guard_customer_insert();
create trigger kishin_customer_insert_guard before insert on public.customer_memories for each row execute function kishin_private.guard_customer_insert();
create trigger kishin_customer_insert_guard before insert on public.customer_profiles for each row execute function kishin_private.guard_customer_insert();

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
 if exists(select 1 from public.kishin_live_checkout_orders where user_id=r.user_id and status='pending') or exists(select 1 from public.kishin_live_credit_balances where user_id=r.user_id and balance>0) then raise exception 'Outstanding paid credits or payments'; end if;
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
 if exists(select 1 from public.kishin_live_checkout_orders where user_id=r.user_id and status='pending') or exists(select 1 from public.kishin_live_credit_balances where user_id=r.user_id and balance>0) then raise exception 'Resolve outstanding paid credits or payments before closure'; end if;
 update public.kishin_privacy_requests set processing_started_at=coalesce(processing_started_at,now()) where id=p_request;
 return r.user_id;
end $function$
;
revoke execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) from public,anon,authenticated;
grant execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) to service_role;
