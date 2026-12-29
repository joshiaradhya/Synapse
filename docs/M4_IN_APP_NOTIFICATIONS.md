# M4 — In-App Notifications

Status: implementation is present in the current worktree; milestone acceptance is pending full verification and review.

## Scope

M4 adds durable in-app notifications only. It does not provide email, SMS, push delivery, task reminders, or notifications for unsupported automation triggers.

The supported version-1 notification event contracts are:

| Event type | Source | Preference | User message |
|---|---|---|---|
| `task.completed` | A user-scoped task changes from a non-done state to `done` | `notify_tasks` | “A task was marked complete.” |
| `automation.succeeded` | Successful synchronous manual run or durable execution | `notify_automations` | “An automation finished successfully.” |
| `automation.failed` | Terminal durable execution failure, including exhausted recovery | `notify_automations` | “An automation finished with an error.” |
| `automation.cancelled` | A durable execution is cancelled | `notify_automations` | “An automation was cancelled.” |

Each notification stores a fixed safe summary, internal navigation target, event type/version, owning user, event key, creation time, and optional read time. It stores no action payload, task text, automation description, credentials, exception text, or SQL details. Existing preferences default to enabled when no `UserSettings` row exists.

## Atomicity and idempotency

Source changes and notification inserts use the same SQLAlchemy/PostgreSQL transaction. A failure rolls back both; process restart cannot lose a committed notification. The unique `(user_id, event_key)` constraint is the database idempotency boundary. Durable automation event keys derive from immutable execution ID and terminal status; synchronous runs use the automation run sequence; task completion keys derive from the persisted activity event ID.

For the current single in-app notification projection, direct same-database transactional writes are simpler and stronger than a separately consumed outbox: there is no second-system dual write and no detached delivery step. This is not a general event bus or replay store. Before adding another independent consumer, replay, or Kafka, introduce a versioned transactional outbox and consumer-offset/idempotency contract; keep domain code emitting event intent through a service boundary.

## API and UI

- `GET /notifications/?skip=0&limit=30&unread_only=false` returns user-owned items in stable `created_at DESC, id DESC` order and the user's total unread count. `limit` is 1–100.
- `PATCH /notifications/{notification_id}/read` marks one owned item read and is idempotent.
- `POST /notifications/read-all` marks all currently unread items for the authenticated user read and returns the number changed.
- Every query and mutation includes the authenticated user ID. A notification belonging to another user is indistinguishable from a missing row (404).
- The Next.js authenticated BFF forwards the APIs with the existing HttpOnly session and CSRF protection. The topbar badge and `/notifications` inbox provide loading, empty, error, read/unread, and older/newer-page states. The destination path is constrained to an internal route before rendering.

Offset pagination is adequate for the early inbox, with a deterministic tie-breaker. Inserts while a user pages can move page boundaries; switch to keyset pagination if measured volume or user impact warrants it.

## Acceptance criteria

- Task completion and each terminal automation outcome produce at most one notification in the same committed transaction as the source state.
- Disabling the relevant preference suppresses notification creation without affecting the source action.
- Mark one/all read only changes the authenticated user's records; repeats are safe.
- Tests cover API ownership, status transitions, preference behavior, duplicate event keys, failure rollback, and worker success/failure/cancellation paths. PostgreSQL integration tests verify constraints and concurrent duplicate behavior.
- Frontend checks cover keyboard operation, mobile layouts, safe target handling, pending/error recovery, and unread-count refresh.
- No external delivery or future event consumer is represented as operational.

## Deferred work

No generalized event table/outbox, notification retention controls, deletion UI, email/push provider, scheduler, reminder delivery, feedback/approval workflow, Redis, or Kafka is included. A later Evolution/Experimentation pipeline may consume versioned domain events after privacy, provenance, retention, and governance contracts are approved.

## Latest verification status

The latest Codex-run full backend suite reports **162 passed, 37 skipped, 0 failed**; PostgreSQL integration tests were skipped because `SYNAPSE_TEST_DATABASE_URL` was unset. The local PostgreSQL 17.12 service could not be verified or reached from this execution environment, and no database was created or used. The repository has one Alembic code-level head, `f6c18a7d9301`, but no live upgrade, `alembic check`, constraint/index inspection, notification concurrency, or transaction-rollback verification is claimed. M4 PostgreSQL acceptance remains pending verification against a newly provisioned disposable PostgreSQL 17 database. Browser acceptance remains a separate gate.

M3-P reuses the existing task and automation notification preferences; it does not add delivery channels or change M4 event semantics.
