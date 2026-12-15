-- Schema-only fixture for disposable local PostgreSQL tests.
-- Captured from the existing base tables. No customer rows or credentials.
create role anon;
create role authenticated;
create role service_role bypassrls;
create schema auth;
create table auth.users (id uuid primary key, email text);
create function auth.uid() returns uuid language sql stable as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
grant usage on schema public,auth to anon,authenticated,service_role;
grant execute on function auth.uid() to anon,authenticated,service_role;
create table public."chat_messages" (
 "id" uuid default gen_random_uuid() not null,
 "conversation_id" uuid not null,
 "user_id" uuid not null,
 "role" text not null,
 "content" text not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."conversations" (
 "id" uuid default gen_random_uuid() not null,
 "user_id" uuid not null,
 "title" text default 'New conversation'::text not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."credit_balances" (
 "user_id" uuid not null,
 "balance" integer default 0 not null,
 "updated_at" timestamp with time zone default now() not null
);
create table public."credit_ledger" (
 "id" uuid default gen_random_uuid() not null,
 "user_id" uuid not null,
 "delta" integer not null,
 "event_key" text not null,
 "reason" text not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."customer_memories" (
 "id" uuid default gen_random_uuid() not null,
 "user_id" uuid not null,
 "content" text not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."customer_profiles" (
 "user_id" uuid not null,
 "display_name" text,
 "memory_enabled" boolean default false not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."payment_orders" (
 "id" uuid default gen_random_uuid() not null,
 "user_id" uuid not null,
 "provider" text not null,
 "provider_transaction_id" text,
 "amount_cents" integer not null,
 "credits" integer not null,
 "status" text default 'pending'::text not null,
 "created_at" timestamp with time zone default now() not null
);
create table public."sandbox_checkout_orders" (
 "provider" text not null,
 "provider_order_id" text not null,
 "user_id" uuid not null,
 "credits" integer not null,
 "amount_cents" integer not null,
 "status" text default 'pending'::text not null,
 "capture_id" text,
 "created_at" timestamp with time zone default now() not null,
 "verified_at" timestamp with time zone
);
alter table public."chat_messages" add constraint "chat_messages_content_check" CHECK (((char_length(content) >= 1) AND (char_length(content) <= 12000)));
alter table public."chat_messages" add constraint "chat_messages_pkey" PRIMARY KEY (id);
alter table public."chat_messages" add constraint "chat_messages_role_check" CHECK ((role = ANY (ARRAY['user'::text, 'assistant'::text])));
alter table public."conversations" add constraint "conversations_id_user_id_key" UNIQUE (id, user_id);
alter table public."conversations" add constraint "conversations_pkey" PRIMARY KEY (id);
alter table public."conversations" add constraint "conversations_title_check" CHECK ((char_length(title) <= 120));
alter table public."credit_balances" add constraint "credit_balances_balance_check" CHECK ((balance >= 0));
alter table public."credit_balances" add constraint "credit_balances_pkey" PRIMARY KEY (user_id);
alter table public."credit_ledger" add constraint "credit_ledger_delta_check" CHECK ((delta <> 0));
alter table public."credit_ledger" add constraint "credit_ledger_event_key_key" UNIQUE (event_key);
alter table public."credit_ledger" add constraint "credit_ledger_pkey" PRIMARY KEY (id);
alter table public."credit_ledger" add constraint "credit_ledger_reason_check" CHECK ((reason = ANY (ARRAY['trial'::text, 'purchase'::text, 'chat'::text, 'refund'::text, 'adjustment'::text])));
alter table public."customer_memories" add constraint "customer_memories_content_check" CHECK (((char_length(content) >= 1) AND (char_length(content) <= 1000)));
alter table public."customer_memories" add constraint "customer_memories_pkey" PRIMARY KEY (id);
alter table public."customer_profiles" add constraint "customer_profiles_display_name_check" CHECK ((char_length(display_name) <= 80));
alter table public."customer_profiles" add constraint "customer_profiles_pkey" PRIMARY KEY (user_id);
alter table public."payment_orders" add constraint "payment_orders_amount_cents_check" CHECK ((amount_cents > 0));
alter table public."payment_orders" add constraint "payment_orders_credits_check" CHECK ((credits > 0));
alter table public."payment_orders" add constraint "payment_orders_pkey" PRIMARY KEY (id);
alter table public."payment_orders" add constraint "payment_orders_provider_provider_transaction_id_key" UNIQUE (provider, provider_transaction_id);
alter table public."payment_orders" add constraint "payment_orders_status_check" CHECK ((status = ANY (ARRAY['pending'::text, 'verified'::text, 'refunded'::text, 'failed'::text])));
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_check" CHECK ((((((credits = 25) AND (amount_cents = 499)) OR ((credits = 75) AND (amount_cents = 999))) OR ((credits = 200) AND (amount_cents = 1999))) OR ((credits = 500) AND (amount_cents = 3999))));
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_credits_check" CHECK ((credits = ANY (ARRAY[25, 75, 200, 500])));
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_pkey" PRIMARY KEY (provider, provider_order_id);
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_provider_capture_id_key" UNIQUE (provider, capture_id);
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_provider_check" CHECK ((provider = ANY (ARRAY['paypal'::text, 'square'::text])));
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_provider_order_id_check" CHECK (((length(provider_order_id) >= 1) AND (length(provider_order_id) <= 160)));
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_status_check" CHECK ((status = ANY (ARRAY['pending'::text, 'verified'::text])));
alter table public."chat_messages" add constraint "chat_messages_conversation_id_user_id_fkey" FOREIGN KEY (conversation_id, user_id) REFERENCES conversations(id, user_id) ON DELETE CASCADE;
alter table public."conversations" add constraint "conversations_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
alter table public."credit_balances" add constraint "credit_balances_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
alter table public."credit_ledger" add constraint "credit_ledger_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE RESTRICT;
alter table public."customer_memories" add constraint "customer_memories_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
alter table public."customer_profiles" add constraint "customer_profiles_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
alter table public."payment_orders" add constraint "payment_orders_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE RESTRICT;
alter table public."sandbox_checkout_orders" add constraint "sandbox_checkout_orders_user_id_fkey" FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE RESTRICT;
CREATE OR REPLACE FUNCTION public.kishin_store_reply(p_user uuid, p_conversation uuid, p_request uuid, p_message text, p_reply text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare b integer; cid uuid; e text; 
begin
if p_user is null or p_request is null or length(p_message) not between 1 and 1000 or length(p_reply) not between 1 and 4000 then raise exception 'Invalid request'; end if;
perform public.kishin_trial(p_user);
select balance into b from public.credit_balances where user_id=p_user for update;
e:='chat:'||p_user::text||':'||p_request::text;
if exists(select 1 from public.credit_ledger where event_key=e) then raise exception 'Duplicate chat request; reload history'; end if;
if b<1 then raise exception 'No credits remaining'; end if;
cid:=p_conversation;
if cid is null then insert into public.conversations(user_id,title) values(p_user,left(p_message,60)) returning id into cid;
elsif not exists(select 1 from public.conversations where id=cid and user_id=p_user) then raise exception 'Conversation not found'; end if;
insert into public.chat_messages(user_id,conversation_id,role,content,created_at) values(p_user,cid,'user',p_message,clock_timestamp()),(p_user,cid,'assistant',p_reply,clock_timestamp()+interval '1 millisecond');
insert into public.credit_ledger(user_id,delta,event_key,reason) values(p_user,-1,e,'chat');
update public.credit_balances set balance=balance-1,updated_at=now() where user_id=p_user returning balance into b;
return jsonb_build_object('id',cid,'reply',p_reply,'balance',b);
end $function$
;
CREATE OR REPLACE FUNCTION public.kishin_trial(p_user uuid)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare b integer;
begin
if p_user is null then raise exception 'Invalid user'; end if;
insert into public.credit_balances(user_id,balance) values(p_user,0) on conflict(user_id) do nothing;
perform 1 from public.credit_balances where user_id=p_user for update;
insert into public.credit_ledger(user_id,delta,event_key,reason) values(p_user,5,'trial:'||p_user::text,'trial') on conflict(event_key) do nothing;
if found then update public.credit_balances set balance=balance+5,updated_at=now() where user_id=p_user; end if;
select balance into b from public.credit_balances where user_id=p_user;
return b;
end $function$
;
alter table public."chat_messages" enable row level security;
alter table public."conversations" enable row level security;
alter table public."credit_balances" enable row level security;
alter table public."credit_ledger" enable row level security;
alter table public."customer_memories" enable row level security;
alter table public."customer_profiles" enable row level security;
alter table public."payment_orders" enable row level security;
alter table public."sandbox_checkout_orders" enable row level security;
create policy "own_read" on public."chat_messages" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "preview_own_message_insert" on public."chat_messages" as PERMISSIVE for INSERT to "authenticated" with check (((( SELECT auth.uid() AS uid) = user_id) AND (EXISTS ( SELECT 1
   FROM conversations c
  WHERE ((c.id = chat_messages.conversation_id) AND (c.user_id = ( SELECT auth.uid() AS uid)))))));
create policy "conversation_self_insert" on public."conversations" as PERMISSIVE for INSERT to "authenticated" with check ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_delete" on public."conversations" as PERMISSIVE for DELETE to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."conversations" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."credit_balances" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."credit_ledger" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "memory_self_insert" on public."customer_memories" as PERMISSIVE for INSERT to "authenticated" with check (((( SELECT auth.uid() AS uid) = user_id) AND (EXISTS ( SELECT 1
   FROM customer_profiles p
  WHERE ((p.user_id = ( SELECT auth.uid() AS uid)) AND p.memory_enabled)))));
create policy "memory_self_update" on public."customer_memories" as PERMISSIVE for UPDATE to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id)) with check (((( SELECT auth.uid() AS uid) = user_id) AND (EXISTS ( SELECT 1
   FROM customer_profiles p
  WHERE ((p.user_id = ( SELECT auth.uid() AS uid)) AND p.memory_enabled)))));
