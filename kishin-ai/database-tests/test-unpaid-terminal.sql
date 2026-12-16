begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','unpaid-fixture@example.invalid');
set local role service_role;
do $$ declare request uuid; result jsonb; begin
 perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222','FAILED1');
 result:=public.kishin_close_unpaid_order('22222222-2222-4222-8222-222222222222','FAILED1','square_failed');
 if result<>jsonb_build_object('order','22222222-2222-4222-8222-222222222222','closed_unpaid',true) then raise exception 'Missing terminal receipt'; end if;
 perform public.kishin_close_unpaid_order('22222222-2222-4222-8222-222222222222','FAILED1','square_failed');
 begin
  perform public.kishin_live_settle('22222222-2222-4222-8222-222222222222','FAILED1','FAILED1',499,25);
  raise exception 'Terminal order settled';
 exception when check_violation then null; end;
 begin
  perform public.kishin_close_unpaid_order('22222222-2222-4222-8222-222222222222','FAILED1','square_canceled');
  raise exception 'Changed terminal evidence admitted';
 exception when raise_exception then if sqlerrm<>'Unpaid terminal evidence mismatch' then raise; end if; end;
 perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','paypal');
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','VOIDED1');
 perform public.kishin_close_unpaid_order('33333333-3333-4333-8333-333333333333','VOIDED1','paypal_voided');
 -- An unknown pending intent still prevents closure.
 perform public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','MERCHANT123','paypal');
 request:=(public.kishin_request_deletion('11111111-1111-4111-8111-111111111111')->>'id')::uuid;
 begin
  perform public.kishin_prepare_account_closure(request);
  raise exception 'Unknown payment did not block closure';
 exception when raise_exception then if sqlerrm<>'Resolve outstanding paid credits or payments before closure' then raise; end if; end;
 begin
  perform public.kishin_close_unpaid_order('44444444-4444-4444-8444-444444444444','UNKNOWN','paypal_voided');
  raise exception 'Unbound payment declared unpaid';
 exception when raise_exception then if sqlerrm<>'Unpaid terminal evidence mismatch' then raise; end if; end;
 perform public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444','VOIDED2');
 perform public.kishin_close_unpaid_order('44444444-4444-4444-8444-444444444444','VOIDED2','paypal_voided');
 if exists(select 1 from public.kishin_live_credit_events) or exists(select 1 from public.kishin_live_credit_balances) then raise exception 'Unpaid closure changed credits'; end if;
 perform public.kishin_prepare_account_closure(request);
 if (select count(*) from public.kishin_live_checkout_orders)<>3 then raise exception 'Transaction records removed'; end if;
 if has_function_privilege('authenticated','public.kishin_close_unpaid_order(uuid,text,text)','execute')
 or has_function_privilege('anon','public.kishin_close_unpaid_order(uuid,text,text)','execute')
 or (select prosecdef from pg_proc where oid='public.kishin_close_unpaid_order(uuid,text,text)'::regprocedure) then raise exception 'Terminal RPC privileges unsafe'; end if;
end $$;
reset role;
-- Fixture-only stand-in for Auth deletion, never a production API call.
update auth.users set deleted_at=now() where id='11111111-1111-4111-8111-111111111111';
set local role service_role;
do $$ declare request uuid; begin
 select id into request from public.kishin_privacy_requests where user_id='11111111-1111-4111-8111-111111111111';
 perform public.kishin_finish_account_closure(request);
 if (select count(*) from public.kishin_live_checkout_orders)<>3 then raise exception 'Closure deleted retained orders'; end if;
end $$;
rollback;
