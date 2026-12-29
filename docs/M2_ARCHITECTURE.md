# M2-A — Durable Automation Architecture

Status: M2-A design baseline. M2-D implementation is recorded in the implementation addendum at the end of this document; this original proposal is retained as the approved design history.

## Existing system and reuse

Phase 5 stores one user-owned `Automation` row (`backend/app/models/workspace_ext.py`) with name, description, `trigger_type`, `action_type`, `action_label`, enabled flag, `last_status`, `last_run_at`, and timestamps. Pydantic `AutomationCreate/Patch/Response` constrain these values in `backend/app/schemas/workspace_ext.py`. `backend/app/routers/workspace_ext.py` scopes definition reads and writes by `current_user.id`; current manual run checks ownership, enabled state, and rejects non-manual triggers with 409. Built-in actions create a task or activity synchronously in that request. No arbitrary code runs.

The frontend `AutomationsWorkspace`, `workspace-ext.ts`, and `AutomationItem` provide create/list/enable/disable/manual-run/delete. The UI marks schedule/event triggers planned. Existing tables and response fields must remain compatible; retain `last_status`/`last_run_at` as summary fields during transition, derived from the latest execution once that lifecycle is implemented.

Reuse FastAPI auth/BFF/CSRF boundary, SQLAlchemy session factory, Alembic, existing ActivityEvent/task services, trigger/action enums and user ownership conventions. Replace request-bound execution with an execution service; API request should persist and enqueue, not run potentially slow work inline.

## Proposed architecture

Start with PostgreSQL as the durable queue and a separately launched worker process using the existing application package and SQLAlchemy. There is no Redis/Kafka requirement at present. API and worker share DB models/services but have separate process lifecycles. Initial polling is bounded and configurable; graceful shutdown stops new claims and lets/marks current work according to lease policy.

```mermaid
flowchart LR
  UI[Next.js UI] --> BFF[Same-origin BFF + CSRF]
  BFF --> API[FastAPI authenticated execution API]
  API -->|transaction: execution + outbox/queue row| DB[(PostgreSQL)]
  Worker[Worker process] -->|atomic claim + lease| DB
  Worker --> Exec[Allowlisted action executor]
  Exec -->|user-scoped task/activity mutation| DB
  Worker -->|attempt result + state| DB
  Scheduler[Future scheduler] -->|enqueue only| DB
  Events[Future domain events] -->|dedupe + enqueue| DB
```

Keep scheduling and event ingestion as producers of the same execution records/queue. They must not implement separate execution paths.

## State lifecycle

