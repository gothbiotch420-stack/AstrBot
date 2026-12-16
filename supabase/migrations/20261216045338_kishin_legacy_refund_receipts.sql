-- Candidate only. Keep legacy full-refund RPCs compatible with receipt ledgers.
-- Server verifies the completed provider refund before invoking this function.
create or replace function public.kishin_live_record_refund(p_order uuid,p_capture text,p_refund text,p_cents integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; r public.kishin_live_refunds;
 b integer; revoked integer; receipt jsonb;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.status not in ('verified','refunded') or p_capture is null
 or o.capture_id is distinct from p_capture or o.amount_cents is distinct from p_cents
 or p_refund is null or length(p_refund) not between 1 and 255 then raise exception 'Refund mismatch'; end if;
 select * into r from public.kishin_live_refunds where order_id=p_order;
 if found then
  if r.provider_refund_id<>p_refund or r.amount_cents<>p_cents then raise exception 'Refund mismatch'; end if;
 else
  select balance into b from public.kishin_live_credit_balances where user_id=o.user_id for update;
  if not found then raise exception 'Balance unavailable'; end if;
  revoked:=least(b,o.credits);
  update public.kishin_live_credit_balances set balance=b-revoked where user_id=o.user_id;
  if revoked>0 then insert into public.kishin_live_credit_events(order_id,user_id,kind,delta) values(p_order,o.user_id,'refund',-revoked); end if;
  insert into public.kishin_live_refunds(order_id,provider_refund_id,amount_cents,credits_revoked,credit_shortfall)
  values(p_order,p_refund,p_cents,revoked,o.credits-revoked) returning * into r;
  update public.kishin_live_checkout_orders set status='refunded' where id=p_order;
 end if;
 if o.provider='paypal' then
  insert into public.kishin_paypal_refund_receipts(provider_refund_id,order_id,capture_id,amount_cents,credits_revoked,credit_shortfall,created_at)
  values(p_refund,p_order,p_capture,r.amount_cents,r.credits_revoked,r.credit_shortfall,r.created_at) on conflict(provider_refund_id) do nothing;
  select to_jsonb(t) into receipt from public.kishin_paypal_refund_receipts t where provider_refund_id=p_refund;
 elsif o.provider='square' then
  insert into public.kishin_square_refund_receipts(provider_refund_id,order_id,payment_id,amount_cents,credits_revoked,credit_shortfall,created_at)
  values(p_refund,p_order,p_capture,r.amount_cents,r.credits_revoked,r.credit_shortfall,r.created_at) on conflict(provider_refund_id) do nothing;
  select to_jsonb(t) into receipt from public.kishin_square_refund_receipts t where provider_refund_id=p_refund;
 else raise exception 'Refund provider mismatch'; end if;
 if receipt is null or receipt->>'order_id' is distinct from p_order::text
 or coalesce(receipt->>'capture_id',receipt->>'payment_id') is distinct from p_capture
 or (receipt->>'amount_cents')::integer is distinct from r.amount_cents
 or (receipt->>'credits_revoked')::integer is distinct from r.credits_revoked
 or (receipt->>'credit_shortfall')::integer is distinct from r.credit_shortfall then raise exception 'Refund receipt mismatch'; end if;
 return to_jsonb(r);
end $$;
revoke execute on function public.kishin_live_record_refund(uuid,text,text,integer) from public,anon,authenticated;
grant execute on function public.kishin_live_record_refund(uuid,text,text,integer) to service_role;
