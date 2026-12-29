import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
const read=path=>readFile(new URL(path,import.meta.url),'utf8');
test('four pack sizes, capacity protection, settlement replay and rollover',async()=>{
  const db=new PGlite();
  try{
    await db.exec(await read('base-schema.sql'));
    for(const path of JSON.parse(await read('schema-files.json')))await db.exec(await read('../'+path));
    for(const path of ['20261229070246_kishin_owner_continuity.sql','20261229071117_kishin_free_attempt_limit.sql'])
      await db.exec(await read('../../supabase/migrations/'+path));
    await db.exec(await read('../../supabase/migrations/20261229212207_kishin_credit_pack_capacity.sql'));
    await db.exec(`
      begin;
      do $$ declare
        u uuid; o uuid; first_user uuid; second_user uuid;
        sizes int[]:=array[500,200,75,25,25]; cents int[]:=array[3999,1999,999,499]; r jsonb;
      begin
        for i in 1..5 loop
          u:=gen_random_uuid(); o:=gen_random_uuid();
          insert into auth.users(id,email) values(u,'buyer'||i||'@example.invalid');
          r:=public.kishin_square_limited_order(u,o,sizes[i],'2026-12-11-final-sale','LOC','MER');
          if i=5 then
            if r->>'capacity_full' is distinct from 'true' then raise exception 'oversold'; end if;
            exit;
          end if;
          if r->>'id' is distinct from o::text or (r->>'amount_cents')::int is distinct from cents[i] then raise exception 'bad price'; end if;
          if i=1 then first_user:=u; end if;
          if i=2 then second_user:=u; end if;
          if public.kishin_square_limited_order(u,gen_random_uuid(),25,'2026-12-11-final-sale','LOC','MER')->>'capacity_full' is distinct from 'true' then raise exception 'stacked packs'; end if;
          if i=4 then continue; end if;
          perform public.kishin_live_bind_order(u,o,'SQTEST'||i);
          for j in 1..2 loop
            if public.kishin_live_settle(o,'SQTEST'||i,'SQTEST'||i,cents[i],sizes[i]) is distinct from sizes[i] then raise exception 'wrong balance'; end if;
          end loop;
        end loop;
        if public.kishin_outstanding_credits(null)<>800 then raise exception 'balance mismatch'; end if;
        for i in 1..40 loop
          if not public.kishin_reserve_owner_attempt() then raise exception 'lost owner headroom'; end if;
        end loop;
        if public.kishin_reserve_owner_attempt() then raise exception 'lost customer reserve'; end if;
        for i in 1..50 loop
          if not public.kishin_reserve_paid_attempt(first_user) then raise exception 'buyer blocked'; end if;
        end loop;
        if public.kishin_reserve_paid_attempt(first_user) or not public.kishin_reserve_paid_attempt(second_user) then raise exception 'unfair sharing'; end if;
        update public.kishin_model_attempts set attempted_at=now()-interval '25 hours';
        if not public.kishin_reserve_paid_attempt(first_user) then raise exception 'rollover failed'; end if;
      end $$;
      rollback;
    `);
  }finally{await db.close()}
});
