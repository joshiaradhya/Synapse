# Synapse Execution Status

Last updated: 2026-12-26

## Git Baseline
- Branch: `main`
- Remote: `origin` (`https://github.com/joshiaradhya/Synapse.git`)
- Prior local commits:
  - `f901132` — `feat: complete Synapse core modules through phase 3`
  - `374b68c` — `feat: implement Synapse Studio canvas`
- Remote `origin/main` before Auth Repair push: `5ddec87`

## Milestones
1. **Authentication Repair** — In progress (fixes applied, verifying & committing next)
   - Root causes identified:
     1. Pre-hydration native HTML `<form>` GET submit on `/register` & `/login` leaked `email`, `password`, `confirmPassword` into URL query params and never executed `POST /api/auth/register`.
     2. Missing email `.strip().lower()` normalization on register/login in FastAPI & BFF.
     3. Unconditional `Secure` cookie flag under `NODE_ENV=production` broke loopback HTTP (`next start` on `http://127.0.0.1:3000`).
     4. `?next=` redirect parameter not preserved between `/login` and `/register`.
   - Fixes: `method="post"`, hydration-gated submit buttons (`useSyncExternalStore`), sensitive query-param scrubbing via `window.history.replaceState`, email normalization, `shouldUseSecureCookies(request)`, explicit auto-login error display, `?next=` forwarding.
2. **Phase 5 (Research, Learning, Integrations, Automations, Settings + Responsive Polish)** — Pending
3. **Phase 6 (Production Hardening, Observability, Rate Limiting, Security Headers, Deployment Docs)** — Pending

## Phase 5 Audit (2026-12-26)
- User supplied host verification: `.venv/bin/pytest` 44 passed (1 Starlette/httpx deprecation warning); `.venv/bin/alembic check` reported no new upgrade operations. These were run on the user's macOS host, not independently in this execution environment.
- Independent checks: frontend `npm run typecheck` passed; `npm run lint` passed; `git diff --check` passed.
- Frontend production build attempted and blocked by sandbox process/port restriction in Turbopack (`Operation not permitted` while processing `@xyflow/react` CSS); not a code-level build result.
- Git audit: no staged changes. Existing working tree contains 17 tracked modifications and 17 untracked Phase 5 source/test/migration files. No commit or push made.
- Phase 5 audit remains incomplete: complete source review, responsive/accessibility browser verification, integration workflows, secret/dependency checks, and production build are outstanding. No Phase 6 work started.
- Delivery gate: NOT READY until remaining audit and checks complete.

## Phase 5 Acceptance (2026-12-26)
**PHASE 5 — ACCEPTED AND COMPLETE (MVP SCOPE).**

### Latest user-run host verification
- `.venv/bin/pytest`: 44 passed, 0 failed, 1 Starlette deprecation warning, 2.92 seconds.
- `.venv/bin/alembic check`: passed; no new upgrade operations detected.
- Frontend production build on macOS: exit code 0; all 14 static pages generated. A Tokio task panic was emitted during compilation, but the build completed successfully.

### Codex-run verification
- Frontend TypeScript typecheck: passed.
- Frontend ESLint: passed.
- Research URL regression tests: 2 passed.
- `git diff --check`: passed.
- Codex could not independently run backend tests/Alembic due sandbox denial to local PostgreSQL, and could not complete the production build because Google Fonts fetch was blocked. Host results above are user-provided, not Codex-run.

### User-reported manual verification
- Research workflows, including project/source persistence, HTTPS source links, and deletion: passed.
- Learning workflows: passed.
- Integration catalog and arXiv pin persistence: passed; OAuth providers remain unavailable.
- Manual automation workflows: passed; scheduled/event triggers are rejected as unsupported.
- Tasks → Activity → Home workflow: passed.
- Responsive mobile, tablet, and desktop layouts: passed.
- Keyboard navigation: passed after enabling Safari/macOS keyboard accessibility settings; no app code change was required.
- Account isolation: user-confirmed passed.
- Settings core functionality: passed.

### Deferred to Phase 6
- Third-party OAuth integrations.
- Scheduled/event automation execution.
- Richer profile and logout UX.
- Actual notification delivery.
- Advanced AI memory-context behavior.

This acceptance is for the Phase 5 MVP scope and relies on the user-run host and manual verification listed above.

## Phase 5 Defect Fixing (2026-12-26)
- User-reported macOS production build: `cd frontend && npm run build` exited 0; compilation, TypeScript, page data collection, all 14 static pages, and final optimization succeeded. User observed an internal Tokio task panic during compilation; recorded as successful but not clean.
- Backend Research source validation tightened to HTTPS only with hostname validation and rejection of credentials/control characters. Backend host checks need rerunning because backend schema changed.
- Current execution pass remains in progress. No commit/push or Phase 6 work performed.

## Phase 5 Host Verification Update (2026-12-26)
- User-reported host results after Research URL schema change: `.venv/bin/pytest` — 44 passed, 1 Starlette deprecation warning, 0 failures, 2.91s; `.venv/bin/alembic check` — success, no new upgrade operations. Not independently run in this environment.
- Additional changes in this pass: frontend Research source URL validation (HTTPS + hostname) and busy-state duplicate-submit guard; backend Phase 5 regression test expanded for insecure/malformed URL cases.
- Checks run here after edits: `npm run typecheck` passed; `npm run lint` passed. Frontend test framework is not configured in package scripts/dependencies; no frontend test command exists. `git diff --check` pending final run.
- Because backend Phase 5 test file changed, rerun `.venv/bin/pytest` on the Mac. No migration/model change in this pass, so `alembic check` remains advisable but the schema itself was not changed.
- Async error handling and exhaustive file-by-file audit remain in progress; Phase 5 delivery gate remains NOT READY. No Phase 6, commit, or push.
- User-reported latest host pytest after backend test changes: `.venv/bin/pytest` — 44 passed, 1 Starlette deprecation warning, 0 failures, 2.93s. Host-run only; not independently executed here.
- Frontend action wrapper work started in Automations and Research; typecheck passed after these edits. Learning action-level handling and full module audit remain incomplete. Do not treat Phase 5 gate as passed.

