-- Candidate only. One provider creation attempt per stored PayPal intent.
alter table public.kishin_live_checkout_orders add column provider_create_started_at timestamptz;
-- Previous pending intents may already have reached the provider. Do not turn
-- an unknown historical outcome into permission to create another order.
update public.kishin_live_checkout_orders set provider_create_started_at=created_at where provider='paypal';
create function public.kishin_paypal_claim_creation(p_user uuid,p_request uuid) returns boolean
language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if not found or o.user_id is distinct from p_user or o.provider<>'paypal'
 or o.status<>'pending' or o.policy_version is distinct from '2026-12-11-final-sale'
 or o.policy_accepted_at is null or o.provider_merchant_id is null
 or o.paypal_funding_source is null then raise exception 'Order is not eligible for creation'; end if;
 if exists(select 1 from public.kishin_privacy_requests where user_id=p_user and (processing_started_at is not null or status='completed')) then raise exception 'Account closure in progress or completed'; end if;
 if o.provider_order_id is not null or o.provider_create_started_at is not null then return false; end if;
 update public.kishin_live_checkout_orders set provider_create_started_at=now() where id=p_request;
 return true;
end $$;
revoke execute on function public.kishin_paypal_claim_creation(uuid,uuid) from public,anon,authenticated;
grant execute on function public.kishin_paypal_claim_creation(uuid,uuid) to service_role;
