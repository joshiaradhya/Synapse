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
- Keep scheduled/event triggers unavailable until their shared durable execution paths and tests exist.

### M3 — Account and session lifecycle
- Improve profile editing, logout feedback, session expiry/revocation visibility and security tests.

### M4 — In-app notifications
- Persist user-scoped notifications and read state; connect only to actual events and existing preferences.

### M5 — OAuth integration architecture
- Threat model callback/state/PKCE, encrypted token storage, refresh/revoke, least-privilege scopes and provider isolation.
- Add one provider only after secrets/configuration and callback environment are available; no paid provider usage without authorization.

### M6 — AI memory retrieval and evaluation
- Define user controls and context policy, implement retrieval/ranking behind explicit interfaces, and evaluate quality with a local test set before expanding capabilities.

#### Future architectural direction: adaptive intelligence
Treat adaptive intelligence as a direction for future design, not an approved implementation scope. Over time, Synapse may adapt the context and assistance it provides using a person's explicit goals, preferences, feedback, and activity. Any proposal should preserve user control, explain where context came from, support correction, and be evaluated for usefulness and privacy. This direction does not authorize autonomous external actions, a particular model provider, or new infrastructure; detailed scope and acceptance criteria require a separate review.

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
