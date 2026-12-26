# Phase 6 M0 — Production Baseline & Risk Inventory

Assessment date: 2026-12-26  
Scope: investigation and documentation only; no application code changed for M0.

## Executive assessment

Synapse has a coherent single-application architecture and strong starting controls for an authenticated MVP. It is **not yet production-deployment ready**: production hosting/topology, secret provisioning/rotation, database-aware readiness, backup/restore ownership and evidence, structured operational telemetry, CI/CD, and deployment/rollback runbooks are not established in the repository.

This assessment is based on repository inspection, not penetration testing, production load testing, cloud configuration review, or an independent live database test. Absence of deployment files is a repository finding; it does not prove that no external deployment configuration exists.

## Current architecture overview

- **Backend:** FastAPI application in `backend/app/main.py`, routers for auth, user-scoped product resources and health/about routes. SQLAlchemy 2-style models and synchronous sessions use PostgreSQL through Psycopg 3. Alembic owns schema migrations.
- **Authentication:** Argon2 via `pwdlib` recommended hasher; JWT bearer tokens are issued by FastAPI. Browser-facing Next.js BFF stores the token in an HttpOnly, SameSite=Lax cookie and forwards it as an Authorization header. Backend validates JWT and resolves user on each protected request.
- **Frontend:** Next.js App Router, React, TypeScript. Protected route group calls FastAPI `/auth/me` server-side. Client calls same-origin BFF routes. Mutations check double-submit CSRF and Origin where Origin is present.
- **Data:** PostgreSQL models carry user IDs; resource handlers generally constrain reads/updates by authenticated user. Alembic migrations cover schema history through Phase 5.
- **Infrastructure:** `compose.yml` defines PostgreSQL 17 with a named data volume and host port. It does not define API/frontend services, health checks, backup jobs, or production deployment configuration.
- **Dependencies:** Python pinned in `requirements.txt`; frontend direct dependencies are pinned/ranged in `package.json` with lockfile. No CI workflow was found in `.github` (directory absent in inspected tree).

## Production-readiness scorecard

Qualitative status, not a numeric score:

| Area | Status | Evidence |
|---|---|---|
| Core modular application | Ready for MVP development | FastAPI routers, Next.js app/BFF, SQLAlchemy models and migrations exist |
| Authentication baseline | Implemented; production review required | Argon2 and signed expiring JWT, HttpOnly browser cookie |
| Authorization/data ownership | Strong implementation baseline; test/route audit should remain continuous | Handlers use `get_current_user` and user-scoped lookups |
| CSRF/cookie baseline | Implemented; proxy deployment assumptions need validation | BFF double-submit + Origin check; SameSite=Lax; Secure derived from request/config |
| Database migrations | Implemented; operational rollout/rollback process absent | Alembic history, PostgreSQL-compatible migration chain |
| Health/readiness | Incomplete | `/health` returns static healthy response and does not query DB |
| Logging/error reporting | Incomplete | No structured logging/error monitoring integration found; database helper uses `print` |
| Secrets/configuration | Development-oriented | Backend reads root `.env`; frontend has API base URL example; no production secret manager contract/runbook |
| Backup/recovery | Not established in repository | No backup/restore scripts or documented RPO/RTO/ownership found |
| CI/CD/deployment | Not established in repository | No workflow/container deployment manifests found |
| Build reproducibility | Partially established | Lockfiles and user-run successful build; build fetches Google Fonts from network |
| Background jobs | Not implemented | No worker/scheduler; Phase 5 manual automations only |
| Scale/performance | Baseline only | Some indexes and pagination; no measured load/query/latency profile |

## Security findings

Severity reflects the observed condition and production impact; recommendations are not labeled vulnerabilities unless evidence supports that claim.

### High — Production secrets have no documented provisioning/rotation boundary (confirmed gap)
- **Component/evidence:** `backend/app/config.py` loads a root `.env`; required `jwt_secret_key` and PostgreSQL credentials are read through Pydantic Settings. `frontend/src/lib/server/config.ts` reads `SYNAPSE_API_BASE_URL`. No production secret-manager or deployment contract was found.
- **Impact:** A production deployment could accidentally reuse development secrets, omit rotation, or expose configuration through an unsafe operator workflow. No actual secret exposure was observed; root `.env` is ignored and was not read as part of this assessment.
- **Remediation:** Define production injection from the host platform’s secret facility, minimum key strength/rotation procedure, access boundaries, and secret-free diagnostics. Validate config at startup without printing values.
- **Production blocker:** Yes, until an approved deployment-specific secret process is documented and configured.

### High — Database backup and restore readiness is unproven (confirmed gap)
- **Component/evidence:** `compose.yml` mounts `postgres_data`; no backup/restore automation or runbook was found.
- **Impact:** Volume persistence alone does not establish recoverability after operator error, disk loss, or corruption.
- **Remediation:** Select backup ownership/location, encryption and retention, define recovery point/time objectives, and rehearse restore into a non-production target.
- **Production blocker:** Yes for any deployment holding user data.

