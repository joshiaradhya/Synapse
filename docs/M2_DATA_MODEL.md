# M2-A — Durable Automation Data Model

Design proposal only; no schema changes have been applied. Existing `automations` remains the definition table and must preserve current rows/API behavior.

## Entity 1: `automations` (existing, extend carefully)

Purpose: user-owned rule definition. Existing fields: integer PK, `user_id` FK to users, name/description, trigger/action enum strings, action label, enabled, status/run summary, timestamps. Existing constraints include trigger/action checks and `(user_id, is_enabled)` index.

Proposed additions only when implementation needs them:

- `trigger_config JSONB NOT NULL DEFAULT '{}'`: validated trigger parameters (e.g. scheduled UTC time + IANA zone); strict schema per trigger type.
- `action_config JSONB NOT NULL DEFAULT '{}'`: validated, bounded parameters. Existing action_label maps into this compatibly during a later backfill or remains supported.
- `definition_version INTEGER NOT NULL DEFAULT 1`: increment on semantic edits; execution snapshots preserve version.
- optional `deleted_at TIMESTAMPTZ NULL` for soft deletion once execution-history policy is decided. Do not add until user-visible deletion semantics are specified.

Keep FK `user_id -> users.id`, non-null, restrictive by default; retain current PK/checks/index. Consider composite `(id,user_id)` uniqueness only if needed for composite child FKs. Do not put credentials or arbitrary code in JSON.

## Entity 2: `automation_executions` (proposed, required)

Purpose: durable job and user-visible execution lifecycle/history; one row is one logical execution, not one retry attempt.

Fields/types:
- `id BIGINT` primary key.
- `user_id INTEGER NOT NULL` FK users, `automation_id INTEGER NOT NULL` FK automations.
- `status VARCHAR(16) NOT NULL` check over queued/running/retrying/succeeded/failed/cancelled.
- `trigger_type VARCHAR(30) NOT NULL`, `definition_version INTEGER NOT NULL`.
- `idempotency_key VARCHAR(160) NOT NULL` scoped to user/automation or event source.
- `triggered_at`, `created_at`, `started_at`, `finished_at`, `available_at` as timestamptz.
- `attempt_count INTEGER NOT NULL DEFAULT 0`, `max_attempts INTEGER NOT NULL` bounded.
- `lease_owner VARCHAR(100) NULL`, `lease_expires_at TIMESTAMPTZ NULL`, `heartbeat_at TIMESTAMPTZ NULL`.
- `cancel_requested_at TIMESTAMPTZ NULL`.
- `action_snapshot JSONB NOT NULL` with validated action type and minimal immutable parameters.
- `error_category VARCHAR(64) NULL`, `error_summary VARCHAR(500) NULL` sanitized/bounded.
- `retry_of_execution_id BIGINT NULL` self-FK for user-requested retry lineage.

Constraints/indexes:
- unique `(user_id, automation_id, idempotency_key)`; if trigger/event identity is global, include source namespace or use a separate event inbox key.
- FK automation ownership should be guaranteed with composite FK `(automation_id,user_id) -> automations(id,user_id)` backed by unique constraint on definition, preventing mismatched ownership at DB level.
- checks for attempt bounds, legal states, and timestamps/lease combinations.
- partial claim index `(available_at, created_at, id)` where status in queued/retrying; partial stale-lease index on `lease_expires_at` where status=running; `(user_id, automation_id, created_at desc)` for history.
- API always filters by `user_id`; never expose queue rows across users.

Retention: retain terminal summaries per policy; active rows are never cleanup candidates. Keep bounded error summaries only.

## Entity 3: `automation_execution_attempts` (proposed, required for reliable history)

Purpose: append-only record per worker attempt, preserving retries and safe failure diagnostics.

Fields: `id BIGINT` PK; `execution_id BIGINT NOT NULL` FK with cascade only if execution is intentionally purged; `attempt_number INTEGER NOT NULL`; `worker_id VARCHAR(100)`; `started_at`, `finished_at`, `lease_expires_at` timestamptz; `status VARCHAR(16)` (running/succeeded/retrying/failed/abandoned); `error_category VARCHAR(64) NULL`; `error_summary VARCHAR(500) NULL`; optional `result_summary JSONB` restricted to safe non-sensitive metadata.

Constraints/indexes: unique `(execution_id, attempt_number)`; index `(execution_id, attempt_number)`; index `(status, lease_expires_at)` for recovery if recovery queries use attempt rows. Do not duplicate full execution payloads. User ownership is inherited through execution; API joins through execution and filters its user_id.

Retention: prune attempts with their terminal execution or retain a compact summary; preserve active/uncertain attempts until reconciled.

## M2-D implementation addendum

M2-D adds `automations.run_sequence BIGINT NOT NULL DEFAULT 0` and `automation_executions.run_sequence BIGINT NOT NULL`, with a unique `(automation_id, run_sequence)` execution constraint. Existing execution rows are deterministically backfilled after existing synchronous `last_run_at` values are considered. New synchronous runs and genuinely new durable idempotency keys allocate the next sequence while holding the automation row lock. Replays do not allocate a sequence. A durable completion only updates `last_status` and `last_run_at` when its sequence remains the latest allocated sequence.

M2-D adds `automation_worker_instances`: UUID `worker_id` primary key; bounded worker state (`starting`, `ready`, `draining`); database-generated heartbeat and lifecycle timestamps; supported action types; action registry version; and schema revision. A state/heartbeat index supports readiness lookup. Readiness requires a ready, fresh, schema-compatible worker whose registry includes the requested action. Worker startup never migrates the database.

The latest migration adds the database check that execution attempt count cannot exceed `max_attempts`. Run-sequence assignment is serialized through the automation row; worker, automation, execution, and attempt locks are acquired in that order when a transaction needs multiple types. PostgreSQL integration tests are required to verify these locking properties; SQLite tests are not substitutes.

No archive column/table or deletion-policy migration is included. Existing foreign-key behavior is preserved.

## Tables intentionally not proposed

No separate execution log/event table initially: execution state + append-only attempts provide lifecycle/history. No schedule table initially: validated schedule metadata belongs in `trigger_config`; add a separate schedule cursor only if due-schedule scanning and recurrence semantics require it. No generic idempotency table initially: unique execution key is sufficient for manual/event enqueue if keys are correctly namespaced. An event inbox/outbox may become necessary for reliable domain-event delivery; decide before enabling event triggers.

## Atomicity and transaction boundaries

- Enqueue transaction: lock/read owned enabled definition, validate trigger/action configuration and targets, insert execution with deterministic idempotency key and snapshot; unique conflict returns existing execution for an idempotent client retry or a conflict according to API contract.
- Claim transaction: select eligible rows ordered by availability using `FOR UPDATE SKIP LOCKED`, update owner/lease/status/attempt count and create attempt row, commit promptly.
- Work transaction: do not keep claim lock open. For DB-local effects, perform effect and execution/attempt success update atomically where feasible. On uncertain external result, record uncertain/failure and do not blind retry.
- Recovery transaction: lock expired running rows, mark attempt abandoned, then queue/retry if eligible; unique transition and lease predicates prevent two workers reclaiming simultaneously.
- Every referenced task/memory/knowledge object is rechecked against execution user ownership at effect time.
