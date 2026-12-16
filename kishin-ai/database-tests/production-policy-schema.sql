-- Schema-only fixture verified against production metadata. Never apply to Supabase.
alter table public.kishin_live_checkout_orders add column policy_version text, add column policy_accepted_at timestamptz;
create function public.kishin_live_reserve_order_with_policy(p_user uuid,p_request uuid,p_credits integer,p_policy text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders;
begin
 if p_policy is distinct from '2026-12-11-final-sale' then raise exception 'Policy acknowledgment required'; end if;
 perform public.kishin_live_reserve_order(p_user,p_request,p_credits);
 select * into o from public.kishin_live_checkout_orders where id=p_request for update;
 if o.user_id is distinct from p_user or o.credits is distinct from p_credits or o.status<>'pending' then raise exception 'Order mismatch'; end if;
 if o.policy_version is null and o.provider_order_id is not null then raise exception 'Existing order missing prior acknowledgment'; end if;
 if o.policy_version is not null and o.policy_version is distinct from p_policy then raise exception 'Policy mismatch'; end if;
 update public.kishin_live_checkout_orders set policy_version=p_policy,policy_accepted_at=coalesce(policy_accepted_at,now()) where id=p_request returning * into o;
 return to_jsonb(o);
end $$;
revoke execute on function public.kishin_live_reserve_order_with_policy(uuid,uuid,integer,text) from public,anon,authenticated;
grant execute on function public.kishin_live_reserve_order_with_policy(uuid,uuid,integer,text) to service_role;