## Phase 5 Implementation Update (2026-12-26)
- Recorded user-run backend pytest: 44 passed, 1 Starlette deprecation warning, 0 failures, 2.93 seconds. Not independently executed by Codex.
- Added guarded async action handling in Automations, Research, and Learning mutations: pending guards, user-visible error state, `finally` cleanup, response-shape checks for create/run/update actions, and local state updates only after successful responses.
- Extracted Research HTTPS URL validation to `frontend/src/lib/research-url.ts`; added zero-dependency Node regression tests at `frontend/tests/research-url.test.mjs` (2 tests, passed via `node --experimental-strip-types --test tests/research-url.test.mjs`). Covers valid HTTPS, empty optional value, and unsafe/malformed schemes/hosts.
- Codex-run checks after edits: `npm run typecheck` passed; `npm run lint` passed; Node URL tests 2/2 passed; `git diff --check` passed.
- Backend test file remains modified; rerun `.venv/bin/pytest` on macOS. No backend application schema/model changes since the last host pytest. Alembic check remains previously user-run and successful.
- Remaining: full browser/device verification and full final audit; frontend production build not rerun in this environment due prior sandbox Turbopack process/port restriction. Phase 5 gate NOT READY. No commit/push/Phase 6.

## Final Phase 5 Audit Update (2026-12-26)
- User-run host pytest (latest supplied): `.venv/bin/pytest` — 44 passed, 0 failed, 1 Starlette deprecation warning, 2.96 seconds. This result predates the latest automation-trigger test/backend change and is not a Codex-run result.
- Confirmed and fixed an automation honesty defect: event/scheduled trigger configurations could previously be manually executed as if triggered. `/automations/{id}/run` now returns HTTP 409 for non-manual trigger types with an explanatory message. Added a regression assertion to `backend/tests/test_phase5.py`.
- Codex-run after current changes: frontend typecheck passed; ESLint passed; Research URL Node tests 2 passed, 0 failed; `git diff --check` passed.
- Host action required: rerun `.venv/bin/pytest` because `backend/app/routers/workspace_ext.py` and `backend/tests/test_phase5.py` changed. Alembic schema was not changed in this latest audit fix; previous host `alembic check` remains applicable.
- Production build not rerun here; prior Codex build attempt was sandbox-blocked during Turbopack process/port operation. User-reported Mac build previously exited 0 with Tokio panic qualification.
- No browser/device testing performed. Manual responsive, keyboard/focus, accessibility, and end-to-end cross-module workflow verification remains outstanding.
- Phase 5 delivery gate remains NOT READY pending host pytest after latest backend edit, build/browser verification, and completion of remaining integration workflow audit. No commit, push, or Phase 6 work.
- Latest Codex production build attempt: `npm --prefix frontend run build` failed because the environment could not fetch Google Fonts (Instrument Serif, Inter, JetBrains Mono) from fonts.googleapis.com; this is a network restriction. No font or build behavior was changed to bypass it.

## Keyboard Accessibility Remediation Review (2026-12-26)
- Sidebar inspection: route items are native Next.js `Link` elements, brand is a Link, and sign-out/collapse/menu actions are native buttons. This provides sequential Tab, Enter activation, and Space for buttons without custom key handlers. Active route uses `aria-current="page"`.
- Shared UI inspection: Button renders a native button; Input renders a labeled native input. Global `:focus-visible` outline is present; input focus also has border/ring treatment. No code-reviewed click-only sidebar navigation was found.
- Browser keyboard behavior was not independently tested by Codex; user-reported manual findings are not considered resolved without browser retest. Mobile drawer focus trapping/restoration also remains to be manually checked.
- Automated accessibility-related checks are limited to typecheck/lint and source review; no browser automation or dedicated accessibility scanner is configured.

## Keyboard Navigation Investigation (2026-12-26)
- User reports Safari keyboard navigation skips sidebar links and Enter does not activate focused controls. Source audit found sidebar items are native Next.js links, with no `tabIndex` overrides, click-only navigation, or global handler preventing navigation keys. Sidebar is visible at `md` and above; mobile drawer mounts only when opened.
- Attempted rendered-browser inspection via Safari automation, but it timed out before returning DOM/accessibility state. Therefore no rendered tab-order or Enter/Space behavior was reproduced, and no speculative code change was made.
- Likely environment-dependent factor to verify: Safari/macOS keyboard navigation settings can limit Tab focus to text controls unless full keyboard access / “press Tab to highlight each item” is enabled. This is a hypothesis, not confirmed root cause.
- Codex-run automated verification in this turn: source inspection only; no files changed. `git diff --check` passed in the prior task state. Browser verification remains pending, including desktop Tab from address bar, Enter on sidebar links, button Enter/Space, and mobile drawer focus entry/close/return.

## Phase 5 Final Delivery Audit (2026-12-26)
### User-run host verification (not independently run)
- Latest supplied pytest: 44 passed, 0 failed, 1 Starlette deprecation warning, 2.94 seconds. This result predates latest automation guard changes.
- User-reported Mac frontend production build: exit code 0; all 14 static pages generated.
- User-reported manual: Research creation/source persistence/HTTPS links/deletion; Learning workflows; arXiv pin persistence; Automations manual testing; Tasks → Activity → Home; mobile/tablet/desktop responsive layouts; keyboard navigation after enabling Safari/macOS keyboard accessibility; account isolation. Settings core functionality passed; richer profile/logout experience deferred.

