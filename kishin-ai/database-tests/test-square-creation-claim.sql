begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','creation-fixture@example.invalid');
set local role service_role;
do $$ begin
 perform public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
 if not public.kishin_square_claim_creation('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222') then raise exception 'First creation not claimed'; end if;
 if public.kishin_square_claim_creation('11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222') then raise exception 'Duplicate creation claimed'; end if;
 if (select provider_create_started_at from public.kishin_live_checkout_orders where id='22222222-2222-4222-8222-222222222222') is null then raise exception 'Claim not stored'; end if;
 begin
  perform public.kishin_square_claim_creation('33333333-3333-4333-8333-333333333333','22222222-2222-4222-8222-222222222222');
  raise exception 'Foreign customer claimed creation';
 exception when raise_exception then if sqlerrm<>'Order is not eligible for creation' then raise; end if; end;
 if exists(select 1 from public.kishin_live_credit_events) then raise exception 'Claim credited account'; end if;
 if has_function_privilege('authenticated','public.kishin_square_claim_creation(uuid,uuid)','execute')
 or has_function_privilege('anon','public.kishin_square_claim_creation(uuid,uuid)','execute')
 or (select prosecdef from pg_proc where oid='public.kishin_square_claim_creation(uuid,uuid)'::regprocedure) then raise exception 'Claim privileges unsafe'; end if;
end $$;
rollback;
