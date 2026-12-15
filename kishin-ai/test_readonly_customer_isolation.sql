-- Read-only RLS smoke test using two existing identities. No customer content is returned.
-- This checks database role isolation. It does not verify HTTP sessions or email flows.
begin read only;
do $audit$
declare ids uuid[]; uid uuid; tab text; leaks bigint; visible bigint;
begin
 select array_agg(id) into ids from (select id from auth.users where id in (select user_id from public.customer_profiles) order by created_at limit 2) u;
 if coalesce(cardinality(ids),0)<2 then raise exception 'Two existing profiles required for isolation evidence'; end if;
 foreach uid in array ids loop
  perform set_config('request.jwt.claim.sub',uid::text,true);
  set local role authenticated;
  select count(*) into visible from public.customer_profiles where user_id=uid;
  if visible<>1 then raise exception 'Own profile visibility failed'; end if;
  foreach tab in array array['customer_profiles','customer_memories','conversations','chat_messages','credit_balances','credit_ledger','payment_orders','sandbox_checkout_orders'] loop
   execute format('select count(*) from public.%I where user_id is distinct from $1',tab) into leaks using uid;
   if leaks<>0 then raise exception 'Cross-account visibility in %',tab; end if;
  end loop;
  reset role;
 end loop;
end $audit$;
rollback;