Canonical execution states: `pending` (accepted, not yet claimed), `queued` (eligible for claim), `running`, `retrying` (failed transiently and waiting), `succeeded`, `failed` (terminal), `cancelled` (terminal). `pending` may be omitted if create+enqueue is one transaction; prefer insert directly as `queued` for manual requests. `retrying` has `available_at` in the future and is not claimable before then.

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running: atomic claim / lease
  queued --> cancelled: cancel before claim
  running --> succeeded: action committed
  running --> retrying: retryable error, attempts remain
  running --> failed: permanent error / attempts exhausted
  running --> cancelled: cooperative cancel before side effect
  retrying --> running: available_at reached, re-claim
  retrying --> cancelled: cancel before re-claim
  running --> queued: lease expires / worker lost (recovery)
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```

Terminal states are succeeded/failed/cancelled. No state transitions out of terminal states. A user retry creates a new execution linked by `retry_of_execution_id`; it does not rewrite terminal history. Worker lease expiry increments/reconciles attempt state and returns eligible work to `queued` or `retrying` based on policy. Stale means `lease_expires_at < now()`; a heartbeat extends lease only while the worker still owns the row. Timeouts are bounded per action; timeout is a failed attempt and may retry only if the action is safe/idempotent.

Cancellation is guaranteed only before action side effects start. For running actions, record cancellation requested and require cooperative checks; cannot promise cancellation of an already committed DB operation or external request.

## Queue and concurrency trade-offs

Claim a small batch in one short transaction with PostgreSQL `FOR UPDATE SKIP LOCKED`, set `running`, worker ID, lease expiry, and attempt number, then commit before executing. Never hold row locks over action work. The update/claim must be atomic; workers use a fresh session/transaction per claim and per action result.

PostgreSQL queue is simpler and durable at current scale, avoids Redis/Kafka, and reuses operations already required. Trade-offs: queue polling consumes DB connections, queue tables need cleanup/index maintenance, and worker throughput shares DB capacity. Measure before introducing external brokers. One worker process may run multiple bounded slots; concurrency must be capped to DB pool and action limits.

## Reliability and side effects

Guarantee **at-least-once attempts**, not exactly-once effects. A worker may perform a side effect and crash before marking success. For database-local actions, use a transaction that writes the effect and marks execution succeeded together where practical. Add a unique effect key such as `(execution_id, action_step)` on generated records or a durable effect ledger if action semantics require dedupe.

External side effects cannot be made exactly-once without provider idempotency support/transaction protocol. Before enabling them, use provider idempotency keys where available, record uncertain outcomes, and avoid blind retries after ambiguous timeouts. Retry only classified transient failures with bounded exponential backoff + jitter and max attempts; permanent validation/authorization errors fail immediately. Terminal failures retain safe category and bounded redacted summary, never credentials or user content.

## Security and operations

Every API query filters by authenticated `user_id`; worker claims jobs globally but loads definition/action data and referenced resources with matching owner checks. Use immutable execution snapshots of validated trigger/action identifiers and minimal parameters, not executable code. Revalidate that the automation is enabled/owned and target resources are owned at execution time. Apply payload size, timeout, concurrency, and retry limits. Do not store tokens or secrets in execution payloads/logs.

Worker DB role should be restricted to required tables/operations when role separation is supported by deployment. API user cannot choose arbitrary SQL, shell commands, URLs, modules, or code. Audit event records carry IDs/status/timestamps/categories, not submitted content.

Retention should be configurable by age/count, with recent terminal executions retained for product history and attempts pruned consistently. Never delete active rows; cleanup uses bounded batches and only terminal records. Define legal/compliance retention only after deployment requirements are known.

## Open decisions before implementation

Choose polling interval, worker concurrency, lease/heartbeat duration, max attempts/backoff, timeout budgets, retention window, whether to add an outbox for events, and which actions are safe for retries. Validate expected volume and DB capacity. Initial implementation should support only existing manual built-in actions; no schedule/event trigger should be enabled until producer-specific guarantees are built.

## M2-D implementation addendum

The M2-D implementation uses PostgreSQL as the queue and a separately launched process (`python -m backend.app.worker`). The API does not start a worker implicitly. A PostgreSQL worker registry records `starting`, `ready`, and `draining`; readiness requires schema-head and action-registry compatibility plus a live worker heartbeat. Durable enqueue fails closed if no fresh compatible worker supports the action.

The global row-lock order is worker registry → automation → execution → attempt. Candidate selection is a non-locking bounded scan; a worker takes the registry shared lock before locking/revalidating the candidate's automation, execution, and attempt. Action work runs in a new short transaction after claim commit. Registry heartbeat and execution lease renewal use separate transactions. Claims use `FOR UPDATE SKIP LOCKED`; action effects and success finalization share one transaction. At-least-once attempts are provided; exactly-once external side effects are not promised.

Initial worker bounds are conservative and configurable: concurrency 2, polling 1–5 seconds, lease 60 seconds, heartbeat 20 seconds, 30-second action transaction timeout, and bounded full-jitter retry delay capped at 5 minutes. These are initial operational defaults, not capacity guarantees. No migration is run by worker startup.

Durable rows and synchronous runs share an automation `run_sequence`. Only a new idempotency key allocates a durable sequence. Completion updates legacy summary fields only when its sequence is still current. The worker performs the existing allowlisted `create_task` and `record_activity` actions from the immutable snapshot. Unsupported actions, disabled definitions, and incompatible snapshots are not executed.

M2-D intentionally adds no automation archive/soft-delete policy, execution-history APIs, user-facing retry/cancel API, schedule/event producer, notification delivery, OAuth, or external action. Existing hard-delete behavior remains as-is; an archive policy is a prerequisite for a later durable-history deletion workflow.

Verification is incomplete until the dedicated PostgreSQL 17 integration suite and disposable-database migration checks run. SQLite results do not prove row locking, `SKIP LOCKED`, or transaction isolation.