create policy "own_delete" on public."customer_memories" as PERMISSIVE for DELETE to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."customer_memories" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."customer_profiles" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "profile_self_insert" on public."customer_profiles" as PERMISSIVE for INSERT to "authenticated" with check ((( SELECT auth.uid() AS uid) = user_id));
create policy "profile_self_update" on public."customer_profiles" as PERMISSIVE for UPDATE to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id)) with check ((( SELECT auth.uid() AS uid) = user_id));
create policy "own_read" on public."payment_orders" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
create policy "sandbox_own_orders" on public."sandbox_checkout_orders" as PERMISSIVE for SELECT to "authenticated" using ((( SELECT auth.uid() AS uid) = user_id));
grant INSERT on public."chat_messages" to "service_role";
grant SELECT on public."chat_messages" to "service_role";
grant UPDATE on public."chat_messages" to "service_role";
grant DELETE on public."chat_messages" to "service_role";
grant TRUNCATE on public."chat_messages" to "service_role";
grant REFERENCES on public."chat_messages" to "service_role";
grant TRIGGER on public."chat_messages" to "service_role";
grant SELECT on public."chat_messages" to "authenticated";
grant INSERT on public."conversations" to "service_role";
grant SELECT on public."conversations" to "service_role";
grant UPDATE on public."conversations" to "service_role";
grant DELETE on public."conversations" to "service_role";
grant TRUNCATE on public."conversations" to "service_role";
grant REFERENCES on public."conversations" to "service_role";
grant TRIGGER on public."conversations" to "service_role";
grant SELECT on public."conversations" to "authenticated";
grant DELETE on public."conversations" to "authenticated";
grant INSERT on public."credit_balances" to "service_role";
grant SELECT on public."credit_balances" to "service_role";
grant UPDATE on public."credit_balances" to "service_role";
grant DELETE on public."credit_balances" to "service_role";
grant TRUNCATE on public."credit_balances" to "service_role";
grant REFERENCES on public."credit_balances" to "service_role";
grant TRIGGER on public."credit_balances" to "service_role";
grant SELECT on public."credit_balances" to "authenticated";
grant INSERT on public."credit_ledger" to "service_role";
grant SELECT on public."credit_ledger" to "service_role";
grant UPDATE on public."credit_ledger" to "service_role";
grant DELETE on public."credit_ledger" to "service_role";
grant TRUNCATE on public."credit_ledger" to "service_role";
grant REFERENCES on public."credit_ledger" to "service_role";
grant TRIGGER on public."credit_ledger" to "service_role";
grant SELECT on public."credit_ledger" to "authenticated";
grant INSERT on public."customer_memories" to "service_role";
grant SELECT on public."customer_memories" to "service_role";
grant UPDATE on public."customer_memories" to "service_role";
grant DELETE on public."customer_memories" to "service_role";
grant TRUNCATE on public."customer_memories" to "service_role";
grant REFERENCES on public."customer_memories" to "service_role";
grant TRIGGER on public."customer_memories" to "service_role";
grant SELECT on public."customer_memories" to "authenticated";
grant DELETE on public."customer_memories" to "authenticated";
grant INSERT on public."customer_profiles" to "service_role";
grant SELECT on public."customer_profiles" to "service_role";
grant UPDATE on public."customer_profiles" to "service_role";
grant DELETE on public."customer_profiles" to "service_role";
grant TRUNCATE on public."customer_profiles" to "service_role";
grant REFERENCES on public."customer_profiles" to "service_role";
grant TRIGGER on public."customer_profiles" to "service_role";
grant SELECT on public."customer_profiles" to "authenticated";
grant INSERT on public."payment_orders" to "service_role";
grant SELECT on public."payment_orders" to "service_role";
grant UPDATE on public."payment_orders" to "service_role";
grant DELETE on public."payment_orders" to "service_role";
grant TRUNCATE on public."payment_orders" to "service_role";
grant REFERENCES on public."payment_orders" to "service_role";
grant TRIGGER on public."payment_orders" to "service_role";
grant SELECT on public."payment_orders" to "authenticated";
grant INSERT on public."sandbox_checkout_orders" to "service_role";
grant SELECT on public."sandbox_checkout_orders" to "service_role";
grant UPDATE on public."sandbox_checkout_orders" to "service_role";
grant DELETE on public."sandbox_checkout_orders" to "service_role";
grant TRUNCATE on public."sandbox_checkout_orders" to "service_role";
grant REFERENCES on public."sandbox_checkout_orders" to "service_role";
grant TRIGGER on public."sandbox_checkout_orders" to "service_role";
grant SELECT on public."sandbox_checkout_orders" to "authenticated";
grant INSERT ("content") on public."customer_memories" to "authenticated";
grant UPDATE ("content") on public."customer_memories" to "authenticated";
grant INSERT ("display_name") on public."customer_profiles" to "authenticated";
grant UPDATE ("display_name") on public."customer_profiles" to "authenticated";
grant INSERT ("memory_enabled") on public."customer_profiles" to "authenticated";
grant UPDATE ("memory_enabled") on public."customer_profiles" to "authenticated";
grant INSERT ("title") on public."conversations" to "authenticated";
grant INSERT ("user_id") on public."conversations" to "authenticated";
grant INSERT ("user_id") on public."customer_memories" to "authenticated";
grant INSERT ("user_id") on public."customer_profiles" to "authenticated";
grant usage,select on all sequences in schema public to service_role;
revoke execute on function public.kishin_trial(uuid),public.kishin_store_reply(uuid,uuid,uuid,text,text) from public,anon,authenticated;
grant execute on function public.kishin_trial(uuid),public.kishin_store_reply(uuid,uuid,uuid,text,text) to service_role;
