begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','kishin-fixture-a@example.invalid'),('22222222-2222-4222-8222-222222222222','kishin-fixture-b@example.invalid');
insert into public.customer_profiles(user_id,memory_enabled) values ('11111111-1111-4111-8111-111111111111',true),('22222222-2222-4222-8222-222222222222',false);
insert into public.conversations(id,user_id,title) values ('33333333-3333-4333-8333-333333333333','11111111-1111-4111-8111-111111111111','fixture A'),('44444444-4444-4444-8444-444444444444','22222222-2222-4222-8222-222222222222','fixture B');
insert into public.chat_messages(conversation_id,user_id,role,content) values ('33333333-3333-4333-8333-333333333333','11111111-1111-4111-8111-111111111111','user','fixture A'),('44444444-4444-4444-8444-444444444444','22222222-2222-4222-8222-222222222222','user','fixture B');
insert into public.customer_memories(user_id,content) values ('11111111-1111-4111-8111-111111111111','fixture A'),('22222222-2222-4222-8222-222222222222','fixture B');
select public.kishin_trial('11111111-1111-4111-8111-111111111111'),public.kishin_trial('22222222-2222-4222-8222-222222222222');
insert into public.payment_orders(user_id,provider,amount_cents,credits) values ('11111111-1111-4111-8111-111111111111','fixture',499,25),('22222222-2222-4222-8222-222222222222','fixture',499,25);
set local role authenticated;
select set_config('request.jwt.claim.sub','11111111-1111-4111-8111-111111111111',true);
do $$
begin
 if (select count(*) from public.customer_profiles)<>1 or (select count(*) from public.conversations)<>1 or (select count(*) from public.chat_messages)<>1 or (select count(*) from public.customer_memories)<>1 or (select count(*) from public.credit_balances)<>1 or (select count(*) from public.credit_ledger)<>1 or (select count(*) from public.payment_orders)<>1 then raise exception 'A isolation failed'; end if;
 insert into public.customer_memories(user_id,content) values ('11111111-1111-4111-8111-111111111111','own permitted');
 begin
 insert into public.customer_memories(user_id,content) values ('22222222-2222-4222-8222-222222222222','cross write'); raise exception 'cross write admitted';
 exception when insufficient_privilege then null; end;
 begin
 update public.credit_balances set balance=999; raise exception 'credit update allowed';
 exception when insufficient_privilege then null; end;
 begin
 insert into public.chat_messages(user_id,conversation_id,role,content) values ('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','assistant','forged'); raise exception 'forged reply admitted';
 exception when insufficient_privilege then null; end;
end $$;
select set_config('request.jwt.claim.sub','22222222-2222-4222-8222-222222222222',true);
do $$ begin
 if (select count(*) from public.customer_profiles)<>1 or (select count(*) from public.conversations)<>1 or (select count(*) from public.chat_messages)<>1 or (select count(*) from public.customer_memories)<>1 or (select count(*) from public.credit_balances)<>1 or (select count(*) from public.credit_ledger)<>1 or (select count(*) from public.payment_orders)<>1 then raise exception 'B isolation failed'; end if;
 begin
 insert into public.customer_memories(user_id,content) values ('22222222-2222-4222-8222-222222222222','disabled memory'); raise exception 'disabled memory write allowed';
 exception when insufficient_privilege then null; end;
end $$;
rollback;
select count(*) as persisted_fixture_users from auth.users where id in ('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222');