### Codex-run checks
- Frontend typecheck and ESLint: passed in prior/current runs.
- Research URL tests: 2 passed, 0 failed.
- `git diff --check`: passed.
- Backend pytest attempted in this sandbox: collection failed because `backend/test_db.py` cannot connect to localhost PostgreSQL (`Operation not permitted`). This is not a test failure result; backend suite did not run here.
- Alembic check attempted: blocked by the same PostgreSQL sandbox access restriction.
- Production build attempted: blocked because Google Fonts requests could not reach fonts.googleapis.com. User-reported Mac build is successful as above.

### Security and limitations
- All new backend endpoints reviewed use `get_current_user`; resource queries and linked Goal/Knowledge/Memory lookups are user-scoped. Frontend mutations pass through CSRF verification in the BFF and authenticated backend proxy; backend independently authenticates requests.
- Research source URL is HTTPS validated on backend and frontend; external links use `noopener noreferrer`.
- Integrations are catalog/preferences only, without OAuth or stored provider credentials. Planned automation triggers are rejected by the manual runner (HTTP 409); no scheduler exists. Settings notifications/auto-context are preferences only; richer profile and logout UX deferred.
- Browser/manual results above are user-reported. Codex did not reproduce visual or keyboard workflows in a browser in this environment.
- Current working tree remains uncommitted. Phase 5 gate remains NOT READY: latest backend automation change requires user Mac `.venv/bin/pytest`; latest Alembic check and production build need host confirmation after the backend change; broader full workflow/browser verification remains user-reported rather than independently reproduced. No Phase 6.

## Phase 6 M1-A — Production Configuration and Secrets (in progress)
- Added explicit backend `ENVIRONMENT` and `DEBUG` settings. Production mode does not load the repository-root `.env`; required DB/JWT fields must come from process environment. Added validation for production JWT/database secret minimum lengths, HS256 algorithm, positive token lifetime, valid DB port, HTTPS frontend origin, disabled debug, and secure-cookie policy. Pydantic validation hides input values in errors.
- Added frontend server config validation: backend URL must be absolute HTTP(S), HTTPS in production; production cannot set `SYNAPSE_COOKIE_SECURE=false`. Fixed loopback cookie exception so it is development-only.
- Added root `.env.example` and expanded `frontend/.env.example`; documented variable ownership, secret classification, local setup, provisioning/rotation recommendations, and deployment-specific decisions in `docs/DEVELOPMENT_GUIDE.md`.
- Added `backend/tests/test_config.py`: valid dev/prod, weak/missing JWT secret, weak DB secret, unsafe prod debug/cookie/origin, invalid port.
- Codex-run verification: `.venv/bin/pytest backend/tests -q` — 52 passed, 1 Starlette deprecation warning, 3.84s; frontend typecheck passed; frontend ESLint passed; `git diff --check` passed.
- No database schema changes. No secret values were read, changed, or reported. No commit/push. Stop point is M1-A; M1-B not started.

## Phase 6 M1-B — Database Readiness and Safe Errors (complete)
- Added `/health/live` as DB-independent liveness; retained `/health` as the same compatibility liveness response. Added `/health/ready` with a lightweight `SELECT 1`; DB failure rolls back and returns generic HTTP 503.
- Added safe FastAPI validation errors that omit submitted input values and a generic unexpected-exception response; explicit HTTP exceptions retain their status/detail. Readiness does not expose SQL/connection internals.
- BFF parser preserves JSON payloads/statuses, but replaces malformed/non-JSON upstream bodies with generic safe details. Backend-unavailable path remains generic 502.
- Tests added for DB-independent liveness, readiness success/failure without real DB, sanitized readiness response, and BFF safe malformed/empty/success JSON parsing.
- Codex-run backend: `.venv/bin/pytest backend/tests -q` — 55 passed, 1 Starlette deprecation warning, 3.78s.
- Codex-run frontend: typecheck passed; ESLint passed; Node regression tests 5 passed (2 research URL + 3 upstream parser); `git diff --check` passed.
- No schema/migration change. M1-B complete; M1-C not started. No commit/push.

## Phase 6 M1-C — Structured Logging and Observability (complete)
- Added standard-library logging configuration with one marked root handler, readable development formatting, and JSON production formatting. Records include timestamp, severity, service, environment, event, request ID and applicable HTTP fields.
- Added validated `X-Request-ID` middleware: accepts 1–64 safe ASCII characters or generates UUID hex; response echoes it. `ContextVar` isolates concurrent request context.
- Unexpected exceptions log route/method/status and exception class only (no exception message or traceback); client response remains generic. Readiness DB failures log generic SQLAlchemy category without connection/SQL details. No request/response bodies are logged.
- BFF forwards/returns request IDs and emits structured server-side JSON only on upstream transport failure; no auth/token/body data is included.
- Added backend tests for request IDs, malformed/oversized IDs, concurrent context isolation, safe structured format, and idempotent logging initialization. Existing health/error tests remain passing.
- Codex-run checks: `.venv/bin/pytest backend/tests -q` — 62 passed, 1 Starlette deprecation warning, 4.95s; frontend typecheck passed; ESLint passed; Node tests 5 passed; `git diff --check` passed.
- Limitations: logs go to process stdout/stderr; no external sink, retention, alerting, or platform integration is configured (intentionally deferred). Frontend API/auth routes outside the shared protected proxy do not yet consistently propagate IDs. M1-C complete; M1-D not started. No commit/push.

