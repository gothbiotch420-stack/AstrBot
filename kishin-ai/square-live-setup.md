# Square production integration candidate

This code is not enabled for sales. It implements backend payment reservation, receipt verification, recovery, and full-refund reconciliation. The production wallet interface, merchant eligibility, credentials, domain registration, provider webhook delivery, concurrent PostgreSQL testing, and real account flows still need verification.

## Database

The incremental migration in supabase/migrations extends the existing live ledger to Square, retains PayPal compatibility, records merchant/location and final-sale acknowledgment before payment, and supports longer Square identifiers. It also adds atomic reconciliation when a full-refund notification arrives before completion. It does not reset balances or the model allowance.

The migration assumes the existing KISHIN database schema. It is not a bootstrap migration for a blank Supabase project. It has only been executed in the disposable database harness. Do not apply database-tests/base-schema.sql or closure-schema.sql to Supabase.

## Production configuration

Sandbox variables remain separate from the following new variables. No actual values belong in source control.

| Variable | Purpose |
| --- | --- |
| SQUARE_LIVE_ACCESS_TOKEN | Server-only production Payments Read/Write and Locations Read access |
| SQUARE_LIVE_LOCATION_ID | Production seller location |
| SQUARE_LIVE_MERCHANT_ID | Expected seller identity |
| SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY | Server-only subscription signing key |
| SQUARE_LIVE_WEBHOOK_URL | Exact registered HTTPS URL ending in /webhooks/square |

New payment creation stays unavailable unless KISHIN_LIVE_CHECKOUT, KISHIN_SQUARE_APPROVED, KISHIN_CAPACITY_APPROVED, KISHIN_REFUND_POLICY_APPROVED, KISHIN_LIVE_FULFILLMENT_APPROVED, and KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED are all explicitly approved. Keep them disabled until each required integration and launch check passes. Setting credentials alone does not activate sales.

The future wallet interface also needs the production application ID and Apple Pay domain registration. Sandbox and production Square SDKs must remain separated. The backend has not established Apple Pay or Cash App Pay browser eligibility or buyer verification.

## Server routes

The authenticated API supports live_square_status, live_square_pay, and live_square_recover. Purchase identity comes from the validated Auth response. The buyer must acknowledge the current policy and reuse a stable UUID for retries. The server reserves the intent before contacting Square and independently retrieves the payment before adding credits. Request tokens and browser receipts are not payment evidence.

The /webhooks/square endpoint validates the signature over the exact configured URL plus raw bytes. It handles payment.created, payment.updated, refund.created, and refund.updated using independent provider GET requests. It cannot initiate payments or refunds. Completed, already bound payments can be recovered while new sales are paused.

Full refunds are reconciled against their original payment, merchant/location, USD amount, and refund linkage. Partial refunds require additional reconciliation support and are deliberately rejected by this candidate. Refund reconciliation changes only the credit ledger and never sends money.

## Verification

Run the Python suite and DatabaseTests.command. Provider transport is mocked by the Python tests. SQL tests run in an embedded single-connection database. These checks do not establish simultaneous-transaction safety, actual provider acceptance, production webhook delivery, or commercial readiness.

Provider references include https://developer.squareup.com/reference/square/payments-api/create-payment, https://developer.squareup.com/reference/square/refunds-api/get-payment-refund, https://developer.squareup.com/docs/webhooks/step3validate, and https://developer.squareup.com/docs/web-payments/apple-pay.
