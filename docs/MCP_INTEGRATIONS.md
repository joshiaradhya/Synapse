# Synapse MCP Integration Boundary

This document describes the current partial M5 implementation. Registry publication is discovery metadata; it does not verify a publisher or authorize a server.

## SDK and transport

The backend pins `mcp==2.4.1` and uses the official Python SDK v2 API (`mcp.Client`, `mcp.client.streamable_http.streamable_http_client`, `mcp.client.stdio.StdioServerParameters`, and `mcp.client.oauth.OAuthApp`). Streamable HTTP is the first supported and tested transport. Each operation gets a user-specific client context. The client validates discovered JSON Schema before tool arguments are invoked, rejects external schema references, bounds tool metadata and results, and treats descriptions and results as untrusted content.

Connected servers also expose bounded resource and prompt metadata through `GET /integrations/mcp/connections/{id}/capabilities`. This operation does not read resource contents or invoke prompts. Resource URIs are deliberately omitted from the response because server-defined URIs can contain sensitive query or path material. The UI labels these as metadata-only capabilities; they are not available as AI tools.

STDIO is not enabled by default. A user can select only an operator-defined profile. The operator must configure an absolute OS sandbox wrapper and fixed wrapper arguments ending with `--`, plus a profile containing an absolute command path, fixed arguments, and working directory. The application passes a minimal environment and never accepts process commands from a browser request. The wrapper itself is deployment-specific and must actually enforce OS process/filesystem/network isolation; merely naming an executable as a wrapper is not proof of isolation. No STDIO profile has been configured or acceptance-tested in this worktree.

## Server configuration

Backend-only variables in the root `.env` or secure deployment environment:

- `MCP_ALLOWED_HOSTS`: comma-separated exact DNS hostnames the operator permits. The application rejects non-HTTPS endpoints, credentials/query strings, unlisted hosts, nonstandard ports, and literal private/local IPs. Do not add user-supplied or untrusted hosts. A host allowlist is not a substitute for deployment egress controls: DNS rebinding and OAuth issuer discovery need an egress policy that blocks loopback, private, link-local, and metadata destinations.
- `MCP_EGRESS_PROXY_URL`: required whenever MCP hosts are enabled. Use a trusted proxy that blocks loopback, private, link-local, and metadata destinations, including OAuth issuer discovery; production requires HTTPS. Requests do not inherit arbitrary `HTTP_PROXY`/`HTTPS_PROXY` variables.
- `MCP_CREDENTIAL_ENCRYPTION_KEY`: stable Fernet key generated once and held server-side. All API instances must use the same key. Losing/rotating it without a planned migration makes existing MCP OAuth values unreadable and users must reconnect. Never put it in `NEXT_PUBLIC_*`, source control, logs, or API responses.
- `FRONTEND_ORIGIN`: the exact browser origin used in the SDK redirect URI: `{FRONTEND_ORIGIN}/api/ext/integrations/mcp/oauth/{issuer_hash}/callback`. Local development uses the existing BFF origin (normally `http://127.0.0.1:3000`). The authorization server receives this callback URI. The callback is authenticated through the BFF, and the SDK binds the callback to the current Synapse user and revocable session.
- `MCP_STDIO_SANDBOX_COMMAND`, `MCP_STDIO_SANDBOX_ARGS`, `MCP_STDIO_PROFILES`: optional operator-only STDIO configuration described above. Leave unset for HTTP-only operation.

OAuth server/client registration is provider-specific. The current SDK path uses the server's MCP OAuth discovery and registration capabilities; a server requiring a pre-registered client or custom scope policy needs operator configuration and an explicit provider review. Synapse does not accept provider access or refresh tokens from the browser.

## Connection and permission flow

