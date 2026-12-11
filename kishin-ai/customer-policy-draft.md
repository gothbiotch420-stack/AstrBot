# KISHIN AI customer policy draft — owner review required

This is a draft for a future controlled beta, not active customer terms. Do not publish or accept money until bracketed choices are resolved and implemented. The existing private preview remains unchanged.

## Customer disclosure and permitted use
KISHIN AI is a conversational AI service operated by Kishin Kijo LLC. It is not the human creator, a licensed professional, or an emergency service. Its replies may be incomplete or inaccurate. Adults aged 18 or older only. Respect others' boundaries, consent and privacy; no harassment, exploitation, threats, impersonation, coercion, illegal use, or explicit sexual roleplay. The service can limit or suspend access for safety, abuse or operational reasons. Do not submit credentials, confidential records, or another person's sensitive information.

## Privacy and controls
- Account information: email address, account ID, display name, authentication and account settings. Password handling is through Supabase Auth.
- Conversation information: customer messages and AI replies saved to the account.
- Optional memory: only details the customer explicitly saves. Memory is off by default; turning it off prevents use, not deletion. Delete individual memories or saved conversations through the interface.
- Model processing: relevant conversation context and enabled memories may be sent to the configured Cloudflare AI model for generation. Supabase hosts account records, conversations and credit records. Render hosts the service.
- Operational access: authorized owner review may occur for moderation, support or troubleshooting. No promise of end-to-end encryption or absolute confidentiality.
- Payment information: approved payment provider handles checkout; transaction reference, package, amount and payment status may be stored for reconciliation. Do not enter card details in chat.
- [Before launch: confirm provider retention and data handling, actual server log retention, support contact, account deletion workflow, backup retention, and legally required disclosures. Do not promise an unimplemented automatic deletion interval.]

## Credits, payment and refunds
Credits are for AI messages, not currency or transferable stored value. Clearly show the price, package and applicable payment terms before purchase. Only a verified provider transaction may grant purchased credits. Failed or cancelled payments must not grant credits. A temporary service failure should not consume a credit when no reply is completed. Do not represent test credits as paid credits.

[Owner decision before launch: expiration, refund eligibility for unused credits, treatment of partially used packages, refund processing time, and a verified support channel.] Refunds must be reconciled with payments and balances; preserve applicable consumer rights. No automatic recurring billing unless explicitly offered and consented to; the existing proposed packages are one-time purchases.

If service capacity is unavailable, pause new sales and preserve valid paid balances. Do not promise continuous availability or unlimited messages under the current free infrastructure.

## Launch verification
- Add customer-facing terms/privacy/refund links and versioned acceptance after owner review.
- Implement account deletion and documented retention, with a separate lawful transaction-record retention policy.
- Confirm merchant eligibility for the actual service and supported payment methods.
- Validate checkout, payment cancellation, duplicates and refund behavior end-to-end; no live payment before these gates.
- Verify the support contact and published business details.
