# KISHIN AI controlled beta → paid launch gates

Snapshot: 2026-12-11. Existing Render free service, Supabase project, active persona version 15. No real payments activated.

## Evidence and gates

- [x] Existing Render deployment is live; production source branch is `kishin-ai`. Automatic deployment is off.
- [x] Supabase public customer tables have RLS and the credit mutation RPCs are restricted to the server role.
- [x] Square sandbox: one verified order. PayPal sandbox: three pending orders, not counted as verified. Live payment ledger: zero orders.
- [x] Durable model-attempt reservation deployed to the database. Twenty reservations succeeded in a rollback-only test; the twenty-first was denied. No test rows persisted; anonymous and authenticated callers cannot invoke the RPC.
- [x] App-side fail-closed reservation candidate and four offline tests: denied, unavailable, malformed response, repeated failed network attempts.
- [ ] Deploy the candidate only after tracking the existing process allowance; do not reset or bypass the experiment allowance. Retain the existing local throttle. Verify /health and owner/customer access after deployment.
- [ ] Finish the frozen retrieval experiment (22/30 scored at audit; eight remaining) under the existing rubric, rotating order and available quota. No changes to frozen snapshots or scoring.
- [ ] Run a second-account RLS isolation test and registration/confirmation/password-recovery/session-restore tests, using controlled test accounts only.
- [ ] Publish clear AI identity, privacy/retention, memory controls, age requirement, support/refund and credit availability information before opening registration.
- [ ] Verify merchant eligibility for the actual companion service and each payment method. Do not use personal transfers or sandbox credentials in production.
- [ ] Create a distinct live checkout ledger/credit namespace; reconcile sandbox test credits without treating them as purchased funds. Never trust a browser payment result.
- [ ] Verify provider server-side order ownership, amount, currency, capture status, idempotency and refund handling. Test failure, cancel, duplicate callback, mismatched amount and cross-account access.
- [ ] Prove sufficient inference capacity per sold package; maintain a zero-paid-fallback policy. The 20-attempt cap is an application safeguard, not a guarantee of provider free-tier availability or commercial viability.
- [ ] Only then enable controlled onboarding, a small beta, and live checkout. Keep owner kill switches and rollback available.

Current prices remain the existing proposed packs (25/$4.99, 75/$9.99, 200/$19.99, 500/$39.99). Do not offer them as available purchases until capacity and provider eligibility are verified.

## No-cost test commands

```sh
python -m py_compile kishin-ai/start-preview.py
python kishin-ai/test_launch_budget.py
```

The test suite uses no AI calls, credentials, or payments. The SQL is already applied to the existing project; do not reapply it there.


## Local verification on December 14, 2026 (America/Chicago)

Local branch `local/mac-development` has unpublished changes. Production settings and customer rows were not modified.

- The expanded Python suite passes 89 tests on Python 3.12 and 3.15 using mocked provider and identity calls. This covers password reset validation, refresh rotation, expired sessions, recovery throttling, owner-only registration, customer export/deletion ownership, and sandbox capture authorization.
- Read-only production catalog checks found RLS enabled on every public table. Internal kishin functions deny execution to anon and authenticated roles. Account closure policies are restrictive. Column grants permit the intended profile and memory changes while credit mutations remain server-only.
- `test_readonly_customer_isolation.sql` passed on the existing database with two existing profile identities. Each identity could read its own profile and no other user's rows across eight customer tables. This is database-role simulation, not a browser sign-in test.
- Render remains on the free runtime plan with automatic deployment off. The live health endpoint returned HTTP 200.
- The application budget RPC reports a service-wide limit of 20 model attempts per rolling 24 hours. No model calls or quota resets were made by this audit. This allowance does not establish capacity for the proposed paid packages.
- Render's service-level environment variable name list contains sandbox provider variables and no PAYPAL_LIVE variables or live-release approval flags. Linked environment groups are not included in that list, so absence from it alone is not definitive evidence about effective configuration.
- Supabase's advisor reports leaked-password protection disabled. Supabase documents this feature as requiring Pro or above. No paid upgrade was enabled. Existing application password length checks remain in place. See https://supabase.com/docs/guides/auth/password-security and https://supabase.com/docs/guides/database/database-linter?lint=0008_rls_enabled_no_policy for the advisor documentation.

Remaining launch evidence includes browser-based confirmation/recovery/session flows using controlled accounts, the frozen retrieval experiment, live merchant approval, verified webhook and fulfillment integration, capacity measurements within the existing allowance, and reviewed policy publication. No local test result authorizes commercial checkout.


## Controlled owner inference checks on December 14, 2026 (America/Chicago)

Two synthetic owner tests successfully returned responses through Cloudflare. The music question used 1,273 input tokens and 21 output tokens. A request for distraction without advice used 1,153 input tokens and 32 output tokens and returned a relevant hypothetical without advice. Both used `@cf/meta/llama-3.1-8b-instruct-fast`. The durable daily attempt balance changed from 20 to 18. These owner tests do not debit customer credits. Neither test reply was approved as a new personality example.

