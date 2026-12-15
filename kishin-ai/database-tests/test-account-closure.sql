begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','closing-fixture@example.invalid'),('22222222-2222-4222-8222-222222222222','open-fixture@example.invalid');
insert into public.customer_profiles(user_id,memory_enabled) values ('11111111-1111-4111-8111-111111111111',true),('22222222-2222-4222-8222-222222222222',true);
insert into public.customer_memories(user_id,content) values ('11111111-1111-4111-8111-111111111111','remove fixture'),('22222222-2222-4222-8222-222222222222','keep fixture');
insert into public.conversations(user_id,title) values ('11111111-1111-4111-8111-111111111111','closing fixture');
set local role service_role;
do $$ declare request_id uuid; begin
 request_id:=(public.kishin_request_deletion('11111111-1111-4111-8111-111111111111')->>'id')::uuid;
 insert into public.kishin_live_credit_balances(user_id,balance) values ('11111111-1111-4111-8111-111111111111',1);
 begin
  perform public.kishin_prepare_account_closure(request_id);
  raise exception 'Outstanding credits ignored';
 exception when raise_exception then
  if sqlerrm<>'Resolve outstanding paid credits or payments before closure' then raise; end if;
 end;
 if (select processing_started_at from public.kishin_privacy_requests where id=request_id) is not null then raise exception 'Closure started despite unresolved balance'; end if;
 update public.kishin_live_credit_balances set balance=0 where user_id='11111111-1111-4111-8111-111111111111';
 perform public.kishin_prepare_account_closure(request_id);
 begin
  perform public.kishin_finish_account_closure(request_id);
  raise exception 'Finished without Auth deletion';
 exception when raise_exception then
  if sqlerrm<>'Auth soft deletion not confirmed' then raise; end if;
 end;
end $$;
set local role authenticated;
select set_config('request.jwt.claim.sub','11111111-1111-4111-8111-111111111111',true);
do $$ begin
 if exists(select 1 from public.customer_profiles) or exists(select 1 from public.customer_memories) or exists(select 1 from public.conversations) then raise exception 'Closing identity still has client access'; end if;
end $$;
reset role;
-- Emulate only the outcome of Supabase's admin soft-delete API in this local fixture.
update auth.users set deleted_at=now() where id='11111111-1111-4111-8111-111111111111';
set local role service_role;
do $$ declare request_id uuid; result jsonb; begin
 select id into request_id from public.kishin_privacy_requests where user_id='11111111-1111-4111-8111-111111111111';
 result:=public.kishin_finish_account_closure(request_id);
 if result->>'status'<>'completed' then raise exception 'Closure failed'; end if;
 if exists(select 1 from public.customer_profiles where user_id='11111111-1111-4111-8111-111111111111') or exists(select 1 from public.customer_memories where user_id='11111111-1111-4111-8111-111111111111') or exists(select 1 from public.conversations where user_id='11111111-1111-4111-8111-111111111111') then raise exception 'Customer content retained after closure'; end if;
 if (select count(*) from public.customer_profiles)<>1 or (select count(*) from public.customer_memories)<>1 then raise exception 'Other account changed'; end if;
end $$;
rollback;
