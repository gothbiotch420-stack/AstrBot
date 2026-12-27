// Disposable, in-memory database for signed notification recovery tests.
import { PGlite } from '@electric-sql/pglite';
import { readFileSync as read } from 'node:fs';
import { createInterface } from 'node:readline';
const db = new PGlite();
for (const file of ['database-tests/base-schema.sql', ...JSON.parse(read('schema-files.json','utf8'))]) {
  await db.exec(read('../'+file, 'utf8'));
}
for await (const line of createInterface({input:process.stdin})) {
  const [sql, args] = JSON.parse(line);
  try {
    console.log(JSON.stringify((await db.query(sql,args)).rows));
  } catch (error) {
    console.log(JSON.stringify({error:error.message}));
  }
}
await db.close();
