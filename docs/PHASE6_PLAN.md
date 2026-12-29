# Phase 6 — Production Readiness, Intelligence and Integrations

## Architecture assessment

Keep the existing FastAPI, PostgreSQL, SQLAlchemy/Alembic, Next.js App Router and TypeScript stack. The frontend BFF remains the browser boundary: HttpOnly session cookies, CSRF checks on mutations, and backend authorization remain in place.

Phase 5 already provides reusable foundations: user-scoped settings and export, an honest integration catalog with per-user preferences, declarative manual automations, activity events, and Research/Learning models linked to existing Knowledge, Memory, Goals, and Tasks. No OAuth token store, scheduler, notification delivery service, or AI retrieval pipeline is present today. These should be designed as explicit modules with ownership, lifecycle, retries, audit history, and operational visibility before provider features are enabled.

### Dependencies and risks

1. Production configuration, security review, observability, database recovery and CI/deployment readiness are prerequisites for handling third-party credentials or background execution.
2. OAuth architecture and secure token lifecycle precede the first real provider. Provider scopes and disconnect/revocation behavior require provider-specific review.
3. Job execution and persistence precede scheduling and event triggers. Idempotency, retries, and execution history must be part of the foundation.
4. Account/session lifecycle work should precede richer profile and security controls.
5. Notification preferences exist, but delivery and in-app notification storage need separate design.
6. AI memory retrieval depends on clear user controls, retrieval evaluation, and privacy-safe context assembly. Avoid introducing a vector database or paid model provider until measured requirements justify it.

## Milestone sequence

### M0 — Production baseline and risk inventory (complete)
- Validate configuration boundaries and secret handling.
- Add operationally useful structured logs/health signals without sensitive data.
- Establish migration, backup/restore, rollback and CI verification procedures.
- Capture baseline API/query and frontend build behavior.

Assessment and acceptance evidence: `docs/PHASE6_M0_ASSESSMENT.md`. M0 is complete as a documentation/investigation milestone; this does not indicate production deployment readiness.

### M1 — Production hardening baseline
- Define production configuration and secret injection/rotation boundaries.
- Separate liveness from DB readiness and establish bounded health behavior.
- Add structured redacted logs/request correlation and error diagnostics.
- Document backup/restore ownership, retention, RPO/RTO, migration and rollback procedures.
- Add CI verification for backend, frontend, migration and dependency checks.

### M2 — Durable automation execution foundation
- M2-A design: `docs/M2_ARCHITECTURE.md`, `docs/M2_DATA_MODEL.md`, `docs/M2_IMPLEMENTATION_PLAN.md`.
- Follow M2-B through M2-I milestones in the implementation plan; persisted PostgreSQL queue + separate worker is the proposed initial architecture.
- M2-D implementation and local verification are complete. Disposable PostgreSQL 17 integration tests and migration checks passed; hosted CI and production operations were not verified. See `docs/EXECUTION_STATUS.md` for exact evidence and limits.
- M2-E history/detail/attempt and lifecycle-control APIs passed local PostgreSQL 17.12 acceptance and migration checks. M2-F frontend implementation is present and its automated checks pass, but browser/device acceptance remains incomplete; see `docs/EXECUTION_STATUS.md`.
- Keep scheduled/event triggers unavailable until their shared durable execution paths and tests exist.

### M3 — Account and session lifecycle
- Implementation is in the current worktree; acceptance is pending. See `docs/M3_ACCOUNT_SESSION_LIFECYCLE.md`.
- Add persisted, revocable sessions to new password and Google logins; preserve short-lived legacy JWT compatibility, expose account-scoped session inventory/revocation, revoke on logout, and recover the frontend on session 401.
- The separately scoped **M3-P Profile and Settings** work is also present in the current worktree; see `docs/PROFILE_SETTINGS.md`. It adds account-owned profile details and supported general/appearance controls without renumbering M4–M7.
- Email/password changes and account deletion remain unavailable. M3 and M3-P require PostgreSQL migration/integration acceptance and browser review before closure.
- Use fixed access-token expiry; refresh tokens and automatic session renewal remain out of scope.

### M4 — In-app notifications
- Implementation is in the current worktree; acceptance is pending. See `docs/M4_IN_APP_NOTIFICATIONS.md`.
- Persist account-scoped in-app notifications and read state; transactionally create them for task completion and terminal automation outcomes, honoring the existing task/automation preferences.
- No reminders, external email/push/SMS, unsupported-trigger notifications, or generalized event bus are enabled.

### M3 + M4 technology evaluation
- See `docs/ADAPTIVE_INTELLIGENCE_ARCHITECTURE.md` for the longer-term engine boundaries, governance, and technology decisions.
- PostgreSQL is sufficient for current session revocation, shared login limiting, and atomic in-app notifications. Redis and Kafka are deferred pending a measured ephemeral-state, multi-consumer, replay, or throughput requirement.
- LangChain and LangGraph are not needed for account or notification behavior. Evaluate them in later AI/retrieval and agent-workflow milestones, respectively. Rust requires profiling evidence before adoption.
- Current notification writes are same-transaction projections, not an event-stream/outbox implementation. Add a versioned transactional outbox before a second independent event consumer or replay requirement; Kafka can later transport that outbox.

