-- Production-shaped seed was loaded before the first candidate migration.
do $$ begin
 if (select payload from kishin_release_before) is distinct from (select payload from kishin_release_current) then raise exception 'Upgrade changed existing customer or financial data'; end if;
 if (select count(*) from public.kishin_paypal_refund_receipts)<>1 then raise exception 'Existing full refund was not backfilled'; end if;
end $$;
set local role service_role;
do $$ declare result jsonb; events integer; begin
 -- Simulate the still-retained old owner refund RPC after an application rollback.
 perform public.kishin_live_record_refund('44444444-4444-4444-8444-444444444444','OLDCAP','ROLLBACKREFUND',499);
 if not exists(select 1 from public.kishin_paypal_refund_receipts where order_id='44444444-4444-4444-8444-444444444444' and provider_refund_id='ROLLBACKREFUND') then raise exception 'Legacy refund bypassed the receipt ledger'; end if;
 events:=(select count(*) from public.kishin_live_credit_events);
 result:=public.kishin_paypal_reconcile_refunds('44444444-4444-4444-8444-444444444444','OLDPAID','OLDCAP','[{"refund_id":"ROLLBACKREFUND","amount_cents":499}]');
 if (result->>'live_balance')::integer<>0 or (select count(*) from public.kishin_live_credit_events)<>events then raise exception 'Forward recovery after rollback changed credits twice'; end if;
 perform public.kishin_live_record_refund('44444444-4444-4444-8444-444444444444','OLDCAP','ROLLBACKREFUND',499);
 if (select count(*) from public.kishin_live_credit_events)<>events then raise exception 'Legacy duplicate refund changed credits'; end if;
 -- The same legacy server-only RPC must maintain the Square receipt ledger too.
 perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','66666666-6666-4666-8666-666666666666',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','66666666-6666-4666-8666-666666666666','SQROLLBACK');
 perform public.kishin_live_settle('66666666-6666-4666-8666-666666666666','SQROLLBACK','SQROLLBACK',499,25);
 perform public.kishin_live_record_refund('66666666-6666-4666-8666-666666666666','SQROLLBACK','SQREFUND',499);
 events:=(select count(*) from public.kishin_live_credit_events);
 result:=public.kishin_square_reconcile_refunds('66666666-6666-4666-8666-666666666666','SQROLLBACK','[{"refund_id":"SQREFUND","amount_cents":499}]');
 if (result->>'live_balance')::integer<>0 or (select count(*) from public.kishin_live_credit_events)<>events then raise exception 'Square forward recovery duplicated credits'; end if;
 -- A partial aggregate cannot be reinterpreted as a legacy full-refund receipt.
 perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','77777777-7777-4777-8777-777777777777',25,'2026-12-11-final-sale','MERCHANT123','paypal');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','77777777-7777-4777-8777-777777777777','PARTIALORDER');
 perform public.kishin_live_settle('77777777-7777-4777-8777-777777777777','PARTIALORDER','PARTIALCAP',499,25);
 perform public.kishin_paypal_reconcile_refunds('77777777-7777-4777-8777-777777777777','PARTIALORDER','PARTIALCAP','[{"refund_id":"PARTIALREFUND","amount_cents":100}]');
 events:=(select count(*) from public.kishin_live_credit_events);
 begin
  perform public.kishin_live_record_refund('77777777-7777-4777-8777-777777777777','PARTIALCAP','PARTIALREFUND',499);
  raise exception 'Partial receipt reinterpreted as full';
 exception when raise_exception then if sqlerrm<>'Refund mismatch' then raise; end if; end;
 if (select balance from public.kishin_live_credit_balances where user_id='11111111-1111-4111-8111-111111111111')<>20
 or (select count(*) from public.kishin_live_credit_events)<>events then raise exception 'Rejected legacy refund changed credits'; end if;
 if has_function_privilege('authenticated','public.kishin_live_record_refund(uuid,text,text,integer)','execute')
 or has_function_privilege('anon','public.kishin_live_record_refund(uuid,text,text,integer)','execute')
 or (select prosecdef from pg_proc where oid='public.kishin_live_record_refund(uuid,text,text,integer)'::regprocedure) then raise exception 'Legacy refund RPC privileges changed'; end if;
end $$;
rollback;
