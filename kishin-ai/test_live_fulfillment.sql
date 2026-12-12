begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','fulfill-a@example.invalid'),('22222222-2222-4222-8222-222222222222','fulfill-b@example.invalid');
set local role service_role;
do $$ declare o jsonb; r jsonb; begin
 o:=public.kishin_live_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25);
 if o->>'provider_order_id' is not null then raise exception 'unexpected binding'; end if;
 begin perform public.kishin_live_settle('33333333-3333-4333-8333-333333333333','FAKEORDER','FAKECAP',499,25); raise exception 'unbound settlement permitted'; exception when raise_exception then if sqlerrm<>'Capture mismatch' then raise; end if; end;
 begin perform public.kishin_live_bind_order('22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333','FAKEORDER'); raise exception 'cross bind permitted'; exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','FIXTUREORDER');
 perform public.kishin_live_settle('33333333-3333-4333-8333-333333333333','FIXTUREORDER','FIXTURECAP',499,25);
 r:=public.kishin_live_store_reply('11111111-1111-4111-8111-111111111111',null,'44444444-4444-4444-8444-444444444444','test message','test reply');
 if (r->>'live_balance')::int<>24 then raise exception 'wrong balance'; end if;
 begin perform public.kishin_live_store_reply('11111111-1111-4111-8111-111111111111',null,'44444444-4444-4444-8444-444444444444','test message','test reply'); raise exception 'duplicate spend allowed'; exception when raise_exception then if sqlerrm<>'Duplicate chat request' then raise; end if; end;
 if (select count(*) from public.kishin_live_chat_spends)<>1 then raise exception 'duplicate spend'; end if;
 r:=public.kishin_live_record_refund('33333333-3333-4333-8333-333333333333','FIXTURECAP','FIXTUREREFUND',499);
 if (r->>'credit_shortfall')::int<>1 or (r->>'credits_revoked')::int<>24 then raise exception 'wrong refund reconciliation'; end if;
end $$;
rollback;
select (select count(*) from public.kishin_live_checkout_orders) as real_orders,(select count(*) from public.kishin_live_chat_spends) as real_spends,(select count(*) from public.kishin_live_refunds) as real_refunds;