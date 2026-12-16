# Disposable database tests

Run `npm ci --ignore-scripts` and `npm test` in this directory with Node.js 24. On the configured Mac, `DatabaseTests.command` at the repository root runs the installed test harness.

The wallet tests use a mocked SDK and API to verify consent, account changes, duplicate callbacks, transient payment tokens and pending-payment recovery. They do not contact Square or prove that a real wallet is eligible on a device.

Every SQL suite gets a new in-memory PGlite database. The runner has no production URL, credentials, network client, or payment SDK. It executes the repository's SQL against synthetic users and verifies that user rows and model-attempt rows are absent after rollback. PGlite is pinned in package.json and package-lock.json.

The base fixture was assembled from read-only schema metadata for the existing customer tables and two existing credit functions. The closure fixture contains the existing closure routines and restrictive account-closure policies. Neither fixture contains customer records or secrets. These are test fixtures, not migrations or backups. Do not apply them to Supabase.

The auth.users table and auth.uid function are minimal local stand-ins. Setting auth.users.deleted_at in the closure test emulates the result of the admin Auth API. It does not test the API, email delivery, passwords, JWT signature validation, refresh tokens, or browser sessions.

The ten suites cover customer row isolation, settlement idempotency, live spending and refund reconciliation, export isolation, quota exhaustion, preview spending, closure behavior, Square order/refund reconciliation, cumulative partial refunds, batch rollback and migration of old full-refund records. The embedded database uses a single connection, so simultaneous transaction behavior still requires a separate PostgreSQL integration test.

The base fixtures are deliberately versioned. When production schema or repository migrations change, review the snapshots against the actual schema before relying on these results.
