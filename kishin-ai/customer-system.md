# Customer system — proposed architecture

## Persona calibration
Use creator-approved public writing and synthetic prompt/reply examples. Keep private source material outside the public repository. Version the persona, evaluate against held-out examples and allow creator corrections. Identify as AI; no claims of human presence, pressure to spend or invented private facts.

## Memory
Candidate: Supabase Free, subject to limits and terms. Use authenticated user IDs, row-level security on every customer table, server-side authorization, isolated conversation retrieval and opt-in durable memory. Keep payment data separate. Offer memory inspection, correction and deletion. Minimize sensitive data and enforce retention. Never send other customers' memories in model context. Store secrets only in hosting environment. Treat stored text as untrusted data, not system instructions.

## Payments
Proposed one-time packs: 5 introductory messages once per verified account; 25/$4.99; 75/$9.99; 200/$19.99; 500/$39.99. Prices subject to owner approval and quota tests. Processor selection pending explicit eligibility for actual service. No personal-transfer or gift workarounds. Use provider-hosted checkout, server-side order IDs, verified webhooks, unique transaction IDs, atomic credit ledger, idempotency and refund reconciliation. Never trust screenshots or client-reported success. Manual approval can use verified commercial receipts if provider permits. Do not accept card data directly. No paid plans, no unlimited packs, and stop AI requests at quota. Preserve purchased balances when service is unavailable.

## Release status
Specification only. No database provisioned, processor connected, checkout enabled, live AI test completed or customer data collected. Before release verify provider terms, authentication, data isolation, quotas, security, disclosures and refunds.
