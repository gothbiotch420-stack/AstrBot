begin;
insert into auth.users(id,email) values
 ('11111111-1111-4111-8111-111111111111','closure-guard@example.invalid'),
 ('22222222-2222-4222-8222-222222222222','open-guard@example.invalid');
set local role service_role;
insert into public.customer_profiles(user_id,memory_enabled) values('22222222-2222-4222-8222-222222222222',true);
insert into public.conversations(id,user_id,title) values('66666666-6666-4666-8666-666666666666','11111111-1111-4111-8111-111111111111','existing fixture');
do $$ declare request uuid; begin
 request:=(public.kishin_request_deletion('11111111-1111-4111-8111-111111111111')->>'id')::uuid;
 perform public.kishin_prepare_account_closure(request);
 -- Emulate a previously authenticated request reaching storage after preparation.
 begin
  insert into public.customer_memories(user_id,content) values('11111111-1111-4111-8111-111111111111','must not be stored');
  raise exception 'Closing memory admitted';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 begin
  insert into public.chat_messages(user_id,conversation_id,role,content) values('11111111-1111-4111-8111-111111111111','66666666-6666-4666-8666-666666666666','assistant','late fictional reply');
  raise exception 'Closing reply stored';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 begin
  insert into public.customer_profiles(user_id) values('11111111-1111-4111-8111-111111111111');
  raise exception 'Closing profile recreated';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 begin
  insert into public.conversations(user_id,title) values('11111111-1111-4111-8111-111111111111','must not be stored');
  raise exception 'Closing conversation recreated';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 begin
  perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
  raise exception 'Closing Square order admitted';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 begin
  perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','MERCHANT123','paypal');
  raise exception 'Closing PayPal order admitted';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 -- Direct server inserts also pass the database gate, not only the RPC precheck.
 begin
  insert into public.kishin_live_checkout_orders(id,user_id,provider,amount_cents,credits)
  values('55555555-5555-4555-8555-555555555555','11111111-1111-4111-8111-111111111111','paypal',499,25);
  raise exception 'Direct closing order admitted';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 if exists(select 1 from public.customer_memories) or exists(select 1 from public.kishin_live_checkout_orders) then raise exception 'Failed insertion persisted'; end if;
 if exists(select 1 from public.chat_messages) then raise exception 'Late reply persisted'; end if;
 -- An unrelated customer remains usable.
 insert into public.customer_memories(user_id,content) values('22222222-2222-4222-8222-222222222222','unrelated fixture');
 if (select prosecdef from pg_proc where oid='kishin_private.guard_customer_insert()'::regprocedure)
 or has_function_privilege('anon','kishin_private.guard_customer_insert()','execute') then raise exception 'Guard privileges unsafe'; end if;
end $$;
set local role authenticated;
select set_config('request.jwt.claim.sub','22222222-2222-4222-8222-222222222222',true);
insert into public.customer_memories(user_id,content) values('22222222-2222-4222-8222-222222222222','authenticated open fixture');
do $$ begin
 if (select count(*) from public.customer_memories)<>2 then raise exception 'Open customer memory access broken'; end if;
end $$;
rollback;
-- Snapshot isolation must not turn the post-lock check into an old snapshot.
begin isolation level repeatable read;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','isolation-fixture@example.invalid');
set local role service_role;
do $$ declare request uuid; begin
 request:=(public.kishin_request_deletion('11111111-1111-4111-8111-111111111111')->>'id')::uuid;
 begin
  perform public.kishin_prepare_account_closure(request);
  raise exception 'Snapshot-isolated closure admitted';
 exception when raise_exception then if sqlerrm<>'Closure guards require READ COMMITTED' then raise; end if; end;
 begin
  insert into public.customer_memories(user_id,content) values('11111111-1111-4111-8111-111111111111','snapshot fixture');
  raise exception 'Snapshot-isolated insertion admitted';
 exception when raise_exception then if sqlerrm<>'Closure guards require READ COMMITTED' then raise; end if; end;
end $$;
rollback;
