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
