-- Live payment credits never share preview balances or sandbox captures.
create table public.kishin_live_checkout_orders (
 id uuid primary key default gen_random_uuid(),
 user_id uuid not null references auth.users(id),
 provider text not null check (provider in ('paypal')),
 provider_order_id text not null unique check(length(provider_order_id) between 1 and 128),
 amount_cents integer not null,
 credits integer not null,
 currency text not null default 'USD' check(currency='USD'),
 capture_id text unique,
 status text not null default 'pending' check(status in ('pending','verified','refunded')),
 created_at timestamptz not null default now(),
 check ((credits=25 and amount_cents=499) or (credits=75 and amount_cents=999) or
        (credits=200 and amount_cents=1999) or (credits=500 and amount_cents=3999)),
 check ((status='pending' and capture_id is null) or (status in ('verified','refunded') and capture_id is not null))
);
create table public.kishin_live_credit_balances (
 user_id uuid primary key references auth.users(id),
 balance integer not null default 0 check(balance>=0)
);
create table public.kishin_live_credit_events (
 id bigint generated always as identity primary key,
 order_id uuid not null references public.kishin_live_checkout_orders(id),
 user_id uuid not null references auth.users(id),
 kind text not null check(kind in ('purchase','refund')),
 delta integer not null check(delta<>0),
 created_at timestamptz not null default now(),
 unique(order_id,kind)
);
alter table public.kishin_live_checkout_orders enable row level security;
alter table public.kishin_live_credit_balances enable row level security;
alter table public.kishin_live_credit_events enable row level security;
revoke all on public.kishin_live_checkout_orders, public.kishin_live_credit_balances, public.kishin_live_credit_events from public,anon,authenticated;
grant select,insert,update on public.kishin_live_checkout_orders,public.kishin_live_credit_balances to service_role;
grant select,insert on public.kishin_live_credit_events to service_role;
grant usage,select on sequence public.kishin_live_credit_events_id_seq to service_role;
-- Server must verify the provider's HTTPS response, merchant, amount, currency,
-- order ID, reference and capture before invoking this RPC. No browser access.
create function public.kishin_live_settle(p_order uuid,p_provider_order text,p_capture text,p_cents integer,p_credits integer)
returns integer language plpgsql security invoker set search_path='' as $$
declare o public.kishin_live_checkout_orders; b integer;
begin
 select * into o from public.kishin_live_checkout_orders where id=p_order for update;
 if not found or o.provider_order_id<>p_provider_order or o.amount_cents<>p_cents or o.credits<>p_credits or p_capture is null or length(p_capture) not between 1 and 128 then
   raise exception 'Capture mismatch';
 end if;
 if o.status='refunded' then raise exception 'Order refunded'; end if;
 if o.status='verified' then
   if o.capture_id<>p_capture then raise exception 'Capture mismatch'; end if;
 else
   update public.kishin_live_checkout_orders set status='verified',capture_id=p_capture where id=p_order;
   insert into public.kishin_live_credit_balances(user_id,balance) values(o.user_id,o.credits)
   on conflict(user_id) do update set balance=public.kishin_live_credit_balances.balance+excluded.balance;
   insert into public.kishin_live_credit_events(order_id,user_id,kind,delta) values(p_order,o.user_id,'purchase',o.credits);
 end if;
 select balance into b from public.kishin_live_credit_balances where user_id=o.user_id;
 return b;
end $$;
revoke execute on function public.kishin_live_settle(uuid,text,text,integer,integer) from public,anon,authenticated;
grant execute on function public.kishin_live_settle(uuid,text,text,integer,integer) to service_role;