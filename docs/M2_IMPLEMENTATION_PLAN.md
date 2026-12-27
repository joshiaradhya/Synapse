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

### M2-D — PostgreSQL worker and lifecycle (implementation in progress)
- D1: worker registry, schema/action compatibility, heartbeat and readiness provider.
- D2: shared monotonic run ordering for synchronous and durable runs.
- D3: ordered, capacity-bounded `SKIP LOCKED` claims and atomic attempt creation.
- D4: fenced leases, stale recovery, attempt abandonment, bounded retries and exhaustion.
- D5: shared action execution, atomic effects/status, disable enforcement and graceful drain.
- D6: readiness-gated C3 enqueue contract and PostgreSQL end-to-end acceptance.
- Acceptance: PostgreSQL 17 tests prove exclusive claims, ordered locks, lease fencing, bounded crash recovery, atomic DB action effects and fail-closed enqueue; legacy `/run` remains unchanged.

### M2-E — Execution history and user-facing APIs
- Add user-scoped execution list/detail/attempt APIs and pagination.
- If approved as a user capability, define and implement user-facing cancellation/retry APIs. Internal worker retry, recovery, and disabled-automation cancellation remain M2-D responsibilities.
- Define the automation archive/delete policy before exposing durable history to normal deletion workflows.
- Acceptance: cross-user reads/actions return not found; sanitized errors only; cancellation/retry controls match documented lifecycle semantics.

### M2-F — Frontend history and operator UX
- Extend automation screen with execution list/status/attempt history, pending/error states, cancel/retry controls only when supported.
- Preserve existing create/enable/disable/delete behaviors; never label queued as completed.
- Acceptance: API contract tests, accessibility checks, and browser workflow verification.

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

M2-B through M2-E establish durable correctness before UI claims or schedules. M2-F can progress against stable APIs after M2-E. Event and schedule producers come later and share the same queue, not separate runners. Do not enable notifications or external integrations as actions until their own security and idempotency contracts exist. No Redis/Kafka until PostgreSQL queue throughput or isolation is measured to be insufficient.

## Known operational prerequisite

Automation soft deletion/archive remains deferred by the approved M2-D scope. Existing restrictive foreign keys preserve executions, but the existing hard-delete route may return a database error after an execution exists. Define and implement the archive policy before treating durable execution history and automation deletion as a complete user workflow. No schema or route change for archive is included in M2-D.
