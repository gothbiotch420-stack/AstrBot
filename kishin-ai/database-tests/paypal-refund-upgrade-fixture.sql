-- Synthetic pre-migration full refund; transaction is rolled back by the suite.
begin;
insert into auth.users(id,email) values('11111111-1111-4111-8111-111111111111','pp-upgrade@example.invalid');
set local role service_role;
select public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333',25,'2026-12-11-final-sale','MERCHANT123','paypal');
select public.kishin_live_bind_order('11111111-1111-4111-8111-111111111111','33333333-3333-4333-8333-333333333333','OLDORDER');
select public.kishin_live_settle('33333333-3333-4333-8333-333333333333','OLDORDER','OLDCAPTURE',499,25);
select public.kishin_live_record_refund('33333333-3333-4333-8333-333333333333','OLDCAPTURE','OLDREFUND',499);
-- This older unresolved intent may already have reached PayPal.
select public.kishin_paypal_reserve_order('11111111-1111-4111-8111-111111111111','44444444-4444-4444-8444-444444444444',25,'2026-12-11-final-sale','MERCHANT123','paypal');
reset role;
