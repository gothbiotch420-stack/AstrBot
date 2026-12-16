-- Set up an old-format, completed full refund before applying the new migration.
begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','upgrade@example.invalid');
set local role service_role;
select public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
select public.kishin_square_reconcile_refund('33333333-3333-4333-8333-333333333333','OLDPAYMENT','OLDREFUND',499);
select public.kishin_square_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');
reset role;
