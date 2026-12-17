import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { PGlite } from '@electric-sql/pglite';

const base = new URL('./base-schema.sql', import.meta.url);
const root = new URL('../', import.meta.url);
const migrations = JSON.parse(await readFile(new URL('./schema-files.json', import.meta.url), 'utf8'));
const tests = ['test_customer_isolation.sql', 'test_live_ledger.sql', 'test_live_fulfillment.sql', 'test_privacy_refunds.sql', 'database-tests/test-budget.sql', 'database-tests/test-preview-spend.sql', 'database-tests/test-account-closure.sql', 'database-tests/test-square-orders.sql', 'database-tests/test-square-partial-refunds.sql', 'database-tests/test-square-refund-upgrade.sql', 'database-tests/test-paypal-funding.sql', 'database-tests/test-paypal-partial-refunds.sql', 'database-tests/test-paypal-refund-upgrade.sql', 'database-tests/test-closure-write-guard.sql', 'database-tests/test-paypal-creation-claim.sql', 'database-tests/test-square-creation-claim.sql', 'database-tests/test-unpaid-terminal.sql', 'database-tests/test-chat-retry.sql', 'database-tests/test-release-upgrade.sql'];
let failed = 0;
for (const test of tests) {
  const db = new PGlite();
  let stage = 'base schema';
  try {
    await db.exec(await readFile(base, 'utf8'));
    for (const file of migrations) {
      if (test === 'database-tests/test-square-refund-upgrade.sql' && file.endsWith('_kishin_square_partial_refunds.sql')) {
        await db.exec(await readFile(new URL('database-tests/refund-upgrade-fixture.sql', root), 'utf8'));
      }
      if (test === 'database-tests/test-paypal-refund-upgrade.sql' && file.endsWith('_kishin_paypal_partial_refunds.sql')) {
        await db.exec(await readFile(new URL('database-tests/paypal-refund-upgrade-fixture.sql', root), 'utf8'));
      }
      if (test === 'database-tests/test-release-upgrade.sql' && file.endsWith('_kishin_square_orders.sql')) {
        await db.exec(await readFile(new URL('database-tests/release-upgrade-fixture.sql', root), 'utf8'));
      }
      stage = file;
      await db.exec(await readFile(new URL(file, root), 'utf8'));
    }
    stage = test;
    await db.exec(await readFile(new URL(test, root), 'utf8'));
    const remaining = await db.query('select count(*)::int as count from auth.users');
    assert.equal(remaining.rows[0].count, 0, 'Synthetic users persisted after rollback');
    const attempts = await db.query('select count(*)::int as count from public.kishin_model_attempts');
    assert.equal(attempts.rows[0].count, 0, 'Synthetic model attempts persisted after rollback');
    console.log(`PASS ${test}`);
  } catch (error) {
    failed++;
    console.error(`FAIL ${test} during ${stage}: ${error.message}`);
  } finally {
    await db.close();
  }
}
if (failed) process.exitCode = 1;
