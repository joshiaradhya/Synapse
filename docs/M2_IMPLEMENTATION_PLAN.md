# M2 — Durable Automations Implementation Plan

This plan follows the design in `M2_ARCHITECTURE.md`, `M2_DATA_MODEL.md`, and `M2_EXECUTION_API_CONTRACT.md`. M2-A is the original design baseline; later milestone implementation status is recorded in `docs/EXECUTION_STATUS.md`.

## Milestones and acceptance criteria

### M2-A — Architecture and data model (current; design complete)
- Document current behavior and compatibility constraints.
- Specify lifecycle, ownership, atomic claims, retry/idempotency, API, and operational limits.
- No code/schema changes.

### M2-B — Persisted execution model and migration
- Add execution + attempt models, constraints, indexes, and Alembic migration.
- Preserve all existing automation definitions and API fields.
- Add ownership, transition, idempotency uniqueness, migration-upgrade, and migration-consistency tests.
- Existing manual-run route must not silently change until M2-C service is ready.
- Acceptance: fresh and upgraded disposable DB pass; no production data operation; cross-user access tests pass.

### M2-C — Execution service, action registry, and durable enqueue contract
- Enqueue contract: `docs/M2_EXECUTION_API_CONTRACT.md` (approved design; activation remains gated on M2-D worker readiness).
- Introduce validated action registry for current built-in actions only.
- Preserve synchronous `POST /automations/{id}/run` and its existing response. Durable enqueue uses a separate endpoint.
- Enforce user scope, enabled/manual trigger, config validation and idempotency.
- Acceptance: repeated request with same key creates one logical execution; unsupported action/trigger rejected; task/activity effect tests and rollback tests pass.

### M2-D — PostgreSQL worker and lifecycle (implementation complete; local verification recorded)
- D1: worker registry, schema/action compatibility, heartbeat and readiness provider.
- D2: shared monotonic run ordering for synchronous and durable runs.
- D3: ordered, capacity-bounded `SKIP LOCKED` claims and atomic attempt creation.
- D4: fenced leases, stale recovery, attempt abandonment, bounded retries and exhaustion.
- D5: shared action execution, atomic effects/status, disable enforcement and graceful drain.
- D6: readiness-gated C3 enqueue contract and PostgreSQL end-to-end acceptance.
- Acceptance: PostgreSQL 17 tests prove exclusive claims, ordered locks, lease fencing, bounded crash recovery, atomic DB action effects and fail-closed enqueue; legacy `/run` remains unchanged.

### M2-E — Execution history and observability (implemented; local PostgreSQL acceptance complete)
- Add current-user-scoped execution list/detail/attempt APIs with validated status/date filters and signed filter-bound keyset cursors.
- Add user cancellation for queued/retrying only and manual retry for failed only. Worker retry, recovery, and disabled-automation cancellation remain M2-D responsibilities.
- Preserve action and automation-name snapshots on retry; enforce one direct retry child per source in PostgreSQL.
- Add bounded action-specific result summaries and safe structured lifecycle logs. Do not add an event table or process-local metrics that would misrepresent multi-process deployment health.
- Keep history/index additions limited to the migration-backed retry uniqueness and nullable automation-name snapshot; defer index additions until representative PostgreSQL query plans justify them.
- Acceptance: SQLite/API tests pass; PostgreSQL 17 tests prove cursor stability, cancellation/claim serialization, concurrent retry idempotency and unique lineage; migration upgrade/downgrade/re-upgrade and `alembic check` pass. User-owned and foreign-resource reads/actions are indistinguishable; only safe summaries are exposed.

### M2-F — Frontend history and operator UX (implementation present; runtime acceptance incomplete)
- Add global and per-automation cursor-based history at `/automations/history`, plus dedicated `/automations/[automationId]/executions/[executionId]` detail and attempt views.
- Integrate the existing user-scoped M2-E list/detail/attempt/cancel/retry APIs and durable enqueue endpoint through the existing authenticated BFF and API client.
- Keep synchronous `Run now` unchanged and present `Queue run` as a separate durable action; preserve UUID idempotency keys for ambiguous requests.
- Support status/automation/date filters, cursor-stack previous/next navigation, manual list refresh, and visible-page-only detail polling for nonterminal executions.
- Acceptance: 34 frontend Node tests, typecheck, lint, webpack build, and local BFF-to-FastAPI requests pass. Same-key queue and retry replay were verified through the authenticated BFF with PostgreSQL/worker (202 then 200, one execution/child); worker-unavailable retry returned safe 503 and created no child. Local connectivity uses Next development mode with `SYNAPSE_API_BASE_URL=http://127.0.0.1:8000`; `next start` is production mode and requires HTTPS. Deterministic policy tests cover 409 refresh eligibility, cursor restart with filters preserved, and hidden-tab/no-overlap polling gates. Actual UI interaction for those races, browser polling pause/resume, and responsive/keyboard checks remain outstanding, so M2-F runtime acceptance is incomplete.

### M2-G — Event trigger producer
- Add reliable event intake/inbox/outbox strategy and dedupe key after domain events are identified.
- Enable only selected event types with user-owned target validation.
- Acceptance: duplicate event delivery produces one logical execution; event/automation state changes are transactionally reliable.

### M2-H — Scheduling producer
- Define one-time and recurring schedule semantics, IANA time zones, DST behavior, missed-run/catch-up policy, and schedule cursor/locking.
- Scheduler only enqueues through the shared execution service.
- Acceptance: timezone/DST/missed-run tests and duplicate scheduler concurrency tests pass before any schedule is marked active.

### M2-I — Integration and operational validation
- Exercise migration, concurrent workers, retries, worker crash/restart, DB outage, retention cleanup, and API/UI flows on disposable infrastructure.
- Document worker operations and capacity limits.
- Acceptance: restore/test environment passes reliability suite; resource budgets are measured and documented.

## Sequencing and gates

M2-B through M2-E establish durable correctness before UI claims or schedules. M2-F integrates the stable APIs, with runtime acceptance still outstanding. Event and schedule producers come later and share the same queue, not separate runners. Do not enable notifications or external integrations as actions until their own security and idempotency contracts exist. No Redis/Kafka until PostgreSQL queue throughput or isolation is measured to be insufficient.

## Known operational prerequisite

Automations with execution history are retained: the hard-delete route returns a deliberate 409 and advises disabling the automation. Automations without history retain the existing delete behavior. A soft-delete/archive schema remains deferred; see `docs/EXECUTION_STATUS.md` for the M2 closure remediation result.