1. An authenticated user submits a server name and HTTPS URL to `POST /integrations/mcp/connections`; the hostname must be exactly allowlisted. The backend requires a current persisted Synapse session and configured encryption key, then starts the official SDK OAuth flow.
2. The browser follows the returned authorization URL. The callback reaches the Next.js BFF, which forwards the authenticated session. The SDK validates OAuth state and binds the completion to that user/session before storing encrypted token state in PostgreSQL.
3. `GET /integrations/mcp/connections/{id}/tools` performs a live SDK discovery for the owning user. Other accounts receive 404 for the connection. New tools are denied by default.
   `GET /integrations/mcp/connections/{id}/capabilities` separately discovers resource and prompt metadata without reading or invoking either capability.
4. `PUT /integrations/mcp/connections/{id}/tools/{tool_name}/permission` records a user-scoped allow/deny policy. Allowing a tool cannot disable per-call confirmation.
5. When an allowed tool is exposed to the configured model, a model proposal is schema-validated and stored as a short-lived encrypted approval. AI Workspace shows the exact arguments. Only the owning user can approve or deny it. Approval revalidates the connection, grant, current tool schema, and arguments before one invocation. Pending approvals are capped at 20 per account, with capacity allocated under an account-row lock.
6. After an approved call completes, its bounded result is returned to the model as untrusted tool output. The model can provide a final answer or propose another action. A follow-up proposal is encrypted into a new, expiring approval and must be separately reviewed. Only one follow-up proposal is staged per model turn; no subsequent external side effect runs without another approval. The encrypted approval context is bounded to the system policy and recent conversation turns and stays in the existing `encrypted_arguments` column, so this continuation change needs no schema migration. On completion, failure, denial, or expiry the encrypted argument/context is replaced by the non-sensitive `ERASED` sentinel; the execution table keeps only privacy-minimal audit fields.
7. The invocation table stores tool/connection identity, the actual call start and finish timestamps, status, and a bounded error category; raw arguments and results are not retained there. The provider result is returned to the requesting user and is not logged.

Connections are archived by setting `disconnected`; tool grants are denied, pending approvals are denied and their encrypted payloads are erased. Past tool execution audit rows remain available to the account through the per-connection recent-executions endpoint. `DELETE /integrations/mcp/connections/{id}` removes the local OAuth tokens and returns `provider_revocation: confirmed|unconfirmed`; an unconfirmed provider revocation is surfaced to the user so they can review provider-side access. Reconnecting the same URL reuses the account-owned connection row and starts a fresh authorization flow.

## Reliability and limitations

An approval transitions to `running` with a persisted start time and commits before the external call, preventing a concurrent second request from starting the same approval. The HTTP request is shielded from client-disconnect cancellation during the bounded MCP call. If a process crash or database failure leaves the approval running, the AI Workspace lists it without exposing its arguments. After ten minutes, the owner can explicitly reconcile it as `outcome_unknown`; reconciliation erases the stored arguments, adds a privacy-minimal failed execution record, and never repeats the external action. The owner must inspect the provider before proposing a replacement. A completion racing reconciliation is fenced by the approval row lock; whichever terminal transition commits first prevents the other from overwriting it. Synapse does not promise exactly-once external effects. There is no durable worker for MCP invocations or external cancellation/compensation protocol, and there is no provider-specific operation classifier beyond requiring confirmation for every tool.

The local Streamable HTTP test uses an in-process MCP server over the actual SDK transport. OAuthStore persistence/encryption and authenticated connection-start and callback race behavior have automated tests; the full OAuth callback exchange is not exercised against a real authorization server, and no live external authorization server has been used. Google Workspace, Classroom, Drive, Docs, Gmail, Calendar, Microsoft, and GitHub providers have not been connected or verified. Registry-listed tools are still untrusted and require an allowlisted endpoint and explicit account permission.

## PostgreSQL acceptance plan (not yet run)

The PostgreSQL fixture in `backend/tests/postgres/conftest.py` requires an explicit, positively confirmed disposable PostgreSQL 17 database. It creates test metadata and the test-only worker revision marker in a unique schema per fixture, then drops only that generated schema. It does not drop tables or rewrite `alembic_version` in the database's default schema. The guard rejects the configured application DB, known protected DB names, remote/non-PostgreSQL targets, and mismatched live database identities. See `docs/POSTGRES_TESTING.md` for the exact environment contract and local setup.

