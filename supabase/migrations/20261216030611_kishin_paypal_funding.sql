-- Candidate only. Persist policy, seller and funding choice before API creation.
alter table public.kishin_live_checkout_orders add column paypal_funding_source text
 check(paypal_funding_source in ('paypal','venmo'));
create function public.kishin_paypal_reserve_order(p_user uuid,p_request uuid,p_credits integer,p_policy text,p_merchant text,p_funding text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; cents integer;
begin
 cents:=case p_credits when 25 then 499 when 75 then 999 when 200 then 1999 when 500 then 3999 else null end;
 if p_user is null or p_request is null or cents is null then raise exception 'Invalid order'; end if;
 if p_policy is distinct from '2026-12-11-final-sale' then raise exception 'Policy acknowledgment required'; end if;
 if p_merchant is null or p_merchant !~ '^[A-Za-z0-9]{1,128}$' or p_funding is null or p_funding not in ('paypal','venmo') then raise exception 'Invalid merchant or funding choice'; end if;
 if exists(select 1 from public.kishin_privacy_requests where user_id=p_user and (processing_started_at is not null or status='completed')) then raise exception 'Account closure in progress or completed'; end if;
 insert into public.kishin_live_checkout_orders(id,user_id,provider,provider_order_id,amount_cents,credits,policy_version,policy_accepted_at,provider_merchant_id,paypal_funding_source)
 values(p_request,p_user,'paypal',null,cents,p_credits,p_policy,now(),p_merchant,p_funding) on conflict(id) do nothing;
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if o.user_id is distinct from p_user or o.provider<>'paypal' or o.credits<>p_credits or o.amount_cents<>cents or o.status<>'pending'
 or o.policy_version is distinct from p_policy or o.policy_accepted_at is null
 or o.provider_merchant_id is distinct from p_merchant or o.paypal_funding_source is distinct from p_funding then raise exception 'Order mismatch'; end if;
 return to_jsonb(o);
end $$;
revoke execute on function public.kishin_paypal_reserve_order(uuid,uuid,integer,text,text,text) from public,anon,authenticated;
grant execute on function public.kishin_paypal_reserve_order(uuid,uuid,integer,text,text,text) to service_role;
