create or replace function public.kishin_model_budget_status() returns jsonb
language sql stable security invoker set search_path = '' as $$
 select jsonb_build_object('remaining',greatest(0,240-count(*)),'limit',240,
   'seconds_until_slot',case when count(*)>=240 then greatest(0,ceil(extract(epoch from (min(attempted_at)+interval '24 hours'-now())))) else 0 end)
 from public.kishin_model_attempts where attempted_at>now()-interval '24 hours';
$$;
revoke execute on function public.kishin_model_budget_status() from public, anon, authenticated;
grant execute on function public.kishin_model_budget_status() to service_role;