After the dashboard chart finished loading, the selected Cloudflare account showed 5.39k neurons over the last 30 days for the same model. The daily counter still showed zero during observation. The initial empty chart was not sufficient evidence of no historical usage. No measured daily neuron delta was available, and historical aggregate usage cannot establish neurons per reply.

The current model ID produced successful API responses despite inconsistent model-catalog URLs. Do not change it solely because a documentation URL redirects. No inference limit, billing setting, deployment, or checkout flag was changed by these tests. The two short samples establish connectivity and basic conversational behavior, not long-conversation capacity or commercial readiness.


## Chat delivery and capacity preparation

The local regression suite now passes 104 tests on Python 3.12 and Python 3.15. Twelve additional dispatcher tests cover no debit after unavailable capacity, provider failure or rejected replies; separate trial/live ledgers; zero-credit rejection; memory opt-out; scoped memory retrieval; ordered and bounded conversation history; unowned conversation denial; and suspended-account denial. These storage and provider dependencies are mocked. The history test verifies request composition, not real long-conversation personality consistency.

A third synthetic live owner test asked whether the speaker was the actual human or an AI. The reply explicitly identified itself as KISHIN Kijo's AI counterpart. The durable allowance had 17 attempts left afterward. No test reply was approved into personality examples.

Local source now uses one MODEL_ATTEMPT_LIMIT constant, unchanged at 20. The database status must report an identical integer limit or the application denies requests. Tests cover disagreement, malformed limits, and retaining the database's remaining allowance after a process restart or a future coordinated limit change. The owner capability text was corrected so it no longer claims restarting replenishes the durable budget. Neither source changes nor a higher limit have been deployed. A future increase requires matched application/database settings and measured provider capacity; never delete attempt records to make room.


## Square verification and disposable SQL coverage

The local Python suite passes 112 tests on Python 3.12 and Python 3.15. The new square_verification.py module validates server-fetched completed payments against stored customer references, package amounts, USD currency, location and merchant. It rejects cash/external evidence, pending or failed payments, mismatched amounts, refunded payments and malformed identifiers. Its raw-body HMAC verifier checks the exact registered notification URL and body. It has no transport, charging, settlement or HTTP route and is not an end-to-end Square integration.

Seven SQL suites passed in disposable in-memory PGlite databases. They execute the ledger, refund, export, isolation, model allowance and account-closure SQL using synthetic identities. The fixture includes schema metadata and existing closure routine definitions without customer rows or secrets. Tests verify no fixture users or model attempts remain after rollback. The closure test emulates Supabase admin soft deletion through a local deleted_at field, and does not prove real email or Auth API behavior. PGlite's single connection does not prove concurrent transaction behavior.

Square production remains unfinished. The current live ledger only accepts PayPal. Square reservation, capture binding, idempotent settlement, refund/webhook reconciliation, production credentials and merchant eligibility still require implementation/integration verification. Apple Pay also needs production domain registration. No Square production requests were made. Node.js was installed only for local testing from the official distribution after checksum verification, and PGlite was pinned from the package registry. No paid service was provisioned.

References used for the verifier are https://developer.squareup.com/reference/square/objects/Payment and https://developer.squareup.com/docs/webhooks/step3validate. Apple Pay deployment guidance is https://developer.squareup.com/docs/web-payments/apple-pay. The embedded database API is documented at https://pglite.dev/docs/.


## Square backend and incremental migration candidate

The local candidate now passes 140 Python tests on both Python 3.12 and Python 3.15, plus eight disposable SQL suites. Square backend routes reserve customer-owned intents with merchant, location and policy acceptance before a gated create request. Completed payments are independently retrieved and verified before settling credits. Read-only recovery stays available when sales are paused, and callbacks require a valid raw-body signature.

The incremental migration supports Square in the live ledger and prevents PayPal from reusing a Square intent. It extends identifier bounds and adds atomic full-refund reconciliation when refund arrives before completion, without making refunded credits temporarily spendable between RPCs. It was created with the verified official Supabase CLI and tested only in PGlite. No production migration, environment change, real payment, refund, or model call was made in this work round.

The candidate includes authenticated live_square_status/pay/recover actions and /webhooks/square. Production wallet UI and SDK integration, Apple Pay domain registration, eligible production credentials, merchant eligibility, actual provider callbacks, partial-refund support, concurrent PostgreSQL verification, and real account/email flows remain incomplete. KISHIN_SQUARE_APPROVED and all release switches must stay disabled. Square setup details are in square-live-setup.md. These local results do not authorize commercial checkout.

## Customer wallet candidate on December 15, 2026 (America/Chicago)

The local candidate adds customer Apple Pay and Cash App Pay controls, gated by authenticated server availability. Apple Pay tokenization precedes asynchronous verification and server submission. Buyer-verification tokens are forwarded only to Square, not saved in the credit ledger. Pending requests are scoped to the signed-in customer and can be checked without starting another payment. Prepared requests can be cancelled, and duplicate or stale wallet callbacks cannot charge again. Sandbox application IDs are rejected by the production setup.

The offline customer preview now matches the server's owner-panel stripping and serves the wallet asset under its existing network-blocking policy. Browser navigation showed the public profile and credits panels without owner controls or console errors. No provider SDK was loaded in that offline check.

