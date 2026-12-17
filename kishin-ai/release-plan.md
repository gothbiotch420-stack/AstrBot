# KISHIN AI staged release plan

Status: prepared for review; no production mutation or deployment authorized by this document. Commercial checkout stays disabled until every required gate passes.

## Verified starting point

| Item | Observed state |
| --- | --- |
| Repository | gothbiotch420-stack/AstrBot |
| Production branch / commit | kishin-ai / a18d69833d5d3b616158f82a9985f0f4381cf61b |
| Render live deployment | dep-dceame2fngtc73cel3og |
| Render service / workspace | srv-dc50lmc9v7es738n73rg / tea-dc50k15g1s2s7384lvjg |
| Compute | Existing free Docker web service, one instance; auto-deploy off |
| Runtime override | python kishin-ai/start-preview.py |
| Health check | Default TCP; no HTTP health path configured |
| Supabase project | sfrdumrhbpnhmhkjzeia |
| Last production migration | 20261213161523 restrict_internal_sequence_client_privileges |
| Candidate ancestry | Production commit is the development branch merge base |
| Native evidence | All 20 scenarios passed in GitHub run 49871553684 at 8034b40; prior owner-run 18 also passed |

Read-only review confirmed the PayPal-only live ledger, acknowledged-policy wrapper, closure routines, RLS and server-only mutation privileges. No row contents or credentials were exported. Recheck current state immediately before a release; these observations are not a future-state guarantee. Local Docker is unavailable, but GitHub Actions run 49871553684 successfully built the existing Dockerfile at candidate 8034b40d889a9a9fb6ed06fd7e7276617c3c8449. The image was not pushed or deployed. This proves build completion at that dependency resolution, not runtime readiness or reproducibility of future unpinned dependencies.

## Migration scope and order

Only the following versioned candidate migrations are release inputs. The older foundation already exists in production. Files under database-tests and standalone foundation SQL files are test fixtures, not deployment inputs.

1. 20261215030450_kishin_square_orders.sql
2. 20261215215716_kishin_square_partial_refunds.sql
3. 20261216030611_kishin_paypal_funding.sql
4. 20261216032726_kishin_paypal_partial_refunds.sql
5. 20261216035734_kishin_closure_write_guard.sql
6. 20261216041216_kishin_paypal_creation_claim.sql
7. 20261216042238_kishin_square_creation_claim.sql
8. 20261216043106_kishin_unpaid_terminal_orders.sql
9. 20261216045338_kishin_legacy_refund_receipts.sql

Remote migration history includes earlier versions not stored in this checkout. Do not run a blanket database push or repair/delete history to make it match. Choose one reviewed migration mechanism, preserve remote history, record the actual applied versions and source hashes, and verify each result. Confirm transaction/error behavior before applying DDL; stop on any error rather than retrying an uncertain partial application.

The disposable upgrade rehearsal starts with the verified production policy schema, fictional customer content and pending/paid/refunded PayPal records. It compares seeded profiles, memories, conversations, messages, preview balances/ledger and live orders/balances/events/refunds before and after all migrations, verifies receipt backfill, and exercises legacy full-refund calls followed by current reconciliation. New metadata fields are intentionally excluded from the unchanged-field comparison. Auth, storage and the complete production dataset are not cloned. This is synthetic preservation evidence, not a customer-data backup or production restore test.

## Recovery copy and restore rehearsal

