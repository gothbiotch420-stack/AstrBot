begin;
set local role service_role;
do $$ declare i integer; b jsonb; begin
 for i in 1..120 loop
  if public.kishin_reserve_model_attempt() is distinct from true then raise exception 'Reservation failed before cap'; end if;
 end loop;
 if public.kishin_reserve_model_attempt() is distinct from false then raise exception 'Over-cap attempt admitted'; end if;
 b:=public.kishin_model_budget_status();
 if (b->>'remaining')::int<>0 or (b->>'limit')::int<>120 or (b->>'seconds_until_slot')::int<1 then raise exception 'Budget status inconsistent'; end if;
 if (select count(*) from public.kishin_model_attempts)<>120 then raise exception 'Denied attempt recorded as allowed'; end if;
 if has_function_privilege('authenticated','public.kishin_reserve_model_attempt()','execute') or has_function_privilege('anon','public.kishin_reserve_model_attempt()','execute') then raise exception 'Customer can reserve model allowance'; end if;
end $$;
do $$ declare u uuid:=gen_random_uuid(); o uuid:=gen_random_uuid(); args jsonb; begin
 if has_function_privilege('authenticated','public.kishin_square_limited_order(uuid,uuid,integer,text,text,text)','execute') then raise exception 'Direct access'; end if;
 args:=public.kishin_square_limited_order(u,o,25,'2026-12-11-final-sale','LOC','MER');
 if args->>'capacity_full' is distinct from 'true' then raise exception 'Exhausted budget allowed checkout'; end if;
end $$;
rollback;
begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','capacity@example.invalid');
insert into auth.users(id,email) values('22222222-2222-4222-8222-222222222222','second@example.invalid'),('33333333-3333-4333-8333-333333333333','third@example.invalid');
set local role service_role;
do $$ declare v uuid:='22222222-2222-4222-8222-222222222222'; w uuid:='33333333-3333-4333-8333-333333333333'; b uuid:=gen_random_uuid(); u uuid:='11111111-1111-4111-8111-111111111111'; o uuid:=gen_random_uuid(); args jsonb; begin
 args:=public.kishin_square_limited_order(u,o,25,'2026-12-11-final-sale','LOC','MER');
 if args->>'id' is distinct from o::text or args is distinct from public.kishin_square_limited_order(u,o,25,'2026-12-11-final-sale','LOC','MER') then raise exception 'Retry failed'; end if;
 if public.kishin_square_limited_order(u,gen_random_uuid(),25,'2026-12-11-final-sale','LOC','MER')->>'capacity_full' is distinct from 'true' then raise exception 'Double sale'; end if;
 if has_function_privilege('anon','public.kishin_reserve_paid_attempt(uuid)','execute')
 or has_function_privilege('authenticated','public.kishin_reserve_paid_attempt(uuid)','execute') then raise exception 'Public paid access'; end if;
 if has_function_privilege('anon','public.kishin_outstanding_credits(uuid)','execute') then raise exception 'Anonymous access'; end if;
 if public.kishin_square_limited_order(v,b,25,'2026-12-11-final-sale','LOC','MER')->>'id' is distinct from b::text then raise exception 'Second customer blocked'; end if;
 if public.kishin_outstanding_credits(null)<>50 or public.kishin_square_limited_order(w,gen_random_uuid(),25,'2026-12-11-final-sale','LOC','MER')->>'capacity_full' is distinct from 'true' then raise exception 'Third sale admitted'; end if;
 for i in 1..20 loop
  if public.kishin_reserve_model_attempt() is not true then raise exception 'Free headroom unavailable'; end if;
 end loop;
 if public.kishin_reserve_model_attempt() or public.kishin_reserve_paid_attempt(u) then raise exception 'Pending protection failed'; end if;
 perform public.kishin_live_bind_order(u,o,'SQTEST123');
 perform public.kishin_live_settle(o,'SQTEST123','SQTEST123',499,25);
 if public.kishin_square_limited_order(u,gen_random_uuid(),25,'2026-12-11-final-sale','LOC','MER')->>'capacity_full' is distinct from 'true' then raise exception 'Outstanding balance ignored'; end if;
 if public.kishin_reserve_model_attempt() or public.kishin_reserve_paid_attempt(gen_random_uuid()) then raise exception 'Protected capacity leaked'; end if;
 perform public.kishin_live_bind_order(v,b,'SQTEST456');
 perform public.kishin_live_settle(b,'SQTEST456','SQTEST456',499,25);
 if public.kishin_outstanding_credits(null)<>50 then raise exception 'Settlement counted twice'; end if;
 for i in 1..50 loop
  if not public.kishin_reserve_paid_attempt(v) then raise exception 'Second customer denied'; end if;
 end loop;
 if public.kishin_reserve_paid_attempt(v) then raise exception 'Other buyer reserve lost'; end if;
 for i in 1..50 loop
  if public.kishin_reserve_paid_attempt(u) is not true then raise exception 'Paid capacity unavailable'; end if;
 end loop;
 if public.kishin_reserve_paid_attempt(u) then raise exception 'Exceeded total allowance'; end if;
end $$;
rollback;
begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','declined@example.invalid');
set local role service_role;
do $$ declare u uuid:='11111111-1111-4111-8111-111111111111'; o uuid:=gen_random_uuid(); begin
 perform public.kishin_square_limited_order(u,o,25,'2026-12-11-final-sale','LOC','MER');
 if public.kishin_square_declined(u,o) or has_function_privilege('authenticated','public.kishin_square_declined(uuid,uuid)','execute') then raise exception 'Unauthorized release'; end if;
 perform public.kishin_square_claim_creation(u,o);
 if public.kishin_square_declined(gen_random_uuid(),o) then raise exception 'Wrong buyer'; end if;
 if not public.kishin_square_declined(u,o) then raise exception 'Decline not recorded'; end if;
 if public.kishin_outstanding_credits(null)<>0 or public.kishin_square_claim_creation(u,o) then raise exception 'Decline replay'; end if;
 if public.kishin_square_limited_order(u,gen_random_uuid(),25,'2026-12-11-final-sale','LOC','MER')->>'id' is null then raise exception 'New purchase blocked'; end if;
end $$;
rollback;