## Phase 6 M1-D — Backup, Recovery, Migration and Rollback (complete as documentation)
- Added `docs/DATABASE_OPERATIONS.md` with PostgreSQL 17 logical custom-format backup, protected credential handling, encryption/storage/retention recommendations, archive verification, isolated restore, and operational failure procedures.
- Added `docs/DISASTER_RECOVERY.md` with provisional unapproved RPO 24h/RTO 8h, failed migration/deployment and full restore runbooks, app/schema compatibility guidance, and recovery checklist.
- Updated `docs/PHASE6_PLAN.md`. No backup helper script was added because safe production scheduling/credentials/storage are deployment-specific and the docs already give controlled commands.
- No database command, migration, application code, or data was changed. A disposable-database restore drill is not performed and remains a prerequisite before claiming recovery readiness.
- Verification: `git diff --check` passed; documentation command/secret-safety review completed. No application test suite needed because only documentation changed.
- M1-D complete as procedure documentation only; M1-E not started; no commit/push.

## Phase 6 M1-E — CI Pipeline and Automated Verification (in progress)
- Added `.github/workflows/ci.yml` for main pushes and PRs targeting main. Backend job uses disposable PostgreSQL 17, Python 3.14, full backend tests, migration history/heads, fresh upgrade and Alembic check. Frontend job uses Node 22/npm ci, typecheck, ESLint, Node regression tests and production build. Repository job checks tracked env files, private-key markers and diff whitespace.
- Added `docs/CI.md` describing environment, local commands, network/font dependency, limitations and branch protection recommendations. No deployment action or paid scanner added.
- Local verification results to follow after workflow validation. CI uses test-only placeholder credentials and no production connection.

## Phase 6 M1-E — CI Pipeline and Automated Verification (implemented)
- Added `.github/workflows/ci.yml` with least-privilege `contents: read`, main push/PR triggers, concurrency cancellation, Python 3.14 and Node 22 caches.
- Backend CI uses an isolated PostgreSQL 17 service and test-only values; runs `backend/tests`, Alembic history/heads, fresh upgrade, and schema check. Frontend CI runs npm ci, typecheck, ESLint, Node tests, and production build. Repository job rejects tracked `.env` files/private-key markers and runs patch whitespace check.
- Added `docs/CI.md` with triggers, variables, local equivalents, diagnostics, limitations, font network dependency, and branch-protection recommendation. No branch protection or deployment configured.
- Codex local results: backend `backend/tests` — 62 passed, 1 deprecation warning, 3.57s; Alembic history/heads — passed; frontend typecheck — passed; ESLint — passed; Node tests — 5 passed; workflow YAML parsed; `git diff --check` passed.
- Frontend production build attempted but blocked by sandbox Turbopack process/port restriction (`Operation not permitted`) while processing React Flow CSS. CI hosted runner should permit the required process operation, but build also depends on network access to Google Fonts as documented. No typography or security workaround was applied.
- M1-E implemented; no commit/push. M2 not started.

## Phase 6 M2-A — Durable Automation Architecture and Data Model (design complete)
- Audited existing Automation model/schema/routes/UI/API/migration; retained compatibility requirements are documented. Existing manual actions remain synchronous and user-scoped; schedule/event triggers remain rejected.
- Added `docs/M2_ARCHITECTURE.md` (PostgreSQL-backed queue + separate worker proposal, lifecycle state diagram, reliability/security trade-offs), `docs/M2_DATA_MODEL.md` (definition extensions, execution and attempt entities, constraints/indexes/ownership/retention), and `docs/M2_IMPLEMENTATION_PLAN.md` (M2-B through M2-I with acceptance criteria).
- Updated `docs/PHASE6_PLAN.md` to link the M2-A design and sequence.
- Design only: no application code, migrations, schema, tests, database, commit, or push changes. `git diff --check` passed.
- M2-A design complete; implementation status is recorded below.

## Phase 6 M2-B — Durable Automation Execution Data Model
- Added SQLAlchemy models for `automation_executions` and `automation_execution_attempts`; retained the existing Automation fields and API behavior. Registered models in the shared metadata.
- Added Alembic revision `c8d49a2f10e6` (parent `a7c4e2f91b38`) with the two tables, ownership/idempotency/attempt constraints, and queue, stale-lease, history, and attempt-lease indexes. Automation ownership and retry lineage use composite foreign keys so both must remain within the same user and automation. Attempts cascade only when their execution is intentionally deleted; automation and user ownership references are restrictive.
- No frontend, route, service, worker, execution API, or existing automation behavior changed. No database was reset and no live migration was applied.
- Codex-run: `.venv/bin/pytest backend/tests -q` — 72 passed, 1 Starlette deprecation warning, 2.76s. This includes model/default, required-field, relationship, cross-user ownership, retry-lineage, idempotency, status/attempt/lease constraint, index, and existing regression coverage. `alembic history` and `alembic heads` — passed; `c8d49a2f10e6` is the sole head. `.venv/bin/alembic upgrade a7c4e2f91b38:c8d49a2f10e6 --sql` — passed and generated the PostgreSQL DDL offline. `git diff --check` — passed.
- Earlier Codex database-backed verification was blocked because the sandbox denied PostgreSQL connections to localhost:5432. This limitation was resolved by the user-run disposable PostgreSQL verification below. The Alembic environment’s base-to-head offline SQL command still cannot run because the historical initial migration calls database inspection; the new revision’s parent-to-head offline SQL command succeeded. Migration was manually authored to match the model metadata and reviewed.
- User-run host verification on disposable PostgreSQL 17 database `synapse_m2b_verify`: the fresh migration chain upgraded successfully through Phase 5 parent `a7c4e2f91b38`; revision `c8d49a2f10e6` applied successfully. Both `automation_executions` and `automation_execution_attempts` were inspected against the live database. Ownership, retry-lineage, idempotency, status, positive-attempt, and lease constraints were confirmed, along with claim, stale-lease, history, and attempt-lease indexes. `alembic check` reported no new upgrade operations. Downgrade to `a7c4e2f91b38` and re-upgrade to `c8d49a2f10e6` both succeeded; final `alembic check` succeeded. User-run backend suite: 72 passed, 1 existing Starlette deprecation warning.
- M2-A does not give a numeric `max_attempts` ceiling or default. The schema requires a positive integer and deliberately does not invent a retry policy; M2-C must define and enforce the operational cap before executions are enqueued.
- M2-B implementation and live PostgreSQL verification are complete. M2-C has not started.

