-- Existing closure routines captured as schema-only fixtures, not a migration.
-- auth.users is a minimal local stand-in for Supabase Auth.
alter table auth.users add column deleted_at timestamptz;
grant select on auth.users to service_role;
alter table public.kishin_privacy_requests add column processing_started_at timestamptz, add column completed_at timestamptz;
create schema kishin_private;
CREATE OR REPLACE FUNCTION public.kishin_finish_account_closure(p_request uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r public.kishin_privacy_requests;
begin
 select * into r from public.kishin_privacy_requests where id=p_request for update;
 if not found or r.status<>'pending' or r.processing_started_at is null then raise exception 'Prepared deletion request required'; end if;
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
 select * into r from public.kishin_privacy_requests where id=p_request for update;
 if not found or r.status<>'pending' then raise exception 'Pending deletion request required'; end if;
 if exists(select 1 from public.kishin_live_checkout_orders where user_id=r.user_id and status='pending') or exists(select 1 from public.kishin_live_credit_balances where user_id=r.user_id and balance>0) then raise exception 'Resolve outstanding paid credits or payments before closure'; end if;
 update public.kishin_privacy_requests set processing_started_at=coalesce(processing_started_at,now()) where id=p_request;
 return r.user_id;
end $function$
;
CREATE OR REPLACE FUNCTION kishin_private.customer_open()
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
 select auth.uid() is not null and not exists (select 1 from public.kishin_privacy_requests where user_id=auth.uid() and (processing_started_at is not null or status='completed'))
$function$
;
revoke execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) from public,anon,authenticated;
grant execute on function public.kishin_prepare_account_closure(uuid),public.kishin_finish_account_closure(uuid) to service_role;
revoke all on schema kishin_private from public;
grant usage on schema kishin_private to authenticated;
revoke execute on function kishin_private.customer_open() from public,anon;
grant execute on function kishin_private.customer_open() to authenticated;
create policy account_closure_gate on public.customer_profiles as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
create policy account_closure_gate on public.customer_memories as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
create policy account_closure_gate on public.conversations as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
create policy account_closure_gate on public.chat_messages as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
create policy account_closure_gate on public.credit_balances as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
create policy account_closure_gate on public.credit_ledger as restrictive for all to authenticated using ((select kishin_private.customer_open())) with check ((select kishin_private.customer_open()));