The wallet tests use a mocked SDK and API. Real wallet authorization, provider callbacks, terminal-failure/abandoned-order recovery, partial refunds, production Venmo, concurrent PostgreSQL testing, email confirmation/recovery, and measured inference capacity still require completion. Production deployment, database schema, customer records, prices, service plans, and checkout switches were not changed. The application is not approved for commercial checkout.

Verification passed with 143 Python tests on Python 3.12 and Python 3.15, 13 wallet/JavaScript tests, and eight disposable SQL suites. Ruff passes on the six changed formatted Python modules. The legacy start-preview.py retains its 430 pre-existing Ruff findings; this change adds none. No container build or real payment was performed.

## Controlled account browser checks on December 15, 2026

The user-controlled test email has one Auth account with email confirmation recorded. A registration submission returned the generic success message, but that alone does not establish a newly created identity. An earlier attempt was rejected after owner authentication expired. The development candidate now gives explicit instructions to reload /owner and sign in again when private registration lacks owner authentication.

After privately completing recovery and sign-in, the user-controlled account showed one preview credit. Its customer session restored after navigation from /owner to / and again after reload. The public page displayed no owner navigation. The memory preference saved as enabled, survived reload, and was restored to its original disabled state. No synthetic memory was added and no AI message was sent.

The export action reported 'Your data export is ready' without a browser console error. Browser automation could not capture the download event, so downloaded-file contents and delivery remain unverified. Public Credits showed private testing only, with no live checkout controls. The account was left signed in. No account deletion, payment, credit debit, production deployment or schema change was performed. The reset email and new password were handled privately by the user; old-session revocation and a second browser identity remain unverified.

## Terminal payment recovery candidate

Read-only Square recovery now distinguishes independently verified FAILED and CANCELED payments from unknown outcomes. Only a matching pending customer order with verified provider payment, merchant/location and exact USD package amounts receives an explicit terminal retry response. Terminal verification returns no settlement fields. A terminal provider status conflicting with a settled local order is rejected. Signed terminal webhooks bind a previously unknown provider ID without crediting the account; repeated callbacks remain harmless.

The browser clears its pending marker only for a terminal response matching its request UUID, destroys old widgets and permits a fresh prepared intent. Unknown, pending, malformed or mismatched responses retain the pending payment. No cancellation, refund, charging endpoint or database migration was added. Unknown unbound outcomes, provider integration checks and the other documented launch gates remain incomplete. No production settings or data were changed.

Verification passed with 151 Python tests on both Python 3.12 and Python 3.15, 15 mocked wallet/JavaScript tests, and the existing eight disposable SQL suites. Ruff passes on all four changed Python modules. These are local tests, not production payment evidence.

## Square console inspection on December 15, 2026

After the user privately signed in, the existing KISHIN AI application and its production credentials section were visible. The access token remained masked and was not copied, replaced or transmitted. A production main location was listed. This does not establish approval for the actual AI companion service.

In Production mode, Apple Pay Web showed no registered domains, and Webhook subscriptions showed no existing subscriptions. The live HTTPS domain-association URL returned HTTP 200 with 9,098 bytes, exactly matching the repository file (SHA-256 f092f3f0d8dc78157f2470440f9c3417483482e1ba8d260c4a8c0e1fc9a92591). That verifies file availability, not Apple's domain approval or agreement acceptance. Registration awaits explicit user confirmation because it accepts Apple's Web Merchant Terms and authorizes a production payment domain.

No domain, webhook subscription, credential, seller setting, service plan or checkout switch was changed during this inspection. Production webhooks must wait for a verified deployed handler and protected signing-key configuration. Documentation: https://developer.squareup.com/docs/web-payments/apple-pay and https://developer.apple.com/apple-pay/terms/apple-pay-web/.

## Approved production Apple Pay domain registration

On December 15, the owner explicitly approved registering kishin-ai.onrender.com for production Apple Pay, including the stated acceptance of Apple's Web Merchant Terms, while keeping checkout disabled. The current verification file downloaded from Square matched the repository and live file exactly (9,098 bytes and the SHA-256 recorded above). After submitting Verify in the existing KISHIN AI application's Production Apple Pay Web settings, the console listed kishin-ai.onrender.com with status Verified.

This completes domain registration only. No payment was initiated, no token was copied or replaced, no production code/schema/environment variable was changed, and commercial checkout remains disabled. Payment notifications, protected production configuration, real wallet/provider integration tests, merchant/service eligibility, capacity and the other launch gates remain incomplete.

## Multiple and partial refund candidate

The candidate retrieves each Square refund independently, verifies its payment/merchant/location/USD linkage, and checks that completed receipt amounts equal the provider's refunded total. A bounded snapshot is reconciled through one transaction, including refunds received before payment completion. Duplicate and reordered receipts are idempotent, over-refunds are rejected, and invalid batches roll back all their effects. Pending or failed refunds do not cause credit deductions.

