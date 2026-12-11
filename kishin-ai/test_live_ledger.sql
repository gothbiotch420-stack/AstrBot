begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','kishin-ledger-a@example.invalid'),('22222222-2222-4222-8222-222222222222','kishin-ledger-b@example.invalid');
insert into public.kishin_live_checkout_orders(id,user_id,provider,provider_order_id,amount_cents,credits) values
('33333333-3333-4333-8333-333333333333','11111111-1111-4111-8111-111111111111','paypal','FIXTUREORDERA',499,25),
('44444444-4444-4444-8444-444444444444','22222222-2222-4222-8222-222222222222','paypal','FIXTUREORDERB',499,25);
set local role service_role;
do $$ begin
 if public.kishin_live_settle('33333333-3333-4333-8333-333333333333','FIXTUREORDERA','FIXTURECAPTURE',499,25)<>25 then raise exception 'settlement failed'; end if;
 if public.kishin_live_settle('33333333-3333-4333-8333-333333333333','FIXTUREORDERA','FIXTURECAPTURE',499,25)<>25 then raise exception 'duplicate settlement'; end if;
 begin
 perform public.kishin_live_settle('44444444-4444-4444-8444-444444444444','FIXTUREORDERB','FIXTURECAPTURE',499,25);
 raise exception 'duplicate provider capture admitted';
 exception when unique_violation then null; end;
 begin
 perform public.kishin_live_settle('44444444-4444-4444-8444-444444444444','FIXTUREORDERB','FIXTURECAPTUREB',1,25);
 raise exception 'bad amount accepted'; exception when raise_exception then if sqlerrm<>'Capture mismatch' then raise; end if; end;
 if (select count(*) from public.kishin_live_credit_events)<>1 then raise exception 'unexpected events'; end if;
 if (select count(*) from public.kishin_live_credit_balances)<>1 then raise exception 'unexpected balances'; end if;
 if exists(select 1 from public.credit_balances where user_id='11111111-1111-4111-8111-111111111111') then raise exception 'sandbox balance polluted'; end if;
end $$;
rollback;
select (select count(*) from public.kishin_live_checkout_orders) as live_orders, (select count(*) from public.kishin_live_credit_events) as live_events,has_function_privilege('authenticated','public.kishin_live_settle(uuid,text,text,integer,integer)','execute') as customer_can_settle;