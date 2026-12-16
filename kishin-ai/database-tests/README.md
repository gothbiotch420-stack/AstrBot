# Disposable database tests

Run `npm ci --ignore-scripts` and `npm test` in this directory with Node.js 24. On the configured Mac, `DatabaseTests.command` at the repository root runs the installed test harness.

The wallet tests use a mocked SDK and API to verify consent, account changes, duplicate callbacks, transient payment tokens and pending-payment recovery. They do not contact Square or prove that a real wallet is eligible on a device.

Every SQL suite gets a new in-memory PGlite database. The runner has no production URL, credentials, network client, or payment SDK. It executes the repository's SQL against synthetic users and verifies that user rows and model-attempt rows are absent after rollback. PGlite is pinned in package.json and package-lock.json.

The base fixture was assembled from read-only schema metadata for the existing customer tables and two existing credit functions. The closure fixture contains the existing closure routines and restrictive account-closure policies. Neither fixture contains customer records or secrets. These are test fixtures, not migrations or backups. Do not apply them to Supabase.

The auth.users table and auth.uid function are minimal local stand-ins. Setting auth.users.deleted_at in the closure test emulates the result of the admin Auth API. It does not test the API, email delivery, passwords, JWT signature validation, refresh tokens, or browser sessions.

The eighteen suites cover customer row isolation, settlement idempotency, live spending and refund reconciliation, export isolation, quota exhaustion, preview spending, closure behavior and insertion guards, Square and PayPal order/refund reconciliation, cumulative partial refunds, batch rollback, migration of old full-refund records, one-time creation claims, durable unpaid terminal evidence and a production-shaped upgrade/rollback rehearsal. The rehearsal starts before candidate migrations, checks preservation of synthetic existing customer/financial fields and exercises legacy/current refund compatibility. The embedded database uses a single connection, so simultaneous transaction behavior still requires a separate PostgreSQL integration test.

The base fixtures are deliberately versioned. When production schema or repository migrations change, review the snapshots against the actual schema before relying on these results.

## Native PostgreSQL concurrency checks

`NativeDatabaseTests.command` now prepares twenty scenarios using PostgreSQL 17 binaries: ten each for Square and PayPal, including competing creation claims, terminal-evidence-versus-settlement races and legacy/current refund races. Use `NativeDatabaseTests.command --legacy-refunds-only` to select only the two newly added compatibility races. On this Mac it looks for `../work/postgres17/Postgres.app/Contents/Versions/17/bin`. An existing PostgreSQL 17 installation can be selected with `--pg-bin /absolute/path/to/bin`. The script needs only Python's standard library and the `initdb`, `pg_ctl` and `psql` programs.

The harness creates a private temporary cluster under `/tmp`, disables TCP, rejects host authentication, and uses a Unix socket inside a directory accessible only to its owner. It accepts no database URL or production credential. It verifies the server's major version and imports the same synthetic schema/migration list as the embedded harness. The server is stopped and its temporary fixture files removed at completion.

Each scenario starts eight independent clients, holds acquired locks briefly and checks `pg_stat_activity` for an actual overlapping lock wait. The scenarios cover duplicate settlement, competing spends of one remaining credit, duplicate early refunds, competing partial refunds, and refund-versus-spend races. These tests establish only those local transaction invariants. They do not test Supabase Auth, network delivery, production configuration or payment-provider behavior.

The intended Mac dependency is the official Postgres.app 2.9.7 PostgreSQL 17 distribution at https://github.com/PostgresApp/PostgresApp/releases/download/v2.9.7/Postgres-2.9.7-17.dmg. Its release metadata lists SHA-256 `e1f45cf63f2dfc4120e9ef3caae7ffe70dade56d54b9f0e00235dce347f847c9`. Verify a complete download before using it. Binaries and temporary test data stay outside this repository.

On the configured Mac, the download checksum and the complete extracted bundle's `codesign --verify --deep --strict` check passed, and `postgres --version` reports 17.12. The agent's execution environment rejects PostgreSQL's `shmget` call with `Operation not permitted` during initialization, so no concurrency scenario has run there. Run the command from normal macOS Terminal without changing system or application security settings. Record the actual result before treating this gate as passed.

The owner supplied the complete normal Terminal result for the preceding eighteen scenarios: all passed in 24.169 seconds, nine each for Square and PayPal. This validates the harness at development commit b69050ffd281ba58c7f77f8df4506d421f1c8c4c, including duplicate settlement/refunds, competing partial refunds, one-credit spending, refund-versus-spend, creation claims, closure-versus-checkout/content and terminal-evidence-versus-settlement races. Every scenario requires an observed lock wait with eight independent clients. The earlier five Square scenarios also passed in 7.422 seconds on their preceding candidate. These are owner-run results, not native execution inside the restricted agent environment.

Closure-versus-checkout tests require only one operation category to succeed. Closure-versus-memory tests verify that later writes are refused and synthetic completion removes earlier content. Auth deletion is emulated solely inside the disposable fixture. This evidence covers the named synthetic invariants; actual Supabase Auth, provider delivery/acceptance, production migration and capacity checks remain separate.

GitHub Actions run 49871553684 verified the full twenty-scenario suite at development commit 8034b40d889a9a9fb6ed06fd7e7276617c3c8449: all passed in 25.987 seconds, including both new legacy/current refund races and the compatibility migration. This ran as an unprivileged PostgreSQL user in a disposable Debian container using PostgreSQL 17, with TCP disabled. The preceding eighteen-test owner result remains recorded for its tested candidate. The production policy fixture is schema-only metadata; it contains no customer rows or credentials and must never be applied to Supabase.

## Hosted development checks

The KISHIN offline regression workflow runs on the public development and production branches and pull requests into production. It runs all Python tests, checks customer script markup, executes the mocked browser and disposable SQL suites with Node.js 24, and runs the native PostgreSQL 17 harness in an isolated container. Application or workflow changes also trigger a build of the existing Dockerfile after the tests pass. Documentation-only changes skip that build. These jobs use standard public-repository runners, read-only repository permissions and no deployment/provider secrets. They do not push images, upload artifacts, deploy, or contact the live database. A successful run is synthetic code/build evidence; provider, Auth, capacity and production recovery checks remain separate.