The incremental migration adds a server-only RLS-protected receipt table, preserves earlier full Square refund records, maintains owner aggregate totals, and includes individual receipts in account exports. Credit deductions use cumulative proportional amounts rounded down for partial refunds; full refunds account for the whole package. Spent-credit shortfalls are recorded without a negative balance. The rounding rule is an implementation choice prepared for review in launch-policies-draft.md before final commercial policy publication.

Refund recovery shows the remaining purchased balance and retires stale payment widgets. Browser pending state is cleared only by a response bound to the original request UUID. Passed 156 Python tests on Python 3.12 and Python 3.15, 17 mocked wallet/JavaScript tests and 10 PGlite SQL suites, including old-refund migration and transactional rollback. Ruff passes on all four changed Python modules. PGlite remains single-connection and does not establish concurrent PostgreSQL behavior. No production migration, provider request, payment/refund transfer, customer data change, quota reset or checkout activation occurred.

## Native concurrency harness prepared

The refund candidate was recovered after the Mac reconnected and saved to the development branch. Five native PostgreSQL scenarios are now prepared for duplicate settlement, one-credit spending races, duplicate early refunds, competing partial refunds and refund-versus-spend races. Each starts eight independent clients and requires an observed PostgreSQL lock wait. The embedded and native harnesses share a versioned schema-file list. Existing 17 wallet tests and 10 embedded SQL suites passed after that list was shared.

Official Postgres.app 2.9.7 PostgreSQL 17 binaries were downloaded into the workspace's work directory. The 119,766,608-byte archive matched the publisher's SHA-256 e1f45cf63f2dfc4120e9ef3caae7ffe70dade56d54b9f0e00235dce347f847c9. The execution environment could not mount the disk image. Official 7-Zip 26.06 (archive SHA-256 b6f17920b4240940461dac8ef4009891881ac44d2a5ead625ede2ec8472185dd) extracted it; seven omitted in-bundle symlinks and forty original code-signing attributes were restored from archive metadata. The complete bundle then passed codesign --verify --deep --strict. spctl assessment returned an internal Code Signing subsystem error, so app-level assessment was unavailable. The CLI reports PostgreSQL 17.12.

Native initialization was blocked by shmget returning Operation not permitted in the agent execution environment. A file-backed-memory configuration probe produced the same result. No security settings were changed. Zero native concurrency tests ran; this gate remains unverified. NativeDatabaseTests.command is ready for a manual run in normal Terminal. It uses a private temporary Unix-socket cluster, accepts no production URL, disables TCP and stops/removes its synthetic fixture at completion. No production settings, data, service plan or checkout state changed.

## Native concurrency result from the owner's Terminal

The owner supplied the complete Terminal result: all five native PostgreSQL scenarios passed in 7.422 seconds. This covers competing partial refunds, duplicate early refunds, duplicate settlement, one-credit spending races and refund-versus-spend races. Each scenario's harness requires an observed lock wait with eight independent connections. This is an owner-run result, not an execution inside the restricted agent environment. It verifies those five synthetic transaction invariants on PostgreSQL 17.12; it does not prove provider callbacks, production migration safety, every possible interleaving or Supabase Auth behavior.

## PayPal and Venmo redirect candidate

The candidate now stores the policy acknowledgment, expected seller and selected funding source before creating a one-time PayPal order. A new server-only reservation RPC rejects changed sellers, changed funding methods, cross-account retries and closing accounts. The production adapter explicitly names the seller and requests PayPal or Venmo without vaulting. Venmo requires the separate KISHIN_VENMO_APPROVED gate in addition to all existing checkout gates. This migration remains local and has not been applied to production.

Customer checkout now uses an external component with account-scoped pending intents, saved before provider creation. Timeouts, untrusted redirects, account changes and mismatched completion responses preserve uncertain payments instead of permitting another purchase. Legacy pending identifiers remain recoverable through authenticated server verification. Paused sales still allow read-only verification of completed payments. Square preparation and pending PayPal purchases block one another. No additional dependency or provider SDK was added.

Validation passed: 161 Python tests on Python 3.12 and 3.15, 26 mocked browser-component tests, 11 disposable PGlite SQL suites, and targeted Ruff checks. An obsolete source-text assertion for the former inline checkout controls was removed; behavioral component tests cover pending payments and consent. The owner's earlier five native tests cover the preceding Square ledger candidate, not concurrency of this new PayPal reservation RPC. Real Venmo approval/return behavior, merchant eligibility, production callbacks and credentials remain unverified. Unknown or expired unpaid orders still require safe resolution work; PayPal multiple/partial refunds also remain incomplete. No live provider requests, production migrations, customer-data changes, charges, refunds, paid services or commercial checkout activation occurred.

PayPal reference documentation: https://developer.paypal.com/whats-an-order/ and https://developer.paypal.com/api/orders/v2/definitions/venmo_wallet_experience_context/.

## PayPal multiple and partial refund candidate

The development candidate now handles signed PAYMENT.CAPTURE.REFUNDED notifications, owner-selected completed receipts, delayed capture-completion notifications after refunds, and customer payment recovery while sales are paused. Provider URLs in notifications are never followed. A fixed capture GET establishes the order identity; the order GET verifies seller, local customer intent, package, USD amount and capture. Every completed refund in the bounded order snapshot is then fetched independently and linked to that capture. Receipt totals must agree with the latest available cumulative refund amount and partial/full capture state. Missing, pending, inconsistent or oversized snapshots cannot change credits. Pending/failed/cancelled receipts are excluded from the completed total.

