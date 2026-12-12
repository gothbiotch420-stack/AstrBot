create table public.kishin_live_chat_spends (
 request_id uuid primary key,
 user_id uuid not null references auth.users(id),
 conversation_id uuid not null references public.conversations(id),
 created_at timestamptz not null default now()
);
alter table public.kishin_live_chat_spends enable row level security;
revoke all on public.kishin_live_chat_spends from public,anon,authenticated;
grant select,insert on public.kishin_live_chat_spends to service_role;
create function public.kishin_live_store_reply(p_user uuid,p_conversation uuid,p_request uuid,p_message text,p_reply text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare b integer; cid uuid;
begin
 if p_user is null or p_request is null or p_message is null or p_reply is null or length(p_message) not between 1 and 1000 or length(p_reply) not between 1 and 4000 then raise exception 'Invalid request'; end if;
 select balance into b from public.kishin_live_credit_balances where user_id=p_user for update;
 if not found or b<1 then raise exception 'No live credits remaining'; end if;
 if exists(select 1 from public.kishin_live_chat_spends where request_id=p_request) then raise exception 'Duplicate chat request'; end if;
 cid:=p_conversation;
 if cid is null then insert into public.conversations(user_id,title) values(p_user,left(p_message,60)) returning id into cid;
 elsif not exists(select 1 from public.conversations where id=cid and user_id=p_user) then raise exception 'Conversation not found'; end if;
 insert into public.chat_messages(user_id,conversation_id,role,content,created_at) values(p_user,cid,'user',p_message,clock_timestamp()),(p_user,cid,'assistant',p_reply,clock_timestamp()+interval '1 millisecond');
 insert into public.kishin_live_chat_spends(request_id,user_id,conversation_id) values(p_request,p_user,cid);
 update public.kishin_live_credit_balances set balance=balance-1 where user_id=p_user returning balance into b;
 return jsonb_build_object('id',cid,'reply',p_reply,'live_balance',b);
end $$;
revoke execute on function public.kishin_live_store_reply(uuid,uuid,uuid,text,text) from public,anon,authenticated;
grant execute on function public.kishin_live_store_reply(uuid,uuid,uuid,text,text) to service_role;
alter table public.kishin_live_chat_spends alter column conversation_id drop not null;
alter table public.kishin_live_chat_spends drop constraint kishin_live_chat_spends_conversation_id_fkey;
alter table public.kishin_live_chat_spends add constraint kishin_live_chat_spends_conversation_id_fkey foreign key(conversation_id) references public.conversations(id) on delete set null;