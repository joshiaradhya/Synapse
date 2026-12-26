# M2 — Durable Automations Implementation Plan

This plan follows the design in `M2_ARCHITECTURE.md` and `M2_DATA_MODEL.md`. All M2-A content is design only. Existing manual actions remain as-is until their milestone is implemented and verified.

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

### M2-C — Execution service and transactional manual enqueue
- Enqueue contract: `docs/M2_EXECUTION_API_CONTRACT.md` (approved design; activation remains gated on M2-D worker readiness).
- Introduce validated action registry for current built-in actions only.
- Replace synchronous manual action with durable enqueue and a stable execution response while maintaining a compatibility bridge for existing UI where reasonable.
- Enforce user scope, enabled/manual trigger, config validation and idempotency.
- Acceptance: repeated request with same key creates one logical execution; unsupported action/trigger rejected; task/activity effect tests and rollback tests pass.

### M2-D — PostgreSQL worker and lifecycle
- Separate worker entry point; atomic `SKIP LOCKED` claims, bounded concurrency, leases/heartbeats, timeout, graceful shutdown.
- Process DB-local actions with effect/state transaction boundaries.
- Acceptance: concurrent worker test proves one claim; simulated crash lease recovery produces bounded at-least-once attempts; no arbitrary code execution.

### M2-E — Retry, recovery, cancellation and execution APIs
- Add bounded retry policy/backoff/jitter, stale recovery, terminal failure, pre-start cancellation, and user retry as new execution lineage.
- Add user-scoped list/detail/attempt APIs and pagination.
- Acceptance: every legal transition tested; illegal transitions rejected; cross-user reads/actions return not found; sanitized errors only.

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

## Unresolved decisions

Before M2-B freeze: ID type compatibility; queue polling and batch sizes; lease/heartbeat/timeout values; max attempts/backoff; cancellation semantics for active work; retention and soft deletion; idempotency-key scope; event outbox necessity; schedule DST/missed-run policy; worker DB permissions; and whether manual API returns 201 queued versus legacy synchronous response. Resolve with tests and measured workload, not guesswork.
