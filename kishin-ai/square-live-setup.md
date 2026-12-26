# Square production integration candidate

This code is not enabled for sales. It implements backend payment reservation, receipt verification, recovery, full and partial refund reconciliation, and a customer wallet interface tested with a mocked SDK. Merchant eligibility, credentials, real wallet behavior, provider webhook delivery, concurrent PostgreSQL testing, and remaining account flows still need verification. The production Apple Pay domain is verified as recorded below.

## Database

The incremental migration in supabase/migrations extends the existing live ledger to Square, retains PayPal compatibility, records merchant/location and final-sale acknowledgment before payment, and supports longer Square identifiers. It also adds atomic reconciliation when a full-refund notification arrives before completion. It does not reset balances or the model allowance.

The migration assumes the existing KISHIN database schema. It is not a bootstrap migration for a blank Supabase project. It has only been executed in the disposable database harness. Do not apply database-tests/base-schema.sql or closure-schema.sql to Supabase.

## Production configuration

Sandbox variables remain separate from the following new variables. No actual values belong in source control.

| Variable | Purpose |
| --- | --- |
| SQUARE_LIVE_APPLICATION_ID | Public production Web Payments SDK application ID, without a sandbox prefix |
| SQUARE_LIVE_ACCESS_TOKEN | Server-only production Payments Read/Write and Locations Read access |
| SQUARE_LIVE_LOCATION_ID | Production seller location |
| SQUARE_LIVE_MERCHANT_ID | Expected seller identity |
| SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY | Server-only subscription signing key |
| SQUARE_LIVE_WEBHOOK_URL | Exact registered HTTPS URL ending in /webhooks/square |

New payment creation stays unavailable unless KISHIN_LIVE_CHECKOUT, KISHIN_SQUARE_APPROVED, KISHIN_CAPACITY_APPROVED, KISHIN_REFUND_POLICY_APPROVED, KISHIN_LIVE_FULFILLMENT_APPROVED, and KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED are all explicitly approved. Keep them disabled until each required integration and launch check passes. Setting credentials alone does not activate sales. Each wallet also requires its own affirmative `KISHIN_APPLE_PAY_APPROVED` or `KISHIN_CASH_APP_PAY_APPROVED` flag. These route and control wallet selections, not proof of provider eligibility or the underlying opaque SDK token type. Independently verify each selected wallet in production before approval. Existing payments remain recoverable when new purchases are disabled.

### Private production pilot

Keep the commercial checkout gate and public signup off for a private pilot. After the owner authorizes the real test payment, set `KISHIN_SQUARE_PILOT=yes`, `KISHIN_SQUARE_PILOT_METHOD` to exactly `apple_pay` or `cash_app`, `KISHIN_SQUARE_PILOT_USER_ID` to the verified UUID of the designated customer and `KISHIN_SQUARE_PILOT_ORDER_ID` to a fresh canonical UUID. The pilot is available only to that signed-in, unrestricted account for the 25-credit, 4.99 USD package. The server uses the same order and idempotency key across browser sessions. The ledger allows one payment creation claim, including when the first response is lost. Check the existing order before considering a replacement. Disable `KISHIN_SQUARE_PILOT` after the test. Signed callbacks and authenticated order recovery continue to reconcile in-flight orders when the pilot is off.

The customer interface loads the production SDK only after sign-in, policy acknowledgment, and an enabled server response. Apple Pay tokenization runs directly from the click handler and passes its buyer-verification token to the backend transiently. Cash App Pay uses the prepared request UUID as its reference and in the return URL. On mobile return the account-scoped pending purchase restores its original package; the customer must review the policy again and reload the wallet. Mismatched return IDs or accounts cannot create new purchases. Callback results that arrive during SDK initialization are held transiently until the current wallet is ready, then processed once. Square verified kishin-ai.onrender.com for production Apple Pay on December 15, 2026, after explicit owner approval of registration and Apple's merchant terms. Register any different checkout domain separately. Sandbox wallets remain on the owner page, separate from customer production wallets. Mocked tests and domain verification do not establish real browser eligibility or payment acceptance.

Pending Square requests are scoped to the customer in session storage. Only the request ID, package, customer ID and submission state are retained. Unverified submissions offer read-only recovery instead of starting a second purchase. A prepared wallet can be cancelled before submission. A bound payment with server-verified FAILED or CANCELED status can release the browser's pending request so the customer can prepare a fresh purchase. Completion, pending status, missing payment IDs and mismatched evidence cannot trigger that release. No payment or buyer-verification tokens are saved in browser storage.

Signed failure/cancellation webhooks verify the same customer reference, payment, merchant, location and exact USD amounts before binding the provider ID. They create no credit event. The pending ledger intent remains reserved, and its bound ID prevents a retry from charging that intent again. Recovery does not void authorizations, send refunds or create payments. Verified refund recovery reconciles the credit ledger. Unknown outcomes with no bound provider ID still require a matching webhook or manual provider investigation. The cancel-by-idempotency-key endpoint has not been implemented or called.

The latest candidate also records independently verified FAILED/CANCELED evidence through a server-only RPC before returning permission for a new purchase. Verified unpaid terminal records can stop blocking closure; unknown pending records still block it. A table constraint rejects later settlement of an order carrying unpaid evidence. The owner order list distinguishes these records from unresolved pending orders. Original transaction and attempt metadata are retained.

## Server routes

The authenticated API supports live_square_status, live_square_pay, and live_square_recover. Purchase identity comes from the validated Auth response. The buyer must acknowledge the current policy and reuse a stable UUID for retries. The server reserves the intent before contacting Square and independently retrieves the payment before adding credits. Request tokens and browser receipts are not payment evidence.

Before a new payment POST, the server must win a durable one-time creation claim under the stored order lock. A timeout keeps that claim, so another wallet token or a later retry cannot charge the same unbound intent again. The candidate migration marks older Square intents as already attempted because their past provider outcome may be unknown. Verified bindings and signed callbacks remain recoverable through GET-based verification. Missing evidence never becomes permission for a replacement charge.

The /webhooks/square endpoint validates the signature over the exact configured URL plus raw bytes. It handles payment.created, payment.updated, refund.created, and refund.updated using independent provider GET requests. It cannot initiate payments or refunds. Completed, already bound payments can be recovered while new sales are paused.

Completed partial and full refunds are verified against their original payment, merchant/location, USD amounts and linkage. The server retrieves a bounded snapshot of refund receipts and requires their completed amounts to equal the provider total before calling one atomic batch RPC. Duplicate and reordered receipts do not revoke credits twice. Cumulative proportional credit revocation rounds down for partial refunds; a full refund revokes the full package. Insufficient balances produce a recorded shortfall rather than a negative balance. The incremental partial-refund migration preserves old Square full-refund records, maintains the aggregate owner ledger, and includes individual receipts in customer exports. It is local only. Refund reconciliation never sends money.

## Verification

Run the Python suite and DatabaseTests.command. Provider transport is mocked by the Python tests. SQL tests run in an embedded single-connection database. These checks do not establish simultaneous-transaction safety, actual provider acceptance, production webhook delivery, or commercial readiness.

Provider references include https://developer.squareup.com/reference/square/payments-api/create-payment, https://developer.squareup.com/reference/square/refunds-api/get-payment-refund, https://developer.squareup.com/docs/webhooks/step3validate, and https://developer.squareup.com/docs/web-payments/apple-pay.

Terminal status definitions and the distinction between completed, canceled, failed and pending payments are documented at https://developer.squareup.com/reference/square/objects/Payment.
