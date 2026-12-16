begin;
insert into auth.users(id,email) values
 ('11111111-1111-4111-8111-111111111111','pp-partial-a@example.invalid'),
 ('22222222-2222-4222-8222-222222222222','pp-partial-b@example.invalid');
set local role service_role;
do $$ declare result jsonb; before_count integer; exported jsonb; begin
 perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','paypal');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','ORDER1');
 result:=public.kishin_paypal_reconcile_refunds('33333333-3333-4333-8333-333333333333','ORDER1','CAPTURE1','[{"refund_id":"R2","amount_cents":100},{"refund_id":"R1","amount_cents":100}]');
 if (result->>'live_balance')::integer<>15 then raise exception 'Partial refund rounding failed'; end if;
 if (select status from public.kishin_live_checkout_orders where id='33333333-3333-4333-8333-333333333333')<>'verified' then raise exception 'Partial refund closed order'; end if;
 if (select amount_cents from public.kishin_live_refunds where order_id='33333333-3333-4333-8333-333333333333')<>200 then raise exception 'Partial total missing'; end if;
 result:=public.kishin_paypal_reconcile_refunds('33333333-3333-4333-8333-333333333333','ORDER1','CAPTURE1','[{"refund_id":"R1","amount_cents":100},{"refund_id":"R2","amount_cents":100}]');
 if (result->>'live_balance')::integer<>15 or (select count(*) from public.kishin_live_credit_events)<>2 then raise exception 'Duplicate reordered refunds changed balance'; end if;
 result:=public.kishin_paypal_reconcile_refunds('33333333-3333-4333-8333-333333333333','ORDER1','CAPTURE1','[{"refund_id":"R3","amount_cents":299},{"refund_id":"R1","amount_cents":100},{"refund_id":"R2","amount_cents":100}]');
 if (result->>'live_balance')::integer<>0 then raise exception 'Full cumulative refund left credits'; end if;
 if (select delta from public.kishin_live_credit_events where order_id='33333333-3333-4333-8333-333333333333' and kind='refund')<>-25 then raise exception 'Refund ledger total wrong'; end if;
 if (select status from public.kishin_live_checkout_orders where id='33333333-3333-4333-8333-333333333333')<>'refunded' then raise exception 'Full cumulative refund not closed'; end if;
 begin
  perform public.kishin_paypal_reconcile_refunds('33333333-3333-4333-8333-333333333333','ORDER1','CAPTURE1','[{"refund_id":"R4","amount_cents":1}]');
  raise exception 'Excess refund admitted';
 exception when raise_exception then if sqlerrm<>'Refund total exceeds order' then raise; end if; end;
 -- Verify rollback of a whole batch when its later receipt is invalid.
 perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','MERCHANT123','paypal');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444','ORDER2');
 before_count:=(select count(*) from public.kishin_live_credit_events);
 begin
  perform public.kishin_paypal_reconcile_refunds('44444444-4444-4444-8444-444444444444','ORDER2','CAPTURE2','[{"refund_id":"BATCH1","amount_cents":100},{"refund_id":"BATCH2","amount_cents":499}]');
  raise exception 'Invalid batch admitted';
 exception when raise_exception then if sqlerrm<>'Refund total exceeds order' then raise; end if; end;
 if (select count(*) from public.kishin_live_credit_events)<>before_count
 or exists(select 1 from public.kishin_paypal_refund_receipts where provider_refund_id='BATCH1')
 or (select status from public.kishin_live_checkout_orders where id='44444444-4444-4444-8444-444444444444')<>'pending' then raise exception 'Failed batch leaked credits or receipts'; end if;
 begin
  perform public.kishin_paypal_reconcile_refunds('44444444-4444-4444-8444-444444444444','ORDER2','CAPTURE2','[{"refund_id":"R1","amount_cents":100}]');
  raise exception 'Refund identifier reused across orders';
 exception when raise_exception then if sqlerrm<>'Refund mismatch' then raise; end if; end;
 begin
  perform public.kishin_paypal_reconcile_refunds('44444444-4444-4444-8444-444444444444','ORDER2','CAPTURE2','[{"refund_id":"DUP","amount_cents":1},{"refund_id":"DUP","amount_cents":1}]');
  raise exception 'Duplicate receipt in batch admitted';
 exception when raise_exception then if sqlerrm<>'Duplicate refund identifier' then raise; end if; end;
 -- A tiny refund revokes zero credits. Later refunds use cumulative rounding.
 perform public.kishin_paypal_reserve_order('22222222-2222-4222-8222-222222222222','55555555-5555-4555-8555-555555555555',500,'2026-12-11-final-sale','MERCHANT123','paypal');
 perform public.kishin_live_bind_order('22222222-2222-4222-8222-222222222222','55555555-5555-4555-8555-555555555555','ORDER3');
 perform public.kishin_live_settle('55555555-5555-4555-8555-555555555555','ORDER3','CAPTURE3',3999,500);
 update public.kishin_live_credit_balances set balance=10 where user_id='22222222-2222-4222-8222-222222222222';
 result:=public.kishin_paypal_reconcile_refunds('55555555-5555-4555-8555-555555555555','ORDER3','CAPTURE3','[{"refund_id":"TINY","amount_cents":1}]');
 if (result->>'live_balance')::integer<>10 then raise exception 'Tiny refund over-revoked credits'; end if;
 result:=public.kishin_paypal_reconcile_refunds('55555555-5555-4555-8555-555555555555','ORDER3','CAPTURE3','[{"refund_id":"REST","amount_cents":3998},{"refund_id":"TINY","amount_cents":1}]');
 if (result->>'live_balance')::integer<>0 or (select credit_shortfall from public.kishin_live_refunds where order_id='55555555-5555-4555-8555-555555555555')<>490 then raise exception 'Spent-credit shortfall incorrect'; end if;
 exported:=public.kishin_export_customer('11111111-1111-4111-8111-111111111111');
 if jsonb_array_length(exported->'paypal_refund_receipts')<>3 then raise exception 'Refund export isolation failed'; end if;
 if has_table_privilege('authenticated','public.kishin_paypal_refund_receipts','select')
 or has_table_privilege('anon','public.kishin_paypal_refund_receipts','insert')
 or has_function_privilege('authenticated','public.kishin_paypal_reconcile_refunds(uuid,text,text,jsonb)','execute') then raise exception 'Customer refund access exposed'; end if;
 if not (select relrowsecurity from pg_class where oid='public.kishin_paypal_refund_receipts'::regclass)
 or (select prosecdef from pg_proc where oid='public.kishin_paypal_reconcile_refunds(uuid,text,text,jsonb)'::regprocedure)
 or has_function_privilege('anon','public.kishin_paypal_reconcile_refunds(uuid,text,text,jsonb)','execute') then raise exception 'Refund security configuration invalid'; end if;
end $$;
rollback;