The local-only migration 20261216032726_kishin_paypal_partial_refunds.sql adds server-only RLS-protected PayPal receipt records, preserves earlier full refunds, and reconciles a whole verified snapshot under one order lock. It uses cumulative proportional revocation rounded down, records spent-credit shortfalls, rejects over-refunds and repeated identifiers with changed bindings, and includes receipts in isolated customer exports while retaining Square exports. An early refund settles and deducts credits in the same transaction. Provider GETs and signature checks remain available when new sales are disabled. No refund initiation endpoint was added; the older standalone full-refund verifier remains compatible but the owner route now uses the snapshot verifier.

Validation passed: 171 Python tests on Python 3.12 and Python 3.15, 26 mocked checkout component tests, 13 disposable SQL suites, targeted Ruff, Python compilation and diff checks. The SQL tests cover duplicate/reordered receipts, partial-to-full totals, full batch rollback, shortfalls, export isolation, restricted privileges and legacy full-refund backfill. No live PayPal or Venmo API call, transfer, production migration, customer-data mutation, deployment or checkout activation occurred. Real provider snapshot fields/delivery still require integration evidence; unsupported or incomplete responses fail closed rather than granting credits.

NativeDatabaseTests.command now prepares ten concurrency scenarios, five each for Square and PayPal, with eight connections and an observed lock wait for every scenario. PayPal fixtures use distinct provider order and capture IDs. The earlier owner-run five Square scenarios passed; the new PayPal scenarios and combined schema remain unverified natively until a fresh normal Terminal run. The restricted agent environment's PostgreSQL initialization limitation is unchanged, and no security settings were changed or retried.

Reference documentation: https://developer.paypal.com/api/orders/v2/definitions/payment_collection, https://developer.paypal.com/api/payments/v2/refunds-get and https://developer.paypal.com/api/payments/v2/captures-get. Remaining launch gates include abandoned/unknown payment outcomes, production merchant eligibility and protected configuration, real callbacks and all four payment methods, account/privacy flows, final policies and measured free inference capacity. Checkout remains disabled.

## Existing PayPal approval recovery candidate

The customer checkout now offers Check or resume existing payment for a saved intent. The authenticated server uses a GET for its existing provider order and verifies the local UUID, customer, policy acceptance, expected seller, fixed package and USD amount. It can return the original verified approval link only while current release/account/method gates allow it. The browser additionally requires current final-sale consent and validates the PayPal URL before redirecting. Recovery never creates a replacement provider order or initiates capture. APPROVED prompts the customer to explicitly complete the existing payment; completed/refunded payments use read-only reconciliation even while sales are paused.

A provider-verified VOIDED order releases only its matching browser pending intent, provided no captured payment, refund, authorization or conflicting local settlement is present. A missing database/provider record, unbound provider identity, timeout, unknown state, changed account or mismatched response cannot authorize another purchase. Closing the PayPal window or returning via a cancel link is not terminal evidence. These uncertain outcomes remain blocked for investigation; no age-based or 404-based clearing was introduced. Existing unbound/expired outcomes therefore remain a launch limitation.

Revoking KISHIN_VENMO_APPROVED now also blocks a new capture on an already created Venmo order; completed-payment verification remains available. No schema migration or dependency was added. Passed 180 Python tests on Python 3.12 and Python 3.15, 32 mocked checkout component tests, targeted Ruff, Python compilation and diff checks. The preceding 13 SQL suites remain unchanged; native PayPal concurrency evidence is still awaiting the owner's Terminal result. No production code/configuration/schema, customer record, live provider request, charge, refund, expense or checkout activation occurred.

PayPal order-state reference: https://developer.paypal.com/api/orders/v2/definitions/order_status/.

## Customer export and deletion-request UI validation

The development candidate now checks the returned export format and authenticated account UUID before constructing a JSON file. A changed account or session while the request is outstanding prevents downloading stale customer data. The download anchor is attached to the document, removed after use, and its temporary object URL is released after a download grace period or immediately on an error. The UI accurately reports that a download was requested rather than claiming a saved file was verified. Synthetic tests parse the actual generated Blob bytes, preserving account data and both providers' refund receipt fields.

Privacy operations now disable their controls while in progress and reject duplicate submissions. Deletion still requires typed confirmation and submits only a pending request. A changed session, invalid receipt identifier, non-pending response or failure cannot display a successful request confirmation. No customer action processes the deletion. The password-reset API expires the old refresh cookie after a successful password change and before attempting provider logout, preventing reuse of that browser's stale refresh token.

Real API dispatch tests use synthetic backend responses and forbid all network transport. They verify that browser-supplied user IDs cannot retarget an export or deletion request, missing sessions/confirmation are rejected, customers cannot process deletion, and closing accounts cannot export. Passed 185 Python tests on Python 3.12 and Python 3.15, 40 mocked browser-component tests, targeted Ruff, Python compilation and diff checks. The existing 13 SQL suites and native ledger harness are unchanged. No production deployment, schema/configuration change, email, data export, account deletion, live provider request, model call or expense occurred.

