-- Keep the replay key with the existing messages, without duplicating their text.
alter table public.chat_messages add column chat_request_id uuid;
create unique index kishin_chat_reply_request_role
  on public.chat_messages(user_id,chat_request_id,role)
  where chat_request_id is not null;

create function public.kishin_get_chat_reply(
  p_user uuid,p_conversation uuid,p_request uuid,p_message text
) returns jsonb
language plpgsql stable security invoker set search_path='' as $$
declare saved record;
begin
  select question.conversation_id, question.content as message, answer.content as reply
  into saved
  from public.chat_messages question
  join public.chat_messages answer
    on answer.user_id=question.user_id and answer.chat_request_id=question.chat_request_id
    and answer.conversation_id=question.conversation_id and answer.role='assistant'
  where question.user_id=p_user and question.chat_request_id=p_request and question.role='user';
  if found then
    if saved.message is distinct from p_message or
       (p_conversation is not null and saved.conversation_id is distinct from p_conversation) then
      return jsonb_build_object('unavailable',true);
    end if;
    return jsonb_build_object('id',saved.conversation_id,'reply',saved.reply);
  end if;

  -- A legacy or deleted reply can still have an existing debit. Never charge it again.
  if exists(select 1 from public.credit_ledger where user_id=p_user
            and event_key='chat:'||p_user::text||':'||p_request::text)
     or exists(select 1 from public.kishin_live_chat_spends
               where user_id=p_user and request_id=p_request) then
    return jsonb_build_object('unavailable',true);
  end if;
  return null;
end $$;
revoke execute on function public.kishin_get_chat_reply(uuid,uuid,uuid,text)
  from public,anon,authenticated;
grant execute on function public.kishin_get_chat_reply(uuid,uuid,uuid,text) to service_role;

-- Serialize the same customer request across both credit ledgers.
CREATE OR REPLACE FUNCTION public.kishin_store_reply(p_user uuid, p_conversation uuid, p_request uuid, p_message text, p_reply text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare b integer; cid uuid; e text;
begin
if p_user is null or p_request is null or p_message is null or p_reply is null or length(p_message) not between 1 and 1000 or length(p_reply) not between 1 and 4000 then raise exception 'Invalid request'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(
   'kishin-chat:' || p_user::text || ':' || p_request::text, 0));
 if public.kishin_get_chat_reply(p_user,p_conversation,p_request,p_message) is not null then
   raise exception 'Duplicate chat request; reload history';
 end if;
perform public.kishin_trial(p_user);
select balance into b from public.credit_balances where user_id=p_user for update;
e:='chat:'||p_user::text||':'||p_request::text;
if b<1 then raise exception 'No credits remaining'; end if;
cid:=p_conversation;
if cid is null then insert into public.conversations(user_id,title) values(p_user,left(p_message,60)) returning id into cid;
elsif not exists(select 1 from public.conversations where id=cid and user_id=p_user) then raise exception 'Conversation not found'; end if;
insert into public.chat_messages(user_id,conversation_id,role,content,created_at,chat_request_id)
 values(p_user,cid,'user',p_message,clock_timestamp(),p_request),
       (p_user,cid,'assistant',p_reply,clock_timestamp()+interval '1 millisecond',p_request);
insert into public.credit_ledger(user_id,delta,event_key,reason) values(p_user,-1,e,'chat');
update public.credit_balances set balance=balance-1,updated_at=now() where user_id=p_user returning balance into b;
return jsonb_build_object('id',cid,'reply',p_reply,'balance',b);
end $function$
;

create or replace function public.kishin_live_store_reply(p_user uuid,p_conversation uuid,p_request uuid,p_message text,p_reply text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare b integer; cid uuid;
begin
 if p_user is null or p_request is null or p_message is null or p_reply is null or length(p_message) not between 1 and 1000 or length(p_reply) not between 1 and 4000 then raise exception 'Invalid request'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(
   'kishin-chat:' || p_user::text || ':' || p_request::text, 0));
 if public.kishin_get_chat_reply(p_user,p_conversation,p_request,p_message) is not null then
   raise exception 'Duplicate chat request';
 end if;
 select balance into b from public.kishin_live_credit_balances where user_id=p_user for update;
 if not found or b<1 then raise exception 'No live credits remaining'; end if;
 cid:=p_conversation;
 if cid is null then insert into public.conversations(user_id,title) values(p_user,left(p_message,60)) returning id into cid;
 elsif not exists(select 1 from public.conversations where id=cid and user_id=p_user) then raise exception 'Conversation not found'; end if;
 insert into public.chat_messages(user_id,conversation_id,role,content,created_at,chat_request_id)
 values(p_user,cid,'user',p_message,clock_timestamp(),p_request),
       (p_user,cid,'assistant',p_reply,clock_timestamp()+interval '1 millisecond',p_request);
 insert into public.kishin_live_chat_spends(request_id,user_id,conversation_id) values(p_request,p_user,cid);
 update public.kishin_live_credit_balances set balance=balance-1 where user_id=p_user returning balance into b;
 return jsonb_build_object('id',cid,'reply',p_reply,'live_balance',b);
end $$;