GitHub Actions run [49930318256](https://github.com/gothbiotch420-stack/AstrBot/actions/runs/49930318256) passed the pre-migration archive rehearsal at `9f3a4b9`. PostgreSQL 17 wrote a custom-format `pg_dump` archive and restored it in a single transaction into an empty database in the disposable fixture cluster. The rehearsal verified all eleven seeded table projections, row security on messages, and server-only refund execution. The fixture databases share their synthetic roles. Production Supabase role setup, managed Auth configuration and actual customer records require separate recovery verification.

For the live recovery copy, use an owner-controlled encrypted destination outside the repository. Include the application schema and rows, Auth identity data needed by the customer tables, and the existing migration history. Keep the database password in an interactive terminal prompt. Use the connection details from the project's **Connect** panel and its trusted TLS root certificate with `verify-full`. The Mac already has PostgreSQL 17.12 client tools. Supabase recommends manual backups for Free projects. [Supabase backup guidance](https://supabase.com/docs/guides/platform/backups) · [Connection and certificate guidance](https://supabase.com/docs/guides/database/connecting-to-postgres)

Check archive readability with `pg_restore --list`, record a SHA-256 checksum, and verify recoverability in a separate protected environment with the required roles and extensions. An archive listing establishes readability. A restore establishes recoverability. The live project reported zero Storage buckets and objects during this check. Recheck storage before taking the backup and handle any newly uploaded objects separately. Keep Auth data, password hashes and session data inside the protected recovery location.

On December 16, 2026 the owner saved a live, encrypted recovery copy outside Git on the Mac. On December 17 the local verifier matched the archive checksum and restored the archive in a single transaction into an encrypted disposable PostgreSQL 17 database with a private Unix socket. The verifier read the restored Auth identities, customer profiles, messages, payment orders and migration history, and checked row security on the selected customer and order tables. The original image was mounted read-only. The archive omitted the routine-only `kishin_private` schema. The rehearsal supplied the exact `customer_open()` definition verified against production and applied the account-closure policy that calls it. Future recovery captures should include `kishin_private` directly.

The local restore remapped owners, skipped production grants, and exercised database records and schema. A full Supabase service recovery also needs managed Auth configuration, project roles and grants, and service settings. The recovery image and its passphrase stay with the owner.

## Before any production write

- Freeze a reviewed candidate commit and migration hashes. Confirm the live commit, workspace, free plan, disabled auto-deploy and migration history again.
- Confirm free build capacity before triggering a build. Stop if completing the rollout would require a paid plan, paid build option or overage.
- Retain the owner-controlled encrypted recovery copy and the passing December 17 restore evidence. Recheck whether production changes since capture require a fresh copy before migration. Keep credentials and customer exports in the owner’s protected destination.
- Preserve the passing full 20-scenario native evidence from GitHub run 49871553684 (25.987 seconds). Rerun relevant checks if the candidate changes; the earlier owner-run 18-test result stays recorded as historical evidence.
- Keep KISHIN_LIVE_CHECKOUT off and retain all unapproved release gates as unapproved. Keep public registration private and do not advertise checkout. Do not remove credentials needed for read-only reconciliation.
- Verify all four payment methods, actual merchant/service eligibility, callback delivery, account/session/privacy flows, policy approval and sustainable free inference capacity before commercial activation. Synthetic tests and an Apple Pay domain verification do not replace these checks.

## Staged rollout

1. Complete code/schema review, backup/restore preparation and container-build verification. Recheck affected schema constraints, functions and permissions; stop if production has drifted.
2. Apply only the reviewed migration sequence with bounded lock/statement timeouts and stop-on-error behavior. Free Render services do not provide the paid pre-deploy-command mechanism; do not change plans to obtain it. Verify history, constraints, RLS, grants and aggregate ledger invariants after each migration. Do not replay customer records or reset balances/quotas.
3. Deploy the exact reviewed code commit manually to the existing free service, with checkout still disabled. Do not switch service type, add disks/workers/databases, enable auto-deploy or provision paid resources. Monitor the specific deployment through a live state; a successful trigger is not a successful rollout.
4. Verify /health, root and owner/customer separation, static assets, session restoration, memory, export file contents and controlled recovery flows. /health is a liveness check, not proof of database, Auth, AI or payment readiness. Test deletion only with an explicitly designated disposable identity and the owner's action-time confirmation before processing it.
5. Configure protected provider credentials and webhook signing values through an approved secret workflow. Obtain any necessary action-time approval for new access/credential transmission or merchant agreements. Never paste secrets into code, logs, chat or this document. The Apple Pay production domain is already verified; do not repeat its agreement step.
6. Verify signed callbacks and account isolation with controlled identities. Any real charge or refund transfer needs separate explicit authorization; none is authorized by this plan. Confirm actual PayPal, Venmo, Cash App Pay and Apple Pay acceptance and credit reconciliation, including interrupted returns.
7. Measure free AI usage within the current cap and finish remaining frozen experiment/account/policy evidence. Do not reset usage or increase the cap as a substitute for capacity measurement. Enable commercial checkout only after all required gates independently pass, within the owner's existing launch authorization.

## Incident and rollback behavior

Pause new sales with the master checkout gate while keeping protected verification credentials and callbacks available. Preserve uncertain intents, evidence, receipts, balances and customer records. Capture the failing deployment ID and safe diagnostic information without secrets.

Before any new production payment activity, the previous application may be an emergency fallback only after verifying compatibility with the expanded database and keeping all checkout paths disabled. The legacy refund bridge prevents older full-refund calls from bypassing the new receipt ledgers; the rehearsal covers repeated recovery without duplicate deductions. This does not make the old app equivalent to the new one.

Once Square or other new payment flows have accepted real activity, use a compatible retained candidate or a reviewed forward fix. The old production app lacks the new Square callback and recovery paths and must not be presented as a complete post-launch rollback target. Provider retries are bounded and are not a durable incident queue.

An application rollback does not reverse database migrations or external payment activity. Keep the expanded schema and retained ledgers; do not drop receipt tables, erase migration history, restore an old database over newer customer writes or remove safety constraints to make old code work. Verify whether the selected Render build artifact is still retained and how its environment settings will be restored. Recheck master gate and auto-deploy after the rollback. Verify the resulting deployment and reconciliation before resuming anything.

## References

- https://render.com/docs/deploys.md
- https://render.com/docs/health-checks.md
- https://render.com/docs/rollbacks.md
- https://supabase.com/docs/guides/database/functions