This does not verify an actual saved file in Safari/Chrome, real reset-email delivery, session revocation at Supabase, or account closure under concurrent checkout/message activity. The earlier native Square result remains recorded; the new PayPal native run still awaits its Terminal result. Production payment/provider and capacity gates remain open, and commercial checkout stays disabled.

## Closure and new-insertion serialization candidate

Read-only production function metadata confirmed that the existing prepare/finish closure routines match the local schema fixtures. Static review identified a possible race between their pending-payment check and a concurrent new purchase reservation. The local-only migration 20261216035734_kishin_closure_write_guard.sql adds a shared transaction advisory lock per customer to closure preparation/completion and BEFORE INSERT guards for live orders, conversations, messages, memories and profiles. Checks after acquiring the lock reject new rows for processing/completed closures, including requests already authenticated before closure began. Existing updates/deletes and payment/refund reconciliation retain their current behavior; cleanup can still remove content, and retained transaction records are not deleted.

The trigger is SECURITY INVOKER in the existing private schema. Authenticated inserts require the correct auth.uid and use the existing private closure helper; server inserts can read the already restricted request table. No new customer table privileges, public mutation RPCs or SECURITY DEFINER functions were added. Guarded inserts and closure routines require READ COMMITTED; other isolation modes fail closed to avoid checking an older transaction snapshot after waiting for the lock. Cross-account writes preserve insufficient_privilege behavior. Existing closure checks for pending purchases, paid balances and confirmed Auth soft deletion remain intact.

All fourteen disposable SQL suites pass, including rejected late replies, new/recreated customer rows, both checkout providers, direct server inserts, rollback, authenticated open-customer operation, unchanged isolation controls and rejection of unsupported snapshot isolation. Targeted Ruff, native-harness Python compilation and diff checks pass. The preceding 185 Python and 40 mocked browser-component checks are unchanged. NativeDatabaseTests.command now prepares fourteen tests, adding closure-versus-checkout and closure-versus-memory races for each provider. The new combined native run is unverified; only the owner's earlier five Square scenarios have a passing native result. No production migration, configuration/data mutation, Auth deletion, provider request, model call, expense or checkout activation occurred.

References: https://supabase.com/docs/guides/database/postgres/triggers and https://www.postgresql.org/docs/17/explicit-locking.html#ADVISORY-LOCKS. Real Supabase Auth/session lifecycle and the documented production payment, capacity and other release gates remain incomplete.

## Retryable callbacks and interrupted PayPal creation

Signed Square and PayPal completion callbacks now fail with a retryable service response when the local intent cannot be found, rather than returning a success acknowledgment for an unmatched payment. PayPal can recover a lost provider-order binding through the original local UUID fetched independently from the provider order. Seller, customer intent, package, policy, capture and USD amounts are verified before binding or crediting. Refund callbacks can recover the same lost binding only after every completed refund receipt and snapshot total have been verified. Binding itself grants no credits; if later settlement/reconciliation fails, retries use the verified binding and the existing idempotent ledger. No callback creates an order, initiates a capture or sends a refund.

The local-only migration 20261216041216_kishin_paypal_creation_claim.sql records one authorized provider-creation attempt per intent, under an order lock, before contacting PayPal. Subsequent attempts cannot create another order even if provider idempotency records have expired. The migration marks all older PayPal intents as already attempted; an old unknown result is not treated as a fresh order. Verified existing bindings still support GET-based approval recovery, and verified callbacks can repair a lost binding. Unknown outcomes without provider evidence remain pending for investigation. This intentionally favors preventing duplicate purchases over automatic retries after an uncertain first attempt.

Passed 193 Python tests on Python 3.12 and Python 3.15, including real handler dispatch for retryable callback HTTP 503 responses, lost binding recovery, rejected foreign/mismatched evidence, verified refund recovery and rejected duplicate creation claims. Fifteen disposable SQL suites pass, including legacy unknown-intent backfill and server-only claim privileges. Targeted Ruff, compilation and diff checks pass; the previous 40 browser-component tests are unchanged. The native harness now prepares fifteen scenarios, including eight competing PayPal creation claims with exactly one expected winner; the expanded native result remains unverified. No production migration, provider call, charge/refund, real customer-record change, paid service, model usage, deployment or checkout activation occurred.

Provider references: https://developer.paypal.com/api/rest/webhooks, https://developer.squareup.com/docs/webhooks/overview and https://developer.paypal.com/api/orders/v2/orders-create/.

The new one-time creation claim currently protects PayPal. Square's unbound payment POST path still needs an equivalent durable attempt guard before launch; browser pending state and a provider idempotency key alone do not establish indefinite replay safety. This remains a development task, not authorization to enable any payment method.

## Durable Square payment-attempt candidate

The Square payment POST now requires a successful one-time server claim after policy, seller/location and stored-order validation. The local-only migration 20261216042238_kishin_square_creation_claim.sql uses the shared attempt timestamp, locks the order, checks customer/provider/policy/location/merchant eligibility and closing-account state, and grants no credits. Older Square intents are marked as already attempted. An unbound timeout cannot be retried with a different token or after provider idempotency expiry; independently verified callbacks and already bound recovery continue to work. This completes the durable-attempt implementation gap recorded immediately above.

