# Square production integration candidate

This code is not enabled for sales. It implements backend payment reservation, receipt verification, recovery, full-refund reconciliation, and a customer wallet interface tested with a mocked SDK. Merchant eligibility, credentials, domain registration, real wallet behavior, provider webhook delivery, concurrent PostgreSQL testing, and real account flows still need verification.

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

New payment creation stays unavailable unless KISHIN_LIVE_CHECKOUT, KISHIN_SQUARE_APPROVED, KISHIN_CAPACITY_APPROVED, KISHIN_REFUND_POLICY_APPROVED, KISHIN_LIVE_FULFILLMENT_APPROVED, and KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED are all explicitly approved. Keep them disabled until each required integration and launch check passes. Setting credentials alone does not activate sales.

The customer interface loads the production SDK only after sign-in, policy acknowledgment, and an enabled server response. Apple Pay tokenization runs directly from the click handler and passes its buyer-verification token to the backend transiently. Cash App Pay uses the prepared request UUID as its reference. Production Apple Pay domain registration is still required. Sandbox wallets remain on the owner page, separate from customer production wallets. Mocked tests do not establish real browser eligibility or provider acceptance.

Pending Square requests are scoped to the customer in session storage. Only the request ID, package, customer ID and submission state are retained. Unverified submissions offer read-only recovery instead of starting a second purchase. A prepared wallet can be cancelled before submission. A failed or declined submission still requires resolution before a new purchase; safe terminal-failure recovery and abandoned-order handling remain launch blockers. No payment or buyer-verification tokens are saved in browser storage.

## Server routes

The authenticated API supports live_square_status, live_square_pay, and live_square_recover. Purchase identity comes from the validated Auth response. The buyer must acknowledge the current policy and reuse a stable UUID for retries. The server reserves the intent before contacting Square and independently retrieves the payment before adding credits. Request tokens and browser receipts are not payment evidence.

The /webhooks/square endpoint validates the signature over the exact configured URL plus raw bytes. It handles payment.created, payment.updated, refund.created, and refund.updated using independent provider GET requests. It cannot initiate payments or refunds. Completed, already bound payments can be recovered while new sales are paused.

Full refunds are reconciled against their original payment, merchant/location, USD amount, and refund linkage. Partial refunds require additional reconciliation support and are deliberately rejected by this candidate. Refund reconciliation changes only the credit ledger and never sends money.

## Verification

Run the Python suite and DatabaseTests.command. Provider transport is mocked by the Python tests. SQL tests run in an embedded single-connection database. These checks do not establish simultaneous-transaction safety, actual provider acceptance, production webhook delivery, or commercial readiness.

Provider references include https://developer.squareup.com/reference/square/payments-api/create-payment, https://developer.squareup.com/reference/square/refunds-api/get-payment-refund, https://developer.squareup.com/docs/webhooks/step3validate, and https://developer.squareup.com/docs/web-payments/apple-pay.
