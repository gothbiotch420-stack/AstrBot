create table public.kishin_live_refunds (
 id uuid primary key default gen_random_uuid(),
 order_id uuid not null unique references public.kishin_live_checkout_orders(id),
 provider_refund_id text not null unique check(length(provider_refund_id) between 1 and 128),
 amount_cents integer not null check(amount_cents>0),
 credits_revoked integer not null check(credits_revoked>=0),
 credit_shortfall integer not null check(credit_shortfall>=0),
 created_at timestamptz not null default now()
);
alter table public.kishin_live_refunds enable row level security;
revoke all on public.kishin_live_refunds from public,anon,authenticated;
grant select,insert on public.kishin_live_refunds to service_role;
-- Reconcile a provider-verified FULL refund, never initiate or transmit money.
create function public.kishin_live_record_refund(p_order uuid,p_capture text,p_refund text,p_cents integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; r public.kishin_live_refunds; b integer; revoked integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.status not in ('verified','refunded') or o.capture_id<>p_capture or o.amount_cents<>p_cents or p_refund is null or length(p_refund) not between 1 and 128 then raise exception 'Refund mismatch'; end if;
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
end $$;
revoke execute on function public.kishin_live_record_refund(uuid,text,text,integer) from public,anon,authenticated;
grant execute on function public.kishin_live_record_refund(uuid,text,text,integer) to service_role;