## Phase 6 M2-C1 — Execution Service Foundation
- Added `Automation.definition_version` (default 1) so each immutable execution snapshot records the definition revision it captured. Automation PATCH increments the version only for semantic fields (`name`, trigger, action, or action label); enable/disable changes do not increment it.
- Added `backend/app/services/automation_execution.py` as a transactional, user-scoped execution creation boundary. It locks/loads the owned automation, validates enabled/manual/action eligibility, captures minimal action-specific data, accepts a validated idempotency key, and returns the existing execution for a repeated key. The database unique key remains the concurrency enforcement boundary. Service creation flushes but does not commit.
- Set the operational retry policy to default `max_attempts=3`, maximum `10`, and added database enforcement. Added state-transition validation for the M2 lifecycle and fixed safe error categories/summaries; raw exception details are ignored by serialization. This service does not claim or execute jobs.
- Added Alembic revision `d4e7b91c62a0` (parent `c8d49a2f10e6`) to add the automation definition version and replace the positive-only attempt check with the 1–10 bound.
- Kept the current synchronous `/automations/{id}/run` route and existing UI contract unchanged. The durable create service is not wired into that route yet: without the later worker, doing so would leave records queued indefinitely and break immediate task/activity behavior. No worker, lease/claim flow, scheduling, event trigger, frontend, or execution-history API was added.
- Codex-run: focused service tests — 25 passed, 1 Starlette deprecation warning; full `.venv/bin/pytest backend/tests -q` — 97 passed, 1 Starlette deprecation warning, 3.31s. Tests cover creation/snapshot stability, ownership rejection, duplicate idempotency, max-attempt bounds, unavailable automation states, legal/illegal transition validation, safe error serialization, definition-version increments, and database retry limits. `alembic history`/`heads` — passed; `d4e7b91c62a0` is the sole head. `.venv/bin/alembic upgrade c8d49a2f10e6:d4e7b91c62a0 --sql` — passed. `git diff --check` — passed.
- Live `alembic check` was attempted but blocked because this environment cannot connect to localhost PostgreSQL (`Operation not permitted`). The new migration has not been applied to a live or disposable PostgreSQL database in this milestone; live migration/model parity remains a host-side verification item.
- M2-C1 is implemented. State transition validation is present, but state mutation under worker lease ownership is deferred to M2-D. No commit or push; M2-C2/M2-D work has not started.

## Phase 6 M2-C2 — Shared Action Registry and Transaction Boundary
- Added a central immutable registry for the operational `create_task` and `record_activity` actions. Each action has a frozen Pydantic configuration model; snapshot creation and execution both validate the same registry definition. `notify_planned` is rejected by the durable execution snapshot path and remains an explicit `skipped_not_connected` result on the legacy synchronous route.
- Refactored `/automations/{automation_id}/run` to use the shared snapshot builder and action executor for operational actions. It remains synchronous and returns the existing `AutomationResponse`. The executor stages task/activity writes without committing; the route flushes and refreshes the automation, then commits once. Configuration, SQLAlchemy, and unexpected exceptions roll back and produce safe HTTP errors without raw internal details.
- Added registry tests for valid action configurations, unknown/unavailable actions, task/activity effects, caller-owned transaction behavior, legacy response behavior, and an injected failure proving task/activity plus `last_status`/`last_run_at` are rolled back. Existing ownership checks and Phase 5 behavior remain covered. No model/schema/migration, frontend, enqueue, worker, lease, or scheduler changes were made.
- Codex-run focused tests: `.venv/bin/pytest backend/tests/test_automation_actions.py backend/tests/test_automation_execution_service.py -q` — 39 passed, 1 Starlette deprecation warning, 0.45s. Full backend suite: `.venv/bin/pytest backend/tests -q` — 111 passed, 1 Starlette deprecation warning, 3.25s. `git diff --check` — passed. Alembic checks were not run because this milestone changed no model or schema.
- M2-C2 is implemented. Durable enqueue activation remains coordinated with M2-D; no worker responsibilities or frontend contract changes were introduced. No commit or push.

## Phase 6 M2-D — Durable Automation Worker (implementation present; acceptance blocked)