### Medium — Health endpoint is liveness-only but reports generic healthy (confirmed behavior)
- **Component/evidence:** `backend/app/main.py` `/health` returns a static JSON response; it does not test PostgreSQL. `backend/app/database.py` has `test_connection()` but it is not used by health routing.
- **Impact:** Orchestrators/monitoring may consider the API ready while database operations cannot succeed.
- **Remediation:** Keep a cheap liveness endpoint and add a separate bounded readiness check that verifies DB connectivity without exposing internals.
- **Production blocker:** Yes if deployment relies on `/health` as readiness; otherwise operational risk.

### Medium — No structured application logging or centralized error reporting baseline found (confirmed gap)
- **Component/evidence:** Search of application code found no configured logger/structured logging or error-monitoring integration; `backend/app/database.py:test_connection` uses `print`.
- **Impact:** Failures may be difficult to correlate or diagnose. No sensitive values were observed in current logging paths.
- **Remediation:** Add request correlation and structured error logs with explicit redaction; establish retention/access controls. Do not log credentials, JWTs, request bodies by default, or raw secrets.
- **Production blocker:** Strongly recommended before production; not itself a confirmed exploitable vulnerability.

### Medium — JWT revocation/session management is absent (confirmed design limitation)
- **Component/evidence:** `backend/app/security.py` issues stateless access JWTs with expiry and resolves users by ID. There is no server-side session/revocation store. Frontend logout clears browser cookie, while previously copied tokens remain usable until expiration.
- **Impact:** Immediate revocation of a stolen token or one-session logout cannot be guaranteed; current token lifetime is 30 minutes by default.
- **Remediation:** For M2, decide whether short-lived access tokens suffice or add revocable session identifiers/refresh lifecycle with ownership and abuse controls.
- **Production blocker:** Context-dependent; document accepted risk and incident response before deployment.

### Medium — Origin check permits missing Origin when double-submit tokens are valid (confirmed behavior; not automatically a vulnerability)
- **Component/evidence:** `frontend/src/lib/server/csrf.ts:verifySameOrigin` returns success if Origin is absent; `verifyCsrf` still requires a matching random cookie/header pair for mutations.
- **Impact:** Request clients without Origin rely on the double-submit secret being unavailable cross-site. Browser behavior and proxy deployment should be tested; no exploit was demonstrated.
- **Remediation:** Test supported browsers and deployment proxies. Consider strict Origin/Referer policy for browser mutation routes if compatibility permits; preserve non-browser API expectations intentionally.
- **Production blocker:** Review required before public deployment; no confirmed bypass established in this assessment.

### Low — API error fallback can return upstream text to browser (confirmed behavior, bounded)
- **Component/evidence:** `frontend/src/lib/server/backend.ts:parseJsonSafe` returns `{detail: text}` for non-JSON upstream responses, then proxy sends the body/status onward.
- **Impact:** An upstream server/proxy could return implementation detail. Current FastAPI handlers generally emit controlled errors, but infrastructure-generated 5xx bodies may be less predictable.
- **Remediation:** Normalize unexpected upstream non-JSON 5xx bodies to a generic client error while retaining sanitized server-side diagnostics.
- **Production blocker:** No demonstrated secret leak; recommended hardening.

### Low — Build depends on live Google Fonts fetch (confirmed build behavior)
- **Component/evidence:** `frontend/src/app/layout.tsx` imports three `next/font/google` families. A Codex build was blocked by network access; user-run macOS build succeeded (exit 0, with a Tokio panic warning).
- **Impact:** Offline/restricted CI or build environments may fail; build output is not fully network-independent.
- **Remediation:** Decide whether to self-host licensed font files or retain network dependency and make CI network access explicit.
- **Production blocker:** Blocks builds only in restricted environments; not a runtime security issue.

### No confirmed critical vulnerability found in inspected Phase 5 routes

The inspected protected endpoints use `get_current_user`; object lookups and linked Goal/Knowledge/Memory references are generally scoped to the authenticated user. Password hashes are stored, not returned by user response schemas. No real credential or token was found in tracked Phase 5 changes. This is source review, not penetration testing. Continue automated cross-user tests and review new endpoints as they are added.

## Backend assessment

- Routers are modular and registered in `main.py`. Protected resources use FastAPI dependencies and SQLAlchemy session injection.
- `get_db()` reliably closes the session in `finally`; handlers generally commit/rollback around mutations. Transaction patterns are repeated in routers and would benefit from a later shared service pattern only if complexity grows.
- Engine uses `pool_pre_ping=True` but no explicit pool sizing, timeout, or recycle settings. SQLAlchemy defaults therefore define capacity; measure before tuning.
- JWT validation constrains decode to configured algorithm and checks expiry through PyJWT. Password hashing uses `PasswordHash.recommended()`; no plaintext persistence is present.
- Registration has a unique-conflict handler. Current credential error is generic for unknown user/wrong password, though unknown-user path does not perform a dummy password hash and may have timing differences; assess threat model before changing.
- Validation uses Pydantic schemas and DB constraints, including HTTPS research source validation and enum/range constraints.
- SQLAlchemy/HTTP errors are mostly converted to generic route errors. No general structured exception reporting or request ID middleware was found.
- Background execution capability is not present; manual declarative actions are synchronous request work.
- `/health` is not DB readiness; `test_connection()` prints a success line and is not production observability.

