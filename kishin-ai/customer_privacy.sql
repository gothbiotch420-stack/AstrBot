create table public.kishin_privacy_requests (
 id uuid primary key default gen_random_uuid(),
 user_id uuid not null references auth.users(id) on delete cascade,
 status text not null default 'pending' check(status in ('pending','completed','cancelled')),
 created_at timestamptz not null default now()
);
create unique index kishin_privacy_one_pending on public.kishin_privacy_requests(user_id) where status='pending';
alter table public.kishin_privacy_requests enable row level security;
revoke all on public.kishin_privacy_requests from public,anon,authenticated;
grant select,insert,update on public.kishin_privacy_requests to service_role;
create function public.kishin_request_deletion(p_user uuid) returns jsonb
language plpgsql security invoker set search_path='' as $$
declare r public.kishin_privacy_requests;
begin
 insert into public.kishin_privacy_requests(user_id) values(p_user) on conflict(user_id) where status='pending' do nothing;
 select * into r from public.kishin_privacy_requests where user_id=p_user and status='pending';
 return jsonb_build_object('id',r.id,'status',r.status,'created_at',r.created_at);
end $$;
revoke execute on function public.kishin_request_deletion(uuid) from public,anon,authenticated;
grant execute on function public.kishin_request_deletion(uuid) to service_role;
create function public.kishin_export_customer(p_user uuid) returns jsonb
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
 'live_orders',coalesce((select jsonb_agg(to_jsonb(o) order by o.created_at) from public.kishin_live_checkout_orders o where o.user_id=p_user),'[]'::jsonb),
 'live_balance',(select to_jsonb(b) from public.kishin_live_credit_balances b where b.user_id=p_user),
 'live_events',coalesce((select jsonb_agg(to_jsonb(l) order by l.created_at) from public.kishin_live_credit_events l where l.user_id=p_user),'[]'::jsonb),
 'deletion_requests',coalesce((select jsonb_agg(to_jsonb(r) order by r.created_at) from public.kishin_privacy_requests r where r.user_id=p_user),'[]'::jsonb)
 );
$$;
revoke execute on function public.kishin_export_customer(uuid) from public,anon,authenticated;
grant execute on function public.kishin_export_customer(uuid) to service_role;