Passed 195 Python tests on Python 3.12 and Python 3.15, including interrupted POST followed by a rejected second payment and signed recovery of a claimed unbound intent. All sixteen disposable SQL suites pass, including first/duplicate/foreign claims, server-only privileges and preservation of older unknown Square intents. Targeted Ruff, native-harness compilation and diff checks pass; the preceding 40 browser-component tests are unchanged. The native harness now prepares sixteen scenarios, eight per provider, including competing one-time claims. Its expanded native result remains unverified; the owner's earlier five Square tests remain the only recorded native pass.

No production migration, provider request, charge/refund, customer data change, expense, deployment, quota change or checkout activation occurred. Remaining gaps include native concurrency evidence, provider/account integration, merchant eligibility, protected credentials/callback configuration, sustainable inference capacity, final policies and safe handling of unresolved/terminal payment records during account closure.

## Verified unpaid terminal records and account closure

The local-only migration 20261216043106_kishin_unpaid_terminal_orders.sql adds durable, provider-specific unpaid terminal evidence and a verification timestamp without deleting or resetting any purchase intent. A server-only invoker RPC locks the order and accepts only a matching bound provider identity, current acknowledged policy and uncaptured pending order. Repeated identical evidence is idempotent; changed evidence is rejected. A table constraint couples the evidence to an uncaptured pending state and rejects subsequent settlement, including a concurrent contradictory settlement attempt.

Square FAILED/CANCELED recovery and signed terminal callbacks now record this evidence before allowing browser retry. PayPal VOIDED recovery does the same after independent seller/package/amount checks and confirming no captures, refunds or authorizations. A missing or mismatched database acknowledgment cannot release the browser's pending purchase. The owner list distinguishes closed-unpaid records from unresolved pending orders. Closure's existing pending-payment checks exclude only these verified unpaid records; unknown payments and outstanding paid balances continue to block preparation/completion. Per-customer locks and confirmed Auth soft deletion remain required, and retained order records remain intact.

Passed 197 Python tests on Python 3.12 and Python 3.15, 40 mocked browser-component tests, seventeen disposable SQL suites, targeted Ruff, compilation and diff checks. SQL tests cover duplicate terminal evidence, rejected changed evidence, rejected late settlement, unknown-payment blocking, no credit events, server-only privileges, and successful fixture closure retaining all order records. The native harness now prepares eighteen scenarios, adding terminal-evidence-versus-settlement races for both providers. That expanded native run remains unverified; the owner was asked for a normal Terminal result because the agent environment cannot initialize PostgreSQL. The earlier five Square native passes remain recorded.

No production migration, account closure, provider request, charge/refund, customer-record change, deployment, model usage, expense or checkout activation occurred. Unknown/unbound payment investigation, actual provider/merchant and Auth/session integration, sustainable free inference capacity and final policies remain release gates.

## Expanded native concurrency result confirmed

The owner supplied the complete Terminal output from NativeDatabaseTests.command: all eighteen tests passed in 24.169 seconds. The tested development candidate is b69050ffd281ba58c7f77f8df4506d421f1c8c4c. Both ConcurrentLedger and ConcurrentPayPalLedger passed their nine scenarios, including closure versus checkout/content, one-time creation claims, competing/duplicate refunds, duplicate settlement, one-credit spending, refund-versus-spend and unpaid-terminal-evidence-versus-settlement races. Each scenario requires an observed PostgreSQL lock wait with eight independent connections. This clears the expanded native concurrency evidence checkpoint for that candidate.

This is an owner-run PostgreSQL 17.12 result in normal Terminal. The agent did not bypass its initialization restriction or execute the native suite itself. The earlier five-test Square result remains valid historical evidence. Neither result proves every possible interleaving, real provider callbacks/wallet acceptance, Supabase Auth/session lifecycle, safe production migration or sustainable inference capacity. Those release gates remain open. No production or customer data changed and commercial checkout remains disabled.

## Production-shaped upgrade and rollback review

Read-only inspection confirmed Render's existing free Docker service, one instance, production branch kishin-ai at a18d69833d5d3b616158f82a9985f0f4381cf61b, live deploy dep-dceame2fngtc73cel3og, disabled auto-deploy and no configured HTTP health-check path. Supabase's latest recorded migration is 20261213161523, with the PayPal-only schema and no candidate migrations applied. Current constraint names, policy-wrapper signature and server-only privileges match the reviewed baseline. No secrets or customer rows were exported. Production remains untouched.

A new schema-only fixture includes the production acknowledged-policy wrapper before the first candidate migration. The upgrade rehearsal seeds fictional preview content and pending/paid/refunded records, applies the candidate sequence and compares all original customer/financial fields. New safety metadata is intentionally excluded from the unchanged-field comparison. The initial rehearsal reproduced a rollback defect: the old full-refund RPC could update aggregate refund totals without maintaining the new receipt ledger.

