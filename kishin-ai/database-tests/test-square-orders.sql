begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','square-a@example.invalid'),('22222222-2222-4222-8222-222222222222','square-b@example.invalid');
set local role service_role;
do $$ declare o jsonb; again jsonb; b integer; deletion_request uuid; begin
 begin
  perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'wrong','LOCATION123','MERCHANT123');
  raise exception 'Missing policy admitted';
 exception when raise_exception then if sqlerrm<>'Policy acknowledgment required' then raise; end if; end;
 o:=public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 again:=public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 if o<>again or o->>'provider'<>'square' or o->>'policy_accepted_at' is null then raise exception 'Reservation not stable'; end if;
 begin
  perform public.kishin_square_reserve_order('22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
  raise exception 'Cross-account reservation admitted';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 begin
  perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','OTHER','MERCHANT123');
  raise exception 'Merchant location changed';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 begin
  perform public.kishin_live_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25);
  raise exception 'Cross-provider reservation admitted';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','SQUAREPAYMENT123');
 b:=public.kishin_live_settle('33333333-3333-4333-8333-333333333333','SQUAREPAYMENT123','SQUAREPAYMENT123',499,25);
 if b<>25 then raise exception 'Square credits missing'; end if;
 b:=public.kishin_live_settle('33333333-3333-4333-8333-333333333333','SQUAREPAYMENT123','SQUAREPAYMENT123',499,25);
 if b<>25 or (select count(*) from public.kishin_live_credit_events)<>1 then raise exception 'Duplicate Square settlement'; end if;
 perform public.kishin_live_record_refund('33333333-3333-4333-8333-333333333333','SQUAREPAYMENT123','SQUAREREFUND123',499);
 if (select balance from public.kishin_live_credit_balances where user_id='11111111-1111-4111-8111-111111111111')<>0 then raise exception 'Square refund not reconciled'; end if;
 perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 perform public.kishin_square_reconcile_refund('44444444-4444-4444-8444-444444444444','EARLYREFUNDPAYMENT','EARLYREFUND',499);
 if (select balance from public.kishin_live_credit_balances where user_id='11111111-1111-4111-8111-111111111111')<>0 then raise exception 'Early refund exposed credits'; end if;
 perform public.kishin_square_reconcile_refund('44444444-4444-4444-8444-444444444444','EARLYREFUNDPAYMENT','EARLYREFUND',499);
 perform public.kishin_square_reserve_order('22222222-2222-4222-8222-222222222222','55555555-5555-4555-8555-555555555555',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 perform public.kishin_live_bind_order('22222222-2222-4222-8222-222222222222','55555555-5555-4555-8555-555555555555',repeat('P',192));
 perform public.kishin_live_settle('55555555-5555-4555-8555-555555555555',repeat('P',192),repeat('P',192),499,25);
 perform public.kishin_square_reconcile_refund('55555555-5555-4555-8555-555555555555',repeat('P',192),repeat('R',255),499);
 deletion_request:=(public.kishin_request_deletion('11111111-1111-4111-8111-111111111111')->>'id')::uuid;
 perform public.kishin_prepare_account_closure(deletion_request);
 begin
  perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','66666666-6666-4666-8666-666666666666',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
  raise exception 'Closing account admitted to checkout';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 if has_function_privilege('authenticated','public.kishin_square_reserve_order(uuid,uuid,integer,text,text,text)','execute') then raise exception 'Customer can reserve directly'; end if;
end $$;
rollback;
