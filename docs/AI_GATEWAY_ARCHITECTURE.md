# Synapse AI Gateway architecture

## Core decision

Every Synapse account has an individual Synapse identity and entitlement. Personal and Student accounts share centrally operated Ollama infrastructure; Synapse API keys authenticate a user to the gateway and are never forwarded to Ollama. Usage, limits, key lifecycle, and authorization remain per account. A user does not receive a private Ollama process or model deployment. Personal and Student use the same model pool and core features. Student has a higher request allowance only. Developer/Researcher and Teams/Enterprise remain disabled. No hosted premium provider or payment integration is active.

## Current implementation

The first-party browser continues to authenticate with the existing HttpOnly session cookie through the Next.js BFF. `POST /ai/chat` remains session-authenticated. A separate developer route, `POST /ai/v1/chat`, accepts a high-entropy key in `X-Synapse-API-Key`; browser code must not store that key in a public environment variable or send it through the ordinary session flow.

New email/password accounts receive a random `syn_live_…` key in the one-time registration response. The UI shows it before continuing to the workspace. New Google-created accounts receive a key record, and existing accounts can create/rotate a visible key from Settings → Developer & data. Only a SHA-256 digest, short lookup prefix, timestamps, and owner ID are persisted. A key is unique to one user, one active key is allowed per user, keys expire after 365 days, and revoke/rotate is audited without key material. A full secret is not returned by key-status reads.

Personal's initial centrally configured policy is 5 inference requests/minute, 100/day, 2,000/month, and 2 concurrent provider calls. Student's initial proposed policy is 10/minute, 250/day, 5,000/month, and 3 concurrent calls. The eight `PERSONAL_*` and `STUDENT_*` backend environment settings define the enforced values for every account on that effective plan; the database's legacy per-row numeric columns are not trusted as client-configurable policy. These values require production capacity validation and are not a price or service-level promise. Student is open without student verification, but v1 grants, extensions, and revocations are operator-controlled because no payment system exists. `SUBSCRIPTION_ADMIN_USER_IDS` is a backend-only comma-separated list of account IDs; empty disables operator access. Operators cannot grant/extend/revoke their own Student access. Each change records actor (or system for expiry), timestamp, previous/new plan and status, expiration, and required reason in `ai_entitlement_events`. A database check permits only Personal and Student plans, keeping Developer/Researcher and Teams/Enterprise unavailable.

The client cannot submit a plan, user ID, provider, or model to inference or self-service key routes. Requests use server-configured chat and embedding models. AI Workspace chat and semantic/hybrid memory and Learning retrieval calls all use the same metering/reservation boundary; one browser operation can consume more than one provider-call allowance when it uses embeddings plus chat. Atomic reservations are committed before provider work; a lock on the owning user row serializes allowance and concurrency allocation across API instances using PostgreSQL. Reservations expire after ten minutes to recover capacity after process failure while exceeding the bounded provider call path. Student expiry is evaluated on usage reads and reservations; expired or revoked access immediately uses Personal limits and the row/history remain for operator review. Successful and failed inference records keep estimated input/output token counts, model, provider, latency and safe error category, but no prompt or response text. Token counts are estimated from text length because the current Ollama adapter does not expose authoritative token accounting; no measured provider cost is claimed. Rate-limit events aggregate user/category counts by minute and are pruned after 30 days; they do not retain request content or credentials.

`OLLAMA_BASE_URL` configures the first shared Ollama instance; optional `OLLAMA_INSTANCE_URLS` adds comma-separated operator-managed instances in ordered failover sequence. The same configured model name is used on each instance. An unavailable instance falls through only to another configured Ollama instance. If all fail, the API returns a safe 503. There is no paid-provider fallback, model-selection API, GPU-aware scheduler, queue, provider cost accounting, or instance capacity monitor yet. In production, configured Ollama origins must use HTTPS. Ollama endpoint configuration is backend-only.

Ollama HTTP clients set `trust_env=False`; shell-level proxy variables do not silently reroute private inference traffic. Operators must configure the intended provider origins explicitly and protect their network path at deployment time.

## Request path

```text
Browser → Next.js BFF + HttpOnly session → FastAPI AI Gateway
Developer → X-Synapse-API-Key → FastAPI key digest lookup
                                   ↓
                 user-owned effective Personal/Student entitlement
                                   ↓
              PostgreSQL rate/quota/concurrency reservation
                                   ↓
                shared Ollama provider pool (server-side)
                                   ↓
          privacy-limited usage event + response to caller
```

