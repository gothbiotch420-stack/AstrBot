begin;
set local role service_role;
do $$ declare i integer; b jsonb; begin
 for i in 1..20 loop
  if public.kishin_reserve_model_attempt() is distinct from true then raise exception 'Reservation failed before cap'; end if;
 end loop;
 if public.kishin_reserve_model_attempt() is distinct from false then raise exception 'Over-cap attempt admitted'; end if;
 b:=public.kishin_model_budget_status();
 if (b->>'remaining')::int<>0 or (b->>'limit')::int<>20 or (b->>'seconds_until_slot')::int<1 then raise exception 'Budget status inconsistent'; end if;
 if (select count(*) from public.kishin_model_attempts)<>20 then raise exception 'Denied attempt recorded as allowed'; end if;
 if has_function_privilege('authenticated','public.kishin_reserve_model_attempt()','execute') or has_function_privilege('anon','public.kishin_reserve_model_attempt()','execute') then raise exception 'Customer can reserve model allowance'; end if;
end $$;
rollback;
