-- Candidate only. Record provider-completed refunds; never send money.
create table public.kishin_paypal_refund_receipts (
 provider_refund_id text primary key check(length(provider_refund_id) between 1 and 255),
 order_id uuid not null references public.kishin_live_checkout_orders(id),
 capture_id text not null check(length(capture_id) between 1 and 255),
 amount_cents integer not null check(amount_cents>0),
 credits_revoked integer not null check(credits_revoked>=0),
 credit_shortfall integer not null check(credit_shortfall>=0),
 created_at timestamptz not null default now()
);
create index kishin_paypal_refund_order on public.kishin_paypal_refund_receipts(order_id);
alter table public.kishin_paypal_refund_receipts enable row level security;
revoke all on public.kishin_paypal_refund_receipts from public,anon,authenticated;
grant select,insert on public.kishin_paypal_refund_receipts to service_role;
-- Preserve any full PayPal refunds recorded by the preceding candidate.
insert into public.kishin_paypal_refund_receipts
 (provider_refund_id,order_id,capture_id,amount_cents,credits_revoked,credit_shortfall,created_at)
select r.provider_refund_id,r.order_id,o.capture_id,r.amount_cents,r.credits_revoked,r.credit_shortfall,r.created_at
from public.kishin_live_refunds r join public.kishin_live_checkout_orders o on o.id=r.order_id
where o.provider='paypal';
grant update(amount_cents,credits_revoked,credit_shortfall,provider_refund_id) on public.kishin_live_refunds to service_role;
grant update(delta) on public.kishin_live_credit_events to service_role;