The session and API-key paths resolve to the same `users.id` before entitlement checks. API keys are identity credentials, not quota grants. Revoked or expired keys are rejected; rotating revokes the former key in the same transaction that creates and audits its replacement. In-flight calls that passed authentication may finish while a concurrent revocation occurs; revocation prevents subsequent authentication.

## Provider and feature boundaries

`ChatProvider` and `EmbeddingProvider` are narrow server-side protocols. The current concrete implementation is Ollama and a simple ordered pool. AI Workspace, memory retrieval, and Learning call those provider boundaries rather than receiving provider secrets. MCP grants and per-call approvals remain separate tool authorization controls; an AI key does not grant MCP access beyond the user's own existing grants. Learning signals distinguish a tool protocol result from user-goal success and do not receive raw prompts or tool payloads from the usage ledger.

## Security and failure behavior

- Key material is generated with the OS cryptographic random source, shown only on initial password registration or key creation/rotation, and never stored in plaintext.
- User/plan identity is resolved server-side. All usage and key reads/writes filter by the authenticated owner.
- PostgreSQL user-row locking makes allowance reservation consistent across API instances. SQLite application tests check logic but do not establish PostgreSQL lock behavior.
- Inference has the existing bounded provider timeout and response-size validation. Gateway limits also bound request message count and size through the AI request schema.
- No Ollama instance available: safe 503; no silent routing to a paid model.
- Quota/rate/concurrency exhausted: 429 with a bounded `Retry-After`; the request is not sent to a provider.
- Provider credentials, prompts, responses, key material and user content are intentionally absent from logs and usage records.
- PostgreSQL and migration verification are required before deployment; the new migration must be applied through the controlled migration process, never at application startup.

## Scale path

1. Keep PostgreSQL authoritative for accounts, keys, entitlements and durable usage. Add indexes/partitioning only after measured query volume.
2. Add a health/capacity registry and weighted or resource-aware instance selection when the ordered pool and observed utilization no longer meet latency/availability targets. Keep model execution independent from user entitlements.
3. Consider Redis for short-lived distributed rate counters or hot model metadata only if PostgreSQL contention is measured; Redis failure must fail closed for security-sensitive limits or fall back to PostgreSQL without granting extra allowance.
4. Add an outbox before introducing Kafka if independent consumers need durable replay. Kafka is not required by the current synchronous AI request path.
5. Add hosted providers behind the same provider/entitlement routing interfaces only after plan, allowance, cost budgets, secret provisioning, retry policy and fallback consent are specified. Free-plan requests must never use an expensive provider as an implicit fallback.
6. Consider LangChain for reusable provider/tool/document components and LangGraph for checkpointed, long-running agent workflows with human approval when concrete workflows justify them. Keep those workflows separate from deterministic M2 automation jobs. Rust is considered only after profiling.

## Entitlement lifecycle and rollout

`POST /ai/admin/entitlements/{user_id}/student` grants/re-activates access until a required timezone-aware expiration; `/extend` requires an active Student entitlement and a later expiration; `/revoke` immediately restores Personal enforcement. All three routes require an authenticated ID in `SUBSCRIPTION_ADMIN_USER_IDS`; the target account ID and plan are not accepted from ordinary users. Expiration is a state transition on the first quota/usage operation at or after expiry. It preserves the Student row and writes a system audit event, then applies Personal limits. The lifecycle migration changes legacy `free` labels to `personal`; its downgrade refuses when Student rows or lifecycle audit events exist. Apply it only through the controlled migration process. No checkout, payment confirmation, self-service upgrade, student verification, memory limit, premium model route, or frontend plan mutation is implemented. The settings screen displays the backend effective plan and limits without a purchase control.

Before production enables Student grants, operators must validate the configured limits against measured shared Ollama/GPU capacity and establish an operational process for operator IDs, reason quality, expiry, access review, and migration backup/recovery. No prices or provider capabilities are asserted by this implementation.

## Current acceptance gaps

Automated unit/API tests use SQLite and controlled provider transports. They verify key lifecycle, operator lifecycle, ownership, usage, quota rejection and same-provider failover, but they do not prove PostgreSQL concurrency, real Ollama model operation, GPU capacity, browser journeys, or production deployment durability. No premium hosted provider, payment processing, provider cost accounting, authenticated MCP production egress, verified STDIO sandbox, or broad M6 answer/workflow evaluation is claimed complete. See `docs/EXECUTION_STATUS.md` for exact runs and blockers.