### M5 — OAuth integration architecture
- The official MCP Python SDK `mcp==2.4.1` is pinned. The current worktree includes the v2 Streamable HTTP client boundary, multi-user `OAuthApp` with encrypted PostgreSQL compare-and-set storage, user-scoped connections and grants, expiring per-call approvals, and AI Workspace orchestration that returns approved tool results to the model and requires a fresh approval for every subsequent external call. Local SDK transport and controlled application tests pass. PostgreSQL migration/concurrency acceptance, a real external OAuth/provider exchange, an operational egress proxy, and a verified OS sandbox wrapper remain unverified. See `docs/MCP_INTEGRATIONS.md` and the latest M5 evidence in `docs/EXECUTION_STATUS.md`.
- STDIO requires an operator-configured OS sandbox wrapper and fixed profiles; no wrapper/profile has been configured or tested. The browser cannot provide commands. MCP host allowlisting is in place, but production egress filtering/DNS-rebinding controls remain an operational prerequisite. Tool descriptions/results are untrusted; new tools are denied and every allowed invocation still requires per-call user approval.
- M5 remains incomplete. Acceptance requires a real authenticated user completing an external MCP OAuth flow, discovering and granting tools, and executing a tool through AI Workspace against a controlled local MCP server; PostgreSQL migration/concurrency verification; a live or controlled OAuth callback test; production-grade egress control; and a defined result-continuation/recovery story for multi-step actions. Google Workspace providers and assignment submission are not implemented. No M5 completion is implied by registry metadata or mocked OAuth tests.

### M6 — AI memory retrieval and evaluation
- Current worktree now includes a server-side provider interface and local Ollama adapter for chat and embeddings; bounded lexical, semantic, and hybrid retrieval; provenance/confidence and possible same-title conflict markers; and an authenticated AI Workspace chat route that supplies the assembled, user-scoped memory context to the configured model. Missing provider configuration or failure returns an explicit safe 503; semantic/hybrid retrieval never falls back to lexical results.
- Learning signals include explicit feedback/corrections, AI Workspace context usefulness, labelled retrieval relevance, measured retrieval outcomes, task/automation outcomes and MCP tool-call outcomes. Repeated explicit evidence produces a possible-preference candidate that requires user confirmation and does not mutate runtime state. The Learning UI provides labelled retrieval evaluation and can create a governed proposal from a measured non-regressing candidate. Follow-up runs use the adopted retrieval strategy as their baseline, making post-adoption measurement reproducible. This loop is limited to retrieval ranking; task/tool outcomes do not automatically generate ranking weights, and there is no answer-quality or workflow/tool evaluation. Provider-backed live evidence, PostgreSQL migration/integration checks, and authenticated browser acceptance remain outstanding.
- M6 remains incomplete pending live provider verification, broader defensible evaluation, PostgreSQL migration/integration checks, and authenticated browser acceptance. No vector database, Redis, LangChain, or LangGraph has been added; the embedding interface is a provider boundary, and transient embeddings are computed over a bounded recent candidate set.
- Continue only with explicit user control, reproducible evaluation and isolated candidates. Do not equate stored outcomes or summaries with autonomous learning.

#### AI Gateway foundation — current worktree (not an M5/M6 acceptance claim)
- Free accounts use a per-user Synapse API key while sharing operator-managed Ollama infrastructure. Browser sessions remain the first-party path; keys identify accounts only at a separate developer API route. PostgreSQL-backed entitlements, short-lived concurrency reservations, rate/quota checks and privacy-limited usage records are implemented in the current worktree.
- Personal and operator-provisioned Student entitlements use centrally configured per-account request and concurrency allowances over the same configured Ollama chat/embedding model pool. Student is not payment-backed in v1; its production activation requires measured capacity validation. Multiple Ollama origins use ordered same-provider failover. Hosted premium models, payment processing, provider cost accounting, resource-aware GPU scheduling and provider health dashboards remain unimplemented. A provider failure does not fall back to a paid model.
- Details and current limits are in `docs/AI_GATEWAY_ARCHITECTURE.md`. The new migration and PostgreSQL concurrency behavior need isolated PostgreSQL 17 verification; real Ollama and authenticated browser flows remain unverified.

#### Future architectural direction: adaptive intelligence
The governed architecture direction is documented in `docs/ADAPTIVE_INTELLIGENCE_ARCHITECTURE.md`. It does not authorize autonomous external actions, a particular model provider, or new infrastructure; each engine still requires its own scope and acceptance review.

### M7 — Scale and deployment improvements
- Use observed performance and reliability data to tune queries, caching, deployment, and worker topology.

Rust services, Kafka, complex multi-agent orchestration, and custom-trained models remain separate architecture proposals requiring demonstrated need.

## First concrete implementation milestone

M0 is the first milestone. It is documentation and verification focused: inventory current configuration and deployment assumptions, define a no-secrets operational logging/health baseline, and document backup/restore and migration/rollback steps. It should not add infrastructure or paid services. Before implementation, identify current deployment target and backup ownership; no deployment or production credential work is authorized by this plan.

## Acceptance approach

Each milestone gets scoped tests, a threat/ownership review where relevant, updated execution notes, and a go/no-go checkpoint before the next milestone. Existing Phase 5 behavior should remain covered by regression tests. No public deployment, paid service, or external provider connection is included without explicit authorization.

### M1-D — Backup, recovery, migration and rollback procedures (complete as documentation)
- See `docs/DATABASE_OPERATIONS.md` and `docs/DISASTER_RECOVERY.md` for logical backup/restore, migration safety, operational runbooks, and provisional recovery objectives.
- No scripts, automation, schema changes, provider assumptions, or database operations were introduced. A real restore drill remains required in an isolated non-production environment before production readiness can be claimed.
