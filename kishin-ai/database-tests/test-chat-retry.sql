begin;
insert into auth.users(id,email) values
 ('11111111-1111-4111-8111-111111111111','chat-retry@example.invalid'),
 ('22222222-2222-4222-8222-222222222222','foreign-retry@example.invalid');
insert into public.kishin_live_credit_balances(user_id,balance)
 values('11111111-1111-4111-8111-111111111111',2);
set local role service_role;
do $$
declare
  u constant uuid := '11111111-1111-4111-8111-111111111111';
  other_user constant uuid := '22222222-2222-4222-8222-222222222222';
  first_request constant uuid := '33333333-3333-4333-8333-333333333333';
  next_request constant uuid := '44444444-4444-4444-8444-444444444444';
  saved jsonb;
  cid uuid;
begin
  saved:=public.kishin_store_reply(u,null,first_request,'synthetic draft','saved preview reply');
  cid:=(saved->>'id')::uuid;
  if public.kishin_get_chat_reply(u,null,first_request,'synthetic draft') is distinct from
     jsonb_build_object('id',cid,'reply','saved preview reply') then
    raise exception 'A lost response could not be replayed';
  end if;
  if public.kishin_get_chat_reply(u,null,first_request,'different draft') is distinct from '{"unavailable":true}'::jsonb
     or public.kishin_get_chat_reply(u,other_user,first_request,'synthetic draft') is distinct from '{"unavailable":true}'::jsonb
     or public.kishin_get_chat_reply(other_user,null,first_request,'synthetic draft') is not null then
    raise exception 'The replay accepted a different draft, conversation, or account';
  end if;
  begin
    perform public.kishin_live_store_reply(u,cid,first_request,'synthetic draft','duplicate reply');
    raise exception 'Preview request used a purchased credit';
  exception when raise_exception then
    if sqlerrm <> 'Duplicate chat request' then raise; end if;
  end;
  perform public.kishin_live_store_reply(u,cid,next_request,'next draft','saved purchased reply');
  begin
    perform public.kishin_store_reply(u,cid,next_request,'next draft','duplicate reply');
    raise exception 'Purchased request used a preview credit';
  exception when raise_exception then
    if sqlerrm <> 'Duplicate chat request; reload history' then raise; end if;
  end;
  if (select balance from public.credit_balances where user_id=u) <> 4 or
     (select balance from public.kishin_live_credit_balances where user_id=u) <> 1 or
     (select count(*) from public.chat_messages where user_id=u) <> 4 then
    raise exception 'Retry changed credits or duplicated stored messages';
  end if;
end $$;
reset role;
delete from public.conversations where user_id='11111111-1111-4111-8111-111111111111';
set local role service_role;
do $$
begin
  if public.kishin_get_chat_reply('11111111-1111-4111-8111-111111111111',null,
     '44444444-4444-4444-8444-444444444444','next draft') is distinct from '{"unavailable":true}'::jsonb then
    raise exception 'A deleted conversation lost its duplicate debit guard';
  end if;
  if has_function_privilege('authenticated','public.kishin_get_chat_reply(uuid,uuid,uuid,text)','execute')
     or has_function_privilege('anon','public.kishin_get_chat_reply(uuid,uuid,uuid,text)','execute') then
    raise exception 'Replay routine is accessible to customer roles';
  end if;
end $$;
rollback;