### Implemented work
- Added the PostgreSQL worker registry model and migration `e2a6d94b7c31` (parent `d4e7b91c62a0`), with `starting`, `ready`, and `draining` lifecycle, database-generated heartbeat values, supported action capabilities, schema/action registry versions, and a readiness index.
- Added shared monotonic run ordering in migration `f3b7a1e9c420` (parent `e2a6d94b7c31`): `automations.run_sequence` and `automation_executions.run_sequence`, deterministic backfill, unique per-automation execution sequence, and checks. Legacy synchronous `/run` allocates the sequence in its existing transaction; new durable idempotency intents allocate one sequence and replays do not.
- Added migration `b6a4e2d9c710` (parent `f3b7a1e9c420`) enforcing `attempt_count <= max_attempts`. Current Alembic head is `b6a4e2d9c710`.
- Added a separate worker entry point (`.venv/bin/python -m backend.app.worker`). It does not start from FastAPI and does not apply migrations. It validates database/schema/action compatibility before reporting ready, heartbeats the registry, stops claiming when draining, and leaves unfinished leases for recovery after shutdown grace.
- Added bounded `FOR UPDATE SKIP LOCKED` claim service, ordered row locks (worker registry → automation → execution → attempt), atomic attempt creation, database-clock lease/recovery operations, lease fencing, stale attempt abandonment, bounded retries, disabled-automation cancellation, and shared allowlisted task/activity execution. Action effects and successful execution state commit together. Legacy summary writes are guarded by the shared run sequence.
- Added fail-closed `POST /automations/{automation_id}/executions` with UUID idempotency, saved-definition snapshots, `202` for new rows, `200` plus `Idempotency-Replayed: true` for replays, and `503` with no insert if a ready compatible worker cannot be confirmed. Existing synchronous `/run` response behavior remains unchanged. BFF forwards only a validated idempotency key for the exact execution route; no execution-history UI/API was added.
- Added PostgreSQL-only tests marked `postgres`, a guarded `SYNAPSE_TEST_DATABASE_URL` fixture, CI PostgreSQL 17 integration invocation, worker settings in `.env.example`, and worker/test operation instructions in `docs/DEVELOPMENT_GUIDE.md`. Existing M2-A architecture/data model documents were retained and extended with implementation addenda; the pre-existing uncommitted Phase 6 plan changes were retained.

### Codex-run verification in this environment
- `.venv/bin/pytest backend/tests -q` — **121 passed, 19 skipped, 1 Starlette deprecation warning, 21.10 seconds**. The skipped tests are the PostgreSQL-marked integration cases because `SYNAPSE_TEST_DATABASE_URL` is not configured; therefore they did not prove PostgreSQL locking or concurrency behavior.
- `.venv/bin/python -m compileall -q backend/app backend/tests` — passed.
- `.venv/bin/alembic history` and `.venv/bin/alembic heads` — passed; `b6a4e2d9c710` is the sole head.
- `.venv/bin/alembic upgrade d4e7b91c62a0:head --sql` — passed as offline PostgreSQL SQL generation (91 lines). No live upgrade or `alembic check` was run.
- `npm --prefix frontend run typecheck` — passed.
- `npm --prefix frontend run lint` — passed.
- `node --experimental-strip-types --test frontend/tests/*.test.mjs` — **8 passed, 0 failed**. Node emitted module-type performance warnings for TypeScript test imports; no test failures.
- `git diff --check` — passed.

### Blockers and remaining acceptance work
- The mandatory PostgreSQL 17 integration suite was explicitly attempted with `.venv/bin/python -m pytest backend/tests/postgres -m postgres -q` and reported **19 skipped, 0 executed** because `SYNAPSE_TEST_DATABASE_URL` is unset. `docker ps` was attempted, but the sandbox denied access to the local Docker socket (`permission denied while trying to connect to ... docker.sock`); there is no approved disposable PostgreSQL endpoint available here. Do not interpret the skips as successful PostgreSQL tests.
- Before M2-D acceptance, run the PostgreSQL 17 suite against a disposable database named for test/CI/verify/integration using `SYNAPSE_TEST_DATABASE_URL`, and run a fresh migration upgrade, `alembic check`, downgrade/re-upgrade as appropriate, and the suite against that migrated database. The test fixture itself creates schema from metadata and is not a migration test.
- CI workflow changes are present but no hosted GitHub Actions run was observed. Confirm the PostgreSQL job actually executes and passes; local SQLite success is insufficient.
- Worker process startup/shutdown, crash/restart, database outage/reconnect, lock-order races, concurrent same-key API requests, disable-versus-action race, older durable completion after a newer synchronous run, and the full D1–D6 PostgreSQL acceptance matrix remain unverified until that suite runs. No claim is made that M2-D is complete or delivery-ready.
- Existing automation hard deletion was not changed; durable history can make a delete fail under existing restrictive foreign keys. An archive/delete policy remains a prerequisite for a later history workflow. No M2-E APIs, user-facing retry/cancel, scheduled/event triggers, or new action types were added.
- No commit or push was made.

### M2-D PostgreSQL regression follow-up
- Fixed the worker readiness action predicate to use PostgreSQL JSONB containment (`@>`) explicitly while retaining a JSON-aware SQLite `json_each` predicate. The readiness query still requests `FOR SHARE`. Added dialect-compilation regression tests that reject `LIKE` behavior.
- Fixed the session-loss test to keep the target session checked out in an open transaction, obtain the terminator PID from a second session, assert the backend PIDs differ, terminate the target, and verify its next query fails.
- Codex-run focused predicate tests: 2 passed. Focused PostgreSQL selection: 5 skipped, 14 deselected because `SYNAPSE_TEST_DATABASE_URL` is unavailable. Complete PostgreSQL suite: 19 skipped for the same reason. Complete backend suite after the final test edit: 123 passed, 19 skipped, 1 Starlette deprecation warning, 3.92 seconds. `compileall` and `git diff --check` passed.
- PostgreSQL 17 readiness/enqueue/session-loss behavior remains unverified in this environment; no disposable database URL was configured. No migrations or schema were changed.

