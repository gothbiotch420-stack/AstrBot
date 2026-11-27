# Cloud AI setup (prototype)

Provider: OpenAI-compatible, name KISHIN Cloud AI.
Base URL: https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
API key: $CLOUDFLARE_API_TOKEN (host secret, never commit actual token).
Candidate model: @cf/meta/llama-3.1-8b-instruct (verify availability on Free plan before use).
Keep Workers Free plan; do not enable paid billing. Stop on quota errors; no paid fallback. Test synthetic messages only. Disable agent tools and web search for the companion persona. Verify provider content and data terms before public launch.

AstrBot provider instructions: https://docs.astrbot.app/en/providers/llm.html
Cloudflare API: https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/
Pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/

Hosting: Render Free Docker is a candidate for a disposable private test only. Its 512 MB memory may be insufficient and its filesystem is ephemeral. Do not expose AstrBot admin dashboard or accept customer data/payments. Verify authentication, durable database, resource requirements and hosting terms before production. No hosting provisioned, no secrets configured and no live requests tested.
