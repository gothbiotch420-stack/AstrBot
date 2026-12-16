begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','funding-a@example.invalid'),('22222222-2222-4222-8222-222222222222','funding-b@example.invalid');
set local role service_role;
do $$ declare original jsonb; again jsonb; closure uuid; begin
 original:=public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','venmo');
 again:=public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','venmo');
 if original<>again or original->>'paypal_funding_source'<>'venmo' or original->>'policy_accepted_at' is null or original->>'provider_merchant_id'<>'MERCHANT123' then raise exception 'Reservation metadata not stable'; end if;
 begin
  perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','paypal');
  raise exception 'Funding choice changed on retry';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 begin
  perform public.kishin_paypal_reserve_order('22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','venmo');
  raise exception 'Cross-account reservation admitted';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 begin
  perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','OTHER','venmo');
  raise exception 'Merchant changed on retry';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 begin
  perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'wrong','MERCHANT123','paypal');
  raise exception 'Missing policy admitted';
 exception when raise_exception then if sqlerrm<>'Policy acknowledgment required' then raise; end if; end;
 if exists(select 1 from public.kishin_live_checkout_orders where id='44444444-4444-4444-8444-444444444444') then raise exception 'Rejected order persisted'; end if;
 perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 begin
  perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','MERCHANT123','paypal');
  raise exception 'Square order reused for PayPal';
 exception when raise_exception then if sqlerrm<>'Order mismatch' then raise; end if; end;
 closure:=(public.kishin_request_deletion('22222222-2222-4222-8222-222222222222')->>'id')::uuid;
 perform public.kishin_prepare_account_closure(closure);
 begin
  perform public.kishin_paypal_reserve_order('22222222-2222-4222-8222-222222222222','55555555-5555-4555-8555-555555555555',25,'2026-12-11-final-sale','MERCHANT123','paypal');
  raise exception 'Closing account admitted';
 exception when raise_exception then if sqlerrm<>'Account closure in progress or completed' then raise; end if; end;
 if has_function_privilege('authenticated','public.kishin_paypal_reserve_order(uuid,uuid,integer,text,text,text)','execute') or has_function_privilege('anon','public.kishin_paypal_reserve_order(uuid,uuid,integer,text,text,text)','execute') then raise exception 'Direct customer reservation exposed'; end if;
end $$;
rollback;