## Frontend assessment

- App Router separates auth and protected route groups. Protected layout validates the cookie session by calling `/auth/me` server-side and redirects unauthenticated users.
- BFF keeps access token out of browser JavaScript, forwards it as Bearer server-side, disables fetch caching, clears session cookie on upstream 401, and returns a generic 502 when backend is unreachable.
- Mutating BFF handlers call `verifyCsrf`; that checks Origin when supplied and compares a random double-submit token in constant time. Session cookie is HttpOnly, SameSite=Lax, and Secure depends on request/config. Production reverse-proxy headers must be trusted/configured correctly.
- `apiRequest` uses same-origin credentials and attaches CSRF header for mutations. UI workspaces use loading/error/pending states, though consistency across older modules remains a quality concern.
- Responsive styling and reduced-motion support exist; browser/manual verification has been user-reported for MVP layouts. No automated visual regression suite was found.
- Environment variables exposed to client are not configured via `NEXT_PUBLIC_*`; backend URL is server-side. `.env.example` contains a local URL only.
- Next build uses `next/font/google`; no standalone/container deployment settings are present.

## Infrastructure and dependency management

- Compose runs PostgreSQL 17 with `restart: unless-stopped` and a named persistent volume. It has no healthcheck, TLS, resource bounds, backup job, or application services. Suitable as a development baseline, not a production topology.
- `requirements.txt` is pinned. Frontend has `package-lock.json`; no automated dependency update or vulnerability scan workflow found. This assessment did not run an external vulnerability database scan.
- No Dockerfile, CI workflow, deployment manifest, or rollback procedure found in the inspected repository.
- Root `.env` is ignored and was not opened. Production should not rely on committing or copying local env files.

## Scalability and future architecture

- List endpoints generally support bounded pagination; Phase 5 adds user/status indexes for research, learning, automations, and integrations. Some existing reads (for example export) intentionally materialize full user datasets; export should be bounded/streamed if account sizes warrant it.
- Default SQLAlchemy pool is adequate for local MVP but has no measured concurrency assumptions. Establish load/connection budgets before tuning or adding a pooler.
- Likely early bottlenecks: synchronous DB calls under concurrent request load; large data export; Studio JSON document size (schema has a size limit); and lack of background execution for long work. None has been measured as a current production failure.
- AI API cost-control design should start with provider abstraction, per-user quotas/budgets, request timeouts, usage telemetry without prompt/secret logging, and explicit user controls. No AI inference/provider is currently wired.
- Memory intelligence should begin with current PostgreSQL data and an evaluated retrieval interface; defer vector infrastructure until relevance tests and volume demonstrate need.
- OAuth/MCP should use explicit provider allowlists, least-privilege scopes, state/PKCE, encrypted token storage, refresh/revoke lifecycle, SSRF-safe callback/network policy, and per-user authorization. No provider is currently operational.

## Phase 6 dependency map and recommended sequence

1. **M1 Production hardening baseline:** config/secrets contract, structured redacted logs, liveness/readiness, backup/restore and migration/rollback runbooks, CI checks. Foundation for every later area.
2. **M2 Account/session lifecycle:** session expiry/revocation and profile/logout improvements build on secure deployment/config and observability.
3. **M3 Durable automation infrastructure:** execution records, idempotency, retries and worker boundary before schedule/event triggers.
4. **M4 Notifications:** user-scoped in-app records and delivery contract; can consume durable events from M3.
5. **M5 OAuth/MCP integration architecture and one provider:** only after secrets/token protection and callback deployment are ready.
6. **M6 Advanced AI memory/intelligence:** user controls, retrieval/context policies, evaluation and cost limits; may use existing memory/knowledge data. Provider use requires explicit authorization.
7. **M7 Measured performance/scalability:** tune pool/query/cache/worker deployment using baselines and observed load.

OAuth and automation can proceed in parallel only after M1 controls. Notifications depend on event semantics and benefit from M3. AI depends on privacy controls and evaluation. Avoid Kafka, Rust services, complex orchestration, and custom models absent measured need.

## M0 acceptance criteria

- [x] Repository architecture and current capabilities documented with file-backed evidence.
- [x] Confirmed gaps distinguished from unverified deployment assumptions.
- [x] Security findings classified with impact, remediation, and deployment-blocker status.
- [x] Dependency order and recommended Phase 6 sequence documented.
- [x] First implementation milestone identified without adding infrastructure or paid services.
- [x] No application code or database schema changed for this assessment.

**M0 status: COMPLETE (assessment/documentation scope).** M0 does not mean the product is production-ready; deployment blockers are listed above.
