begin;
insert into auth.users(id,email) values ('11111111-1111-4111-8111-111111111111','preview-fixture@example.invalid'),('22222222-2222-4222-8222-222222222222','other-fixture@example.invalid');
set local role service_role;
do $$ declare reply jsonb; cid uuid; begin
 if public.kishin_trial('11111111-1111-4111-8111-111111111111')<>5 or public.kishin_trial('11111111-1111-4111-8111-111111111111')<>5 then raise exception 'Trial credited more than once'; end if;
 reply:=public.kishin_store_reply('11111111-1111-4111-8111-111111111111',null,'33333333-3333-4333-8333-333333333333','fixture message','fixture reply');
 cid:=(reply->>'id')::uuid;
 if (reply->>'balance')::int<>4 then raise exception 'Incorrect debit'; end if;
 begin
  perform public.kishin_store_reply('11111111-1111-4111-8111-111111111111',cid,'33333333-3333-4333-8333-333333333333','fixture message','fixture reply');
  raise exception 'Duplicate request accepted';
 exception when raise_exception then
  if sqlerrm<>'Duplicate chat request; reload history' then raise; end if;
 end;
 begin
  perform public.kishin_store_reply('22222222-2222-4222-8222-222222222222',cid,'44444444-4444-4444-8444-444444444444','cross account','fixture reply');
  raise exception 'Cross-account write accepted';
 exception when raise_exception then
  if sqlerrm<>'Conversation not found' then raise; end if;
 end;
 if (select balance from public.credit_balances where user_id='11111111-1111-4111-8111-111111111111')<>4 then raise exception 'Duplicate request charged'; end if;
 if (select count(*) from public.chat_messages)<>2 then raise exception 'Unexpected message rows'; end if;
end $$;
rollback;
