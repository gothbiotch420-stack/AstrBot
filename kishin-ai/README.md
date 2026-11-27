# KISHIN AI — implementation notes

This is a customization branch of AstrBot, not a deployed service. Keep upstream AGPL-3.0 notices and provide corresponding source to remote users as required.

## Initial configuration
1. Create a persona in the AstrBot admin interface using persona.md.
2. Configure a supported cloud model provider with a verified free quota and no automatic billing.
3. Test with synthetic conversations before inviting anyone.
4. Use a separate public-facing chat interface from the administrative dashboard. Require authentication, isolate customer conversations, rate limit requests, and keep secrets server-side.
5. Add a server-side credit ledger and verified payment webhooks only after choosing a processor that permits the actual service.
6. Link the deployed customer interface from Beacons.

## Design
Brand: House of Kijo / KISHIN AI.
Colors: near-black #100D11, blood red #A51E35, silver #D0D0D6.
Customer disclosure: You are chatting with an AI counterpart, not the human creator.
Proposed starter allowance: 5 introductory messages; paid packs TBD.

## Zero-budget release gate
Do not activate any paid plan. Verify hosting, AI inference quotas, commercial terms, payment fees and privacy before launch. Stop accepting messages when free capacity is exhausted. No real customer data or credentials belong in this public repository.

## Status
Persona draft and design specification only; hosting, payment integration, authentication, production security and runtime tests are pending.
