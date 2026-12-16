-- The runner starts this transaction and creates old-format records first.
set local role service_role;
do $$ declare r jsonb; begin
 if (select count(*) from public.kishin_paypal_refund_receipts)<>1 then raise exception 'Legacy refund receipt missing'; end if;
 r:=public.kishin_paypal_reconcile_refunds('33333333-3333-4333-8333-333333333333','OLDORDER','OLDCAPTURE','[{"refund_id":"OLDREFUND","amount_cents":499}]');
 if (r->>'live_balance')::integer<>0 then raise exception 'Legacy refund changed balance'; end if;
 if (select count(*) from public.kishin_live_credit_events)<>2 then raise exception 'Legacy refund created another credit event'; end if;
 if (select credits_revoked from public.kishin_live_refunds where provider_refund_id='OLDREFUND')<>25 then raise exception 'Legacy refund totals changed'; end if;
end $$;
do $$ begin
 if public.kishin_paypal_claim_creation('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444') then raise exception 'Old unknown intent allowed a fresh provider creation'; end if;
end $$;
rollback;
