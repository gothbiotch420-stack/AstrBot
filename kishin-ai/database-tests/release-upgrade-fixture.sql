-- Synthetic production-shaped starting data. Transaction spans candidate migrations.
begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','release-a@example.invalid'),('22222222-2222-4222-8222-222222222222','release-b@example.invalid');
insert into public.customer_profiles(user_id,memory_enabled) values('11111111-1111-4111-8111-111111111111',true),('22222222-2222-4222-8222-222222222222',false);
insert into public.customer_memories(user_id,content) values('11111111-1111-4111-8111-111111111111','fictional release fixture');
insert into public.conversations(id,user_id,title) values('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','11111111-1111-4111-8111-111111111111','fictional release conversation');
insert into public.chat_messages(user_id,conversation_id,role,content) values('11111111-1111-4111-8111-111111111111','aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','user','synthetic message');
select public.kishin_trial('11111111-1111-4111-8111-111111111111');
set local role service_role;
select public.kishin_live_reserve_order_with_policy('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale');
select public.kishin_live_reserve_order_with_policy('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale');
select public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444','OLDPAID');
select public.kishin_live_settle('44444444-4444-4444-8444-444444444444','OLDPAID','OLDCAP',499,25);
select public.kishin_live_reserve_order_with_policy('11111111-1111-4111-8111-111111111111','55555555-5555-4555-8555-555555555555',25,'2026-12-11-final-sale');
select public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','55555555-5555-4555-8555-555555555555','OLDREFUNDED');
select public.kishin_live_settle('55555555-5555-4555-8555-555555555555','OLDREFUNDED','OLDREFUNDCAP',499,25);
select public.kishin_live_record_refund('55555555-5555-4555-8555-555555555555','OLDREFUNDCAP','OLDREFUND',499);
reset role;
create temp view kishin_release_current as select jsonb_build_object(
 'profiles',(select jsonb_agg(to_jsonb(t) order by user_id) from public.customer_profiles t),
 'memories',(select jsonb_agg(to_jsonb(t) order by id) from public.customer_memories t),
 'conversations',(select jsonb_agg(to_jsonb(t) order by id) from public.conversations t),
 'messages',(select jsonb_agg(to_jsonb(t)-'chat_request_id' order by id) from public.chat_messages t),
 'preview_balances',(select jsonb_agg(to_jsonb(t) order by user_id) from public.credit_balances t),
 'preview_ledger',(select jsonb_agg(to_jsonb(t) order by id) from public.credit_ledger t),
 'orders',(select jsonb_agg(to_jsonb(t)-array['provider_location_id','provider_merchant_id','paypal_funding_source','provider_create_started_at','unpaid_terminal_status','unpaid_terminal_verified_at'] order by id) from public.kishin_live_checkout_orders t),
 'live_balances',(select jsonb_agg(to_jsonb(t) order by user_id) from public.kishin_live_credit_balances t),
 'live_events',(select jsonb_agg(to_jsonb(t) order by id) from public.kishin_live_credit_events t),
 'refunds',(select jsonb_agg(to_jsonb(t) order by id) from public.kishin_live_refunds t)) as payload;
create temp table kishin_release_before as select * from kishin_release_current;