create or replace function public.kishin_paypal_reconcile_refund(p_order uuid,p_provider_order text,p_capture text,p_refund text,p_cents integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare
 o public.kishin_live_checkout_orders;
 receipt public.kishin_paypal_refund_receipts;
 aggregate_refund public.kishin_live_refunds;
 previous_cents integer; previous_credits integer; total_cents integer;
 target_credits integer; credit_delta integer; b integer; revoked integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.provider<>'paypal' or o.policy_version is distinct from '2026-12-11-final-sale'
 or o.policy_accepted_at is null or o.status not in ('pending','verified','refunded')
 or p_capture is null or p_capture !~ '^[A-Za-z0-9_-]{1,255}$'
 or p_refund is null or p_refund !~ '^[A-Za-z0-9_-]{1,255}$'
 or p_cents is null or p_cents<=0 or p_cents>o.amount_cents
 or p_provider_order is null or p_provider_order !~ '^[A-Z0-9]{1,36}$'
 or o.provider_order_id is distinct from p_provider_order then
  raise exception 'Refund mismatch';
 end if;
 select * into receipt from public.kishin_paypal_refund_receipts where provider_refund_id=p_refund;
 if found then
  if receipt.order_id<>p_order or receipt.capture_id<>p_capture or receipt.amount_cents<>p_cents then raise exception 'Refund mismatch'; end if;
  return to_jsonb(receipt)||jsonb_build_object('live_balance',(select balance from public.kishin_live_credit_balances where user_id=o.user_id));
 end if;
 select coalesce(sum(amount_cents),0),coalesce(sum(credits_revoked+credit_shortfall),0)
 into previous_cents,previous_credits from public.kishin_paypal_refund_receipts where order_id=p_order;
 select * into aggregate_refund from public.kishin_live_refunds where order_id=p_order;
 if coalesce(aggregate_refund.amount_cents,0)<>previous_cents then raise exception 'Refund ledger requires review'; end if;
 total_cents:=previous_cents+p_cents;
 if total_cents>o.amount_cents or o.status='refunded' then raise exception 'Refund total exceeds order'; end if;
 -- Round the cumulative proportional revocation down in the customer's favor.
 -- A completed full refund still revokes exactly the package's full credit count.
 target_credits:=floor(o.credits::numeric*total_cents/o.amount_cents)::integer;
 credit_delta:=target_credits-previous_credits;
 if credit_delta<0 then raise exception 'Refund credit mismatch'; end if;
 if o.status='pending' then
  perform public.kishin_live_settle(p_order,p_provider_order,p_capture,o.amount_cents,o.credits);
 elsif o.capture_id is distinct from p_capture then raise exception 'Refund capture mismatch'; end if;
 select balance into b from public.kishin_live_credit_balances where user_id=o.user_id for update;
 if not found then raise exception 'Balance unavailable'; end if;
 revoked:=least(b,credit_delta);
 update public.kishin_live_credit_balances set balance=b-revoked where user_id=o.user_id;
 if revoked>0 then
  insert into public.kishin_live_credit_events(order_id,user_id,kind,delta) values(p_order,o.user_id,'refund',-revoked)
  on conflict(order_id,kind) do update set delta=public.kishin_live_credit_events.delta+excluded.delta;
 end if;
 insert into public.kishin_paypal_refund_receipts(provider_refund_id,order_id,capture_id,amount_cents,credits_revoked,credit_shortfall)
 values(p_refund,p_order,p_capture,p_cents,revoked,credit_delta-revoked) returning * into receipt;
 insert into public.kishin_live_refunds(order_id,provider_refund_id,amount_cents,credits_revoked,credit_shortfall)
 values(p_order,p_refund,p_cents,revoked,credit_delta-revoked)
 on conflict(order_id) do update set
  provider_refund_id=excluded.provider_refund_id,
  amount_cents=public.kishin_live_refunds.amount_cents+excluded.amount_cents,
  credits_revoked=public.kishin_live_refunds.credits_revoked+excluded.credits_revoked,
  credit_shortfall=public.kishin_live_refunds.credit_shortfall+excluded.credit_shortfall;
 update public.kishin_live_checkout_orders set status=case when total_cents=o.amount_cents then 'refunded' else 'verified' end where id=p_order;
 return to_jsonb(receipt)||jsonb_build_object('live_balance',b-revoked);
end $$;
revoke execute on function public.kishin_paypal_reconcile_refund(uuid,text,text,text,integer) from public,anon,authenticated;
grant execute on function public.kishin_paypal_reconcile_refund(uuid,text,text,text,integer) to service_role;

-- Hold the order lock across the whole verified snapshot. Refunded credits are
-- never briefly available between individual receipts in a multi-refund batch.
create function public.kishin_paypal_reconcile_refunds(p_order uuid,p_provider_order text,p_capture text,p_refunds jsonb)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare item jsonb; uid uuid;
begin
 if p_refunds is null or jsonb_typeof(p_refunds)<>'array'
 or jsonb_array_length(p_refunds) not between 1 and 100 then raise exception 'Invalid refund batch'; end if;
 select user_id into uid from public.kishin_live_checkout_orders where id=p_order for update;
 if not found then raise exception 'Order not found'; end if;
 if (select count(distinct value->>'refund_id') from jsonb_array_elements(p_refunds))<>jsonb_array_length(p_refunds) then raise exception 'Duplicate refund identifier'; end if;
 for item in select value from jsonb_array_elements(p_refunds) loop
  if jsonb_typeof(item->'refund_id') is distinct from 'string'
  or jsonb_typeof(item->'amount_cents') is distinct from 'number'
  or (item->>'amount_cents') !~ '^[0-9]+$' then raise exception 'Invalid refund receipt'; end if;
  perform public.kishin_paypal_reconcile_refund(p_order,p_provider_order,p_capture,item->>'refund_id',(item->>'amount_cents')::integer);
 end loop;
 return jsonb_build_object('live_balance',(select balance from public.kishin_live_credit_balances where user_id=uid),'refund_reconciled',true,
  'credits_revoked',(select credits_revoked from public.kishin_live_refunds where order_id=p_order),
  'credit_shortfall',(select credit_shortfall from public.kishin_live_refunds where order_id=p_order));
end $$;
revoke execute on function public.kishin_paypal_reconcile_refunds(uuid,text,text,jsonb) from public,anon,authenticated;
grant execute on function public.kishin_paypal_reconcile_refunds(uuid,text,text,jsonb) to service_role;

-- Include each provider refund receipt in the authenticated account export.
create or replace function public.kishin_export_customer(p_user uuid) returns jsonb
language sql stable security invoker set search_path='' as $$
 select jsonb_build_object(
 'format','KISHIN AI customer export v1','exported_at',now(),
 'profile',(select to_jsonb(p) from public.customer_profiles p where p.user_id=p_user),
 'conversations',coalesce((select jsonb_agg(to_jsonb(c) order by c.created_at) from public.conversations c where c.user_id=p_user),'[]'::jsonb),
 'messages',coalesce((select jsonb_agg(to_jsonb(m) order by m.created_at) from public.chat_messages m where m.user_id=p_user),'[]'::jsonb),
 'memories',coalesce((select jsonb_agg(to_jsonb(m) order by m.created_at) from public.customer_memories m where m.user_id=p_user),'[]'::jsonb),
 'preview_balance',(select to_jsonb(b) from public.credit_balances b where b.user_id=p_user),
 'preview_ledger',coalesce((select jsonb_agg(to_jsonb(l) order by l.created_at) from public.credit_ledger l where l.user_id=p_user),'[]'::jsonb),
 'sandbox_orders',coalesce((select jsonb_agg(to_jsonb(o) order by o.created_at) from public.sandbox_checkout_orders o where o.user_id=p_user),'[]'::jsonb),
 'payment_orders',coalesce((select jsonb_agg(to_jsonb(o) order by o.created_at) from public.payment_orders o where o.user_id=p_user),'[]'::jsonb),
 'square_refund_receipts',coalesce((select jsonb_agg(to_jsonb(r) order by r.created_at) from public.kishin_square_refund_receipts r join public.kishin_live_checkout_orders o on o.id=r.order_id where o.user_id=p_user),'[]'::jsonb),
 'paypal_refund_receipts',coalesce((select jsonb_agg(to_jsonb(r) order by r.created_at) from public.kishin_paypal_refund_receipts r join public.kishin_live_checkout_orders o on o.id=r.order_id where o.user_id=p_user),'[]'::jsonb),
 'live_refunds',coalesce((select jsonb_agg(to_jsonb(r) order by r.created_at) from public.kishin_live_refunds r join public.kishin_live_checkout_orders o on o.id=r.order_id where o.user_id=p_user),'[]'::jsonb),
 'live_orders',coalesce((select jsonb_agg(to_jsonb(o) order by o.created_at) from public.kishin_live_checkout_orders o where o.user_id=p_user),'[]'::jsonb),
 'live_balance',(select to_jsonb(b) from public.kishin_live_credit_balances b where b.user_id=p_user),
 'live_chat_spends',coalesce((select jsonb_agg(to_jsonb(x) order by x.created_at) from public.kishin_live_chat_spends x where x.user_id=p_user),'[]'::jsonb),
 'live_events',coalesce((select jsonb_agg(to_jsonb(l) order by l.created_at) from public.kishin_live_credit_events l where l.user_id=p_user),'[]'::jsonb),
 'deletion_requests',coalesce((select jsonb_agg(to_jsonb(r) order by r.created_at) from public.kishin_privacy_requests r where r.user_id=p_user),'[]'::jsonb)
 );
$$;
revoke execute on function public.kishin_export_customer(uuid) from public,anon,authenticated;
grant execute on function public.kishin_export_customer(uuid) to service_role;