Run migration acceptance separately from integration tests against a different empty disposable database. Alembic ignores `DATABASE_URL` in this repository: `migrations/env.py` imports the backend engine configured from `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, and `POSTGRES_DB`. Process environment values override `.env`. `alembic.ini`'s `sqlalchemy.url` is a placeholder and is not used by this `env.py`. Before migration, verify the backend engine's actual target and live PostgreSQL identity as documented in `docs/POSTGRES_TESTING.md`.

1. Create a new empty migration-verification database on the intended local PostgreSQL service and check its name, server version, and port.
2. Set process `POSTGRES_DB` to that database before launching Alembic, unset `DATABASE_URL` to avoid operator confusion, and run the read-only SQLAlchemy-engine/live-connection preflight before `alembic upgrade head`, `alembic current`, or `alembic check`.
3. Inspect the MCP tables, composite ownership foreign keys, status/policy checks, per-user/server and per-tool uniqueness, approval/history uniqueness, and all migration indexes.
4. Run downgrade to `d8f31c6a92b4` and re-upgrade only on a separately verified disposable migration database; inspect that M2 data is unchanged and MCP tables are added/removed in the new revision only.
5. Run the focused M5 test with all three required test guard variables (`SYNAPSE_TEST_DATABASE_URL`, `SYNAPSE_TEST_DATABASE_NAME`, and `SYNAPSE_TEST_DATABASE_DISPOSABLE`) only after independently verifying a separate empty test database. The fixture drops only its per-test schema, not the database. Never reuse the migration-verification database, development database, or `synapse_m2e_acceptance`.

Required PostgreSQL cases: encrypted OAuth value persistence across independent sessions; OAuth CAS conflicts; two concurrent approval requests with one remote invocation; disconnect versus a running invocation; grant revocation before approval; expired approval and replay; owner isolation; audit row preservation; failure/rollback before and after the external call; callback/disconnect race; unique connection registration races; and serialized stale-outcome reconciliation. Migration `c6f2a8d14b70` adds the nullable approval start timestamp needed by this reconciliation. It has not been applied or checked against PostgreSQL in this environment.

## Provider acceptance

No genuine external provider has been selected or configured in this worktree. A repeatable provider acceptance run requires an operator-approved, allowlisted Streamable HTTP server with a real OAuth authorization server, a registered or dynamically registered OAuth client policy supported by the SDK, a TLS redirect origin, a trusted egress proxy that blocks private/link-local/metadata destinations, and a dedicated test Synapse account. Record the exact approved issuer/server URL and test-only scopes in a non-secret test plan before requesting credentials. Use test credentials from the provider's secure secret store; never commit or print them. Verify discovery, per-tool deny-by-default, permission grant, approval display, one invocation, refresh/revocation, and account isolation. No provider credentials are invented or required for local unit tests.

## AI Gateway boundary

AI Workspace and MCP-assisted model continuations use Synapse's server-side provider boundary. Free accounts share configured Ollama instances, while API keys identify individual Synapse users and never go to Ollama. The browser application's HttpOnly session remains the first-party authentication method; developer requests use `X-Synapse-API-Key` at `/ai/v1/chat`. A key alone does not grant MCP connection access: the backend still checks the user's own connection and tool grant, and each external side effect requires an approval. See `docs/AI_GATEWAY_ARCHITECTURE.md` for current limits, provider failover, and unavailable paid-provider behavior.

## Official v2 references

- [Python SDK v1-to-v2 migration guide](https://py.sdk.modelcontextprotocol.io/migration/)
- [Python SDK v2 client transports](https://py.sdk.modelcontextprotocol.io/client/transports/)
- [Python SDK v2 OAuth for many users](https://py.sdk.modelcontextprotocol.io/client/oauth-many-users/)
- [Python SDK v2 testing](https://py.sdk.modelcontextprotocol.io/get-started/testing/)
