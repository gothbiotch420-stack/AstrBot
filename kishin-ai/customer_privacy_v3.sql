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