The local-only compatibility migration 20261216045338_kishin_legacy_refund_receipts.sql fixes that gap for PayPal and Square. Legacy full-refund calls now create or verify the matching receipt within the same transaction as the existing credit deduction. Repeated legacy/current reconciliation does not deduct again; conflicting receipts roll back, and partial aggregates cannot be reinterpreted as full-refund receipts. Server-only invoker privileges and retained transaction records are preserved. All eighteen disposable SQL suites pass, including unchanged-field preservation, historical backfill, old-RPC/current-recovery sequences for both providers and rejected partial/full mismatch. Native harness Ruff, compilation and CLI-help checks pass; the existing 197 Python and 40 browser-component results are unchanged.

release-plan.md records the reviewed nine-migration order, existing targets, backup/restore and container-build prerequisites, disabled-sales rollout, callback/account/capacity/policy gates and incident behavior. It prohibits blindly pushing incomplete local migration history or using fixtures as migrations. An app rollback does not undo the database; after new payment activity the old production app is not a complete fallback because it lacks new callback paths. A compatible candidate or reviewed forward fix is required. Local Docker is unavailable, so an actual container build remains unverified.

The prior eighteen native tests remain passed on their earlier candidate. Two new legacy/current refund concurrency cases are prepared, selectable with NativeDatabaseTests.command --legacy-refunds-only; those cases and the new compatibility migration are not yet verified natively. The full suite now has twenty scenarios. No production migration, deployment, service/plan change, provider call, charge/refund, customer-record mutation, model usage or expense occurred, and commercial checkout remains disabled.

## Hosted native regression evidence on December 16, 2026

The committed development branch was restored in the selected Linux workspace at 54ab84b; the previous Mac connection remained unavailable. Local verification passed 197 Python tests, 40 mocked browser-component tests and all eighteen disposable SQL suites. PostgreSQL 17 initialized locally but Unix-socket creation was denied; no native scenario ran in that restricted environment and no security settings were changed.

Development commit 8034b40d889a9a9fb6ed06fd7e7276617c3c8449 repairs the stale customer script-tag assertion and runs the release checks on kishin-local-launch as well as kishin-ai. The workflow has read-only repository permissions, public-repository guards, standard Ubuntu runners, pinned action commits and no deployment/provider secrets, artifact uploads or registry pushes. Actionlint 1.7.7, YAML/run-step syntax checks and the markup checks passed before publishing.

GitHub Actions run 49871553684 passed all 197 Python tests, 40 mocked browser tests and eighteen disposable SQL suites. Its isolated PostgreSQL 17 job passed all twenty native scenarios in 25.987 seconds, including the Square and PayPal legacy/current refund races. Each scenario requires an observed lock wait with eight independent clients. This clears the new native compatibility checkpoint for this candidate and preserves the owner's prior eighteen-test evidence. The same run completed successfully after building the existing Dockerfile and installing its application dependencies. The disposable local image digest was sha256:d1dc654c53278bb08c7f7ea9a6e2d13196968d197a04a935e5429bc48074e8a3. It was not pushed, retained as an artifact or deployed. This is build evidence at the observed dependency resolution, not runtime readiness or a guarantee that unpinned future resolutions match. Run: https://github.com/gothbiotch420-stack/AstrBot/actions/runs/49871553684.

Production remains at a18d69833d5d3b616158f82a9985f0f4381cf61b. No production migration, deployment, customer-record change, provider request, charge/refund, model call, paid resource or commercial checkout activation occurred. Real provider/account acceptance, protected callbacks/credentials, backup/restore, capacity and policy gates remain open.

## Capacity check after the private rollout

The live budget reports a shared limit of 20 provider attempts per rolling 24 hours. A single customer using the smallest proposed 25-credit package would need at least two 20-attempt allowances if each reply used one provider call. More customers, review and retry calls, and provider limits reduce that throughput. Cloudflare separately documents 10,000 free neurons per account per day with a UTC reset. The application attempt cap and the provider's neuron allowance measure different things. [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)

Three existing Render usage records reported 1,153 to 7,806 input tokens and 18 to 32 output tokens. That sample establishes that prompt length varies. It does not establish sustainable neuron usage or support selling the proposed packs. No new model calls were made and the attempt cap is unchanged.

When the app's own allowance is full, the response now gives an approximate time until the next eligible attempt where the database has one. The message explains that no credits were charged. Regression checks confirm that a rejected request neither starts generation nor deducts credits. A free plan review should measure actual account usage and verify enough capacity for the proposed volume before activating checkout.

## Interrupted chat recovery candidate

A retry of the same draft and conversation keeps its request ID in the open page. The server looks up that request for the signed-in customer before checking capacity or generating another reply. A saved reply returns without a second debit. If the recorded debit belongs to a removed or legacy reply, the server tells the customer to check history and preserves their credits.

The chat retry migration adds a nullable request identifier to message rows and a shared transaction lock across preview and purchased credit fulfillment. Test fixtures cover recovery, changed drafts, account isolation, deletion, and duplicate attempts across both ledgers. The request is retained in page memory. Long-term retry across page reloads remains a separate behavior. Apply the reviewed migration before deploying this candidate because the new server calls its lookup routine.