### M2-D recovery-test identity-map correction
- Root cause: the session-loss test updated lease timestamps with SQL and committed, but reused `pg_db`, whose SQLAlchemy identity map still held the execution object with its original future `lease_expires_at`. Recovery's DB candidate scan found the row, then its ORM execution lookup returned that cached object; the `execution.lease_expires_at >= now` guard therefore returned `False` before inspecting the attempt. The runtime recovery loop creates a fresh session, so this was test setup, not a production recovery predicate defect.
- Corrected the test setup with `pg_db.expire_all()` after the lease update commit, so recovery evaluates the committed expired values. The test still confirms a distinct terminator connection, target-session failure, stale-attempt recovery, and a second claim.
- Codex-run focused PostgreSQL selection: 5 skipped, 14 deselected; full PostgreSQL suite: 19 skipped, because `SYNAPSE_TEST_DATABASE_URL` is not configured in this environment. Full backend suite: 123 passed, 19 skipped, 1 Starlette deprecation warning, 3.63 seconds. `compileall` and `git diff --check` passed.
- The corrected session-loss test has not been executed against PostgreSQL here. No production recovery code, migrations, or schema were changed.

## M2-D Final Read-Only Audit and Host Verification

### Latest user-run verification (supersedes the earlier local PostgreSQL skips)
- Focused session-loss test: **1 passed**.
- Focused PostgreSQL selection: **5 passed, 14 deselected**.
- Complete PostgreSQL 17 integration suite: **19 passed**.
- Complete backend suite: **142 passed**.
- One existing Starlette deprecation warning.
- `git diff --check`: passed.
- These results were supplied by the user and are not Codex-run results. Earlier Codex runs that skipped PostgreSQL cases accurately describe the earlier sandbox state only; they are superseded for current suite evidence by this host-run result.

### Audit findings and remaining gates
- **Medium — recovery sweep liveness:** `recover_one_expired()` selects only the oldest expired candidate. If its automation, execution, or attempt row is locked, `SKIP LOCKED` yields no row and the function returns `False`; the worker loop treats that as “no more work” and breaks the sweep. Other expired executions are deferred while the same candidate remains locked. This is a concrete contention/liveness defect. A bounded scan that continues past locked candidates and a competing-sweeper regression test are needed before calling recovery fully robust. No application code or tests were changed during this read-only audit.
- **Coverage gap — race cases:** the PostgreSQL suite covers sequential disable-before-action and summary ordering by manually advancing `run_sequence`, but does not exercise a concurrent disable-versus-action race or a real synchronous `/run` racing/completing against durable execution. It also lacks a competing recovery-sweeper test and a full worker-process start/drain/restart test. The reported 19 passing tests do not cover those cases.
- **Migration evidence gap:** the PostgreSQL test fixture builds schema from model metadata and writes the expected Alembic revision marker; it does not test the M2-D migrations. Offline SQL generation was previously recorded, but no current user-run disposable-database upgrade, downgrade/re-upgrade, or `alembic check` result was provided. The CI workflow contains those commands, but no hosted GitHub Actions result is claimed.
- **Low — stale source documentation:** the module docstring in `backend/app/services/automation_execution.py` still says worker claiming and execution are future work, although M2-D implements them. It was not changed during this read-only audit.
- The worktree contains untracked Python `__pycache__`/`.pyc` artifacts under `backend/app/worker/` and `backend/tests/postgres/`; exclude generated bytecode from any milestone commit. They were not removed during this audit.
- No production deployment, hosted CI run, production capacity validation, or external-side-effect exactly-once guarantee is claimed. The implementation continues to provide at-least-once attempts; M2-E APIs, schedules, event triggers, OAuth, and notification delivery remain out of scope.

### Audit verdict
- The main implementation follows the approved separate PostgreSQL worker, readiness-gated enqueue, immutable snapshot, shared run-sequence, lock-order, lease-fencing, and M2-C3 response-contract design.
- **M2-D is not ready for its milestone commit** until the recovery sweep liveness issue and the listed high-value concurrency/migration verification gaps are resolved. No application code, migration, test, or architecture document was changed during this audit; only this execution-status evidence was added.

## M2-D Recovery Liveness Fix (implementation; PostgreSQL run pending)
- Replaced one-candidate recovery with a bounded 32-candidate nonlocking scan. Each candidate is attempted once in that scan; lock misses roll back and continue to the next candidate while preserving Automation → Execution → Attempt order and `SKIP LOCKED`. Revalidation uses refreshed ORM state. The worker runtime performs one bounded scan per recovery sweep rather than reselecting the oldest candidate in a loop.
- Added PostgreSQL integration regression `test_recovery_skips_locked_oldest_and_recovers_other_candidates`: it holds the oldest automation row lock in another session, checks the second execution is recovered, releases the lock, and checks the oldest execution is then recovered. Updated the execution service module docstring to reflect that worker processing now lives in the worker service.
- Codex-run focused regression: **1 skipped** because `SYNAPSE_TEST_DATABASE_URL` is unavailable. Complete PostgreSQL suite: **20 skipped**. Full backend suite: **123 passed, 20 skipped**, 1 existing Starlette deprecation warning, 3.70 seconds. Focused JSON predicate tests: 2 passed. `compileall` and `git diff --check` passed.
- Migration commands were not run because no disposable PostgreSQL URL is configured; no migrations or schema changed. PostgreSQL contention behavior remains unverified here.
- Existing Python bytecode paths are ignored by `.gitignore` (`__pycache__/` and compiled `.pyc` patterns); no paths are staged. No commit or push was made.

## M2-D Finalization — Codex Verification (authoritative)

This section supersedes earlier M2-D statements above that PostgreSQL integration was skipped, recovery remained blocked, or the execution-service docstring was stale. It records the final implementation and checks actually run in this workspace.

### Root causes resolved
- A bounded 32-row scan alone did not guarantee fair progress: each new recovery sweep restarted at the first 32 expired rows, so a persistent lock on those rows could starve later work. Recovery now carries an ordered `(lease_expires_at, execution_id)` cursor between sweeps, scans at most 32 candidates per call, and wraps once after reaching the end. Lock misses roll back the candidate transaction state and the sweep continues; a missed row remains eligible on a later rotation. This adds no schema or migration change.
- Durable enqueue first checks readiness against a nonlocking automation read, then takes the required worker-registry shared lock before the automation lock. An automation definition could change between those steps, making readiness reflect the old action while the immutable snapshot captured a new action. The route now rechecks the locked snapshot's action against the still-locked worker capability before commit and rolls back with `503 worker_unavailable` if unsupported.
- The session-loss regression now asserts the terminated connection fails specifically with SQLAlchemy `OperationalError`. Recovery then abandons its stale attempt and a replacement worker identity claims attempt two.

### Regression coverage added or strengthened
- PostgreSQL tests cover an oldest locked execution with a second recoverable candidate, recovery of the original after lock release, more than 32 candidates under sustained contention with repeated cursor rotations, and two competing recovery workers recovering one execution only once.
- PostgreSQL tests now exercise concurrent same-key HTTP enqueue (one `202`, one idempotent `200`), concurrent distinct-key HTTP enqueue (sequences 1 and 2), a definition edit between readiness and snapshot capture (fail-closed and no row), disable waiting behind an active database-only action transaction, and synchronous `/run` waiting behind durable completion with the newer run sequence remaining authoritative.
- A PostgreSQL runtime test starts the actual worker loop, observes its registry become ready, requests drain, verifies the registry transitions to `draining`, then starts a replacement process with a new worker identity and repeats the lifecycle.
- Existing PostgreSQL tests also cover claim exclusivity, stale lease recovery and fencing, retry bounds, disabled-before-claim cancellation, action transaction rollback, ambiguous commit, worker-session loss/restart recovery, and enqueue replay after worker drain.

### Codex-run verification
- Disposable PostgreSQL 17 was verified as `synapse_m2d_test` on host port `5433`; the test fixture and migration commands were run only against that database.
- Focused final concurrency/recovery/worker-lifecycle selection: **10 passed**, 1 existing Starlette deprecation warning, 1.19 seconds.
- Complete PostgreSQL integration suite (final rerun): **28 passed**, 1 existing Starlette deprecation warning, 2.50 seconds.
- Complete backend suite (final rerun) with all `POSTGRES_*` settings and `SYNAPSE_TEST_DATABASE_URL` explicitly pointed at the disposable PostgreSQL 17 database: **151 passed**, 1 existing Starlette deprecation warning, 6.24 seconds. No PostgreSQL test was skipped.
- Fresh Alembic migration verification on the disposable database: `alembic upgrade head` succeeded from an empty schema to `b6a4e2d9c710`; `alembic check` reported no new upgrade operations; downgrade to `d4e7b91c62a0` and re-upgrade to head both succeeded; a final `alembic check` succeeded. After the final test run, a fresh `upgrade head` and `alembic check` succeeded again. Live schema inspection confirmed PostgreSQL JSONB `supported_actions`, the expected execution/attempt constraints and indexes, and final revision `b6a4e2d9c710`.
- `.venv/bin/python -m compileall -q backend/app backend/tests migrations` — passed.
- Frontend `npm run typecheck` — passed; `npm run lint` — passed; `node --test tests/*.test.mjs` — **8 passed, 0 failed**. Node emitted existing module-type performance warnings for TypeScript imports.
- Default `npm run build` could not complete in this environment: the first attempt could not fetch the existing Google Fonts; the network-enabled retry reached Turbopack but failed because the sandbox denied its local port operation (`Operation not permitted`). `npx next build --webpack` then completed successfully, including TypeScript and generation of all 14 static pages. The package build script and typography were not changed.
- `git diff --check` — passed. `__pycache__` and `.pyc` are ignored by Git; no generated bytecode is staged.

### Scope, limitations, and repository state
- No M2-E execution history/detail/attempt API, new action, scheduler, notification delivery, OAuth, or unrelated frontend feature was added. Existing synchronous `/run` remains synchronous. At-least-once worker attempts are implemented; exactly-once external side effects are not claimed.
- CI configuration is present, but no hosted GitHub Actions run was observed. No production deployment, production capacity validation, or actual worker operations in a deployment environment were performed.
- One early full-suite attempt set `SYNAPSE_TEST_DATABASE_URL` but did not also override the application's `POSTGRES_*` settings; `backend/test_db.py` therefore attempted `Base.metadata.create_all()` through the project's configured app engine and failed against an existing automation schema constraint. It ran no migration, reset, drop, or row deletion. A later strictly read-only catalog inspection found the development database at `a7c4e2f91b38`, with exactly the 15 tables expected through that revision, no tables outside that revision's migration inventory, and no M2-D tables. The inspected `automations` column differences against current model metadata (`definition_version`, `run_sequence`) and related constraints are introduced by later revisions. This is no evidence that the earlier command left additive tables, but it cannot establish authorship or rule out every possible DDL effect. The detailed follow-up of all `automations` constraint/index expressions did not run after its approval review timed out, so full DDL equivalence was not established. All successful full-suite and migration runs explicitly pinned both app and test database settings to `synapse_m2d_test` on port `5433`. The development database was not reset or migrated during verification.
- The worktree remains uncommitted and unstaged. Existing user modifications and untracked M2-D files remain present. No commit or push was performed.

### Final M2-D verdict
- The recovery liveness issue and the identified enqueue-readiness race are fixed with regression coverage, and all local PostgreSQL, backend, frontend, migration, compilation, and whitespace checks listed above passed.
- M2-D has complete local verification for this implementation. Hosted CI observation and operational validation in the intended deployment environment remain outside this run; no production-readiness claim is made.
