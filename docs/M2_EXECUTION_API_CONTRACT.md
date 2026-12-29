# M2-C3 — Durable Execution Enqueue API Contract

Status: approved contract, implemented behind worker readiness. The synchronous manual-run route remains available and unchanged. Enqueue remains fail-closed and must not accept execution without a fresh compatible worker.

## Scope and route separation

The existing `POST /automations/{automation_id}/run` remains synchronous and continues returning the existing `AutomationResponse`. It must keep its current task/activity behavior and must not create a queued execution.

The separate durable endpoint is:

```http
POST /automations/{automation_id}/executions
```

M2-C owns the authenticated enqueue endpoint, request idempotency, automation eligibility checks, immutable snapshot capture, and atomic execution-row creation. M2-D owns worker readiness, claims, leases, heartbeats, retries, recovery, and background execution. M2-E owns execution list/detail/attempt APIs. M2-F owns the history and status UI.

The endpoint remains fail-closed until M2-D has implemented and verified a readiness provider. If that provider cannot positively confirm a compatible operational worker, the endpoint returns `503 worker_unavailable` and writes no execution row.

## Enqueue request

The request has no body. All action inputs are read from the saved automation definition; callers cannot submit or override an action snapshot, trigger, action configuration, or retry limit.

Required header:

```http
Idempotency-Key: 9173dce5-4a7d-43f4-a5e9-bc836fc0a643
```

The key must parse as a UUID. The server stores its canonical UUID string. Missing or malformed keys are rejected before any write. The server sets `max_attempts=3` by default and enforces the approved maximum of 10; clients cannot choose either value.

There is no Pydantic body model because the request body is empty. The header is validated as a UUID. An optional empty `{}` body may be accepted for client convenience only if the endpoint explicitly rejects all fields; this must not create another configuration channel.

## Enqueue response

New execution:

```http
HTTP/1.1 202 Accepted
Location: /automations/42/executions/9001
```

```json
{
  "execution_id": "9001",
  "automation_id": 42,
  "status": "queued",
  "trigger_type": "manual",
  "definition_version": 4,
  "triggered_at": "2026-12-26T12:00:00Z",
  "created_at": "2026-12-26T12:00:00Z",
  "available_at": "2026-12-26T12:00:00Z",
  "attempt_count": 0,
  "max_attempts": 3
}
```

Proposed Pydantic response fields:

```python
class ExecutionAccepted(BaseModel):
    execution_id: str  # PostgreSQL BIGINT rendered as decimal text
    automation_id: int
    status: Literal["queued"]
    trigger_type: Literal["manual"]
    definition_version: int
    triggered_at: datetime
    created_at: datetime
    available_at: datetime
    attempt_count: int
    max_attempts: int
```

Do not include `user_id`, the idempotency key, action snapshot, worker identity, lease fields, or raw exceptions. Execution and attempt BIGINT identifiers in any future API are decimal strings to avoid JavaScript precision loss.

## Idempotency semantics

The database uniqueness scope remains `(user_id, automation_id, idempotency_key)`. The key names one logical HTTP enqueue intent for one automation. Reusing the same UUID for another automation is a separate scope and can create a different execution; clients should generate a fresh UUID for each deliberate run.

The service checks for an existing execution under the authenticated owner and automation before creating a new one. A replay returns the existing execution, original `definition_version`, and original immutable snapshot, even if the definition was later edited or disabled. It does not create a second execution. If the existing execution has advanced, the response reports that row’s current status.

Replay response:

```http
HTTP/1.1 200 OK
Idempotency-Replayed: true
Location: /automations/42/executions/9001
```

The response body uses the same execution representation as above with the current status. A replay does not need to create a row and therefore does not enqueue new work. The implementation must still apply the normal authenticated ownership check before returning it.

These are distinct guarantees:

- **HTTP request idempotency:** repeated delivery with the same UUID returns the same logical execution resource.
- **Durable execution idempotency:** PostgreSQL’s unique constraint prevents multiple logical execution rows in the approved scope, including concurrent inserts.
- **Worker delivery:** M2-D provides at-least-once attempts. A worker may repeat an attempt after a crash or uncertain outcome.
- **External side effects:** exactly-once external effects are not promised. Before any external action is considered, its provider idempotency and uncertain-outcome behavior must be designed separately. Current registered actions are database-local.

If no existing row is found, worker readiness must be confirmed in the enqueue transaction before inserting. If readiness is unavailable or stale, return `503` and create no row.

## Status lifecycle

The accepted execution states are the M2-B states:

```text
queued → running → succeeded
                 ↘ retrying → running
                 ↘ failed
                 ↘ cancelled
queued → cancelled
running → queued     (worker lease-expiry recovery)
```

`succeeded`, `failed`, and `cancelled` are terminal. M2-C creates only `queued` records; all claim, lease, heartbeat, retry, recovery, and background transitions belong to M2-D or later M2-E behavior. An enqueue response is acceptance, never a claim that the action completed.

## Definition version and snapshot behavior

The enqueue transaction locks and loads the automation using both `automation_id` and the authenticated `user_id`. It captures the current `definition_version` and builds the immutable snapshot through the shared allowlisted action registry. Only operational `create_task` and `record_activity` actions are eligible. `notify_planned` and planned triggers are rejected.

The snapshot stores only the validated data needed by that action. It is not returned to the browser. Later automation edits increment the definition version but do not rewrite accepted execution rows or snapshots. A replay returns the original execution. The worker must validate the stored snapshot against its action registry and must not substitute a newer definition’s action or parameters.

At execution time, M2-D must revalidate automation ownership and the approved enabled policy. If the automation was disabled before claim, the approved outcome is `cancelled`; already-claimed work must honor transaction/action boundaries. M2-D must define how it handles a disable racing with a claim or a committed database effect. It must not claim rollback of an already committed effect.

## Ownership and security

- FastAPI requires the authenticated user for every enqueue and future read request.
- The enqueue query filters by automation ID and owner; the composite database ownership foreign key remains a second boundary.
- Detail/history (M2-E) must scope by execution owner and automation ID. Foreign and missing resources return the same 404 shape.
- The browser sends the request only to the same-origin Next.js BFF. The BFF validates CSRF and forwards the session JWT to FastAPI as it does for other protected module routes.
- The BFF forwards only the validated `Idempotency-Key` header for this operation, not arbitrary browser headers.
- Do not log request bodies, action snapshots, credentials, tokens, or idempotency keys.
- Do not include lease owner, worker ID, internal stack details, or raw database errors in public responses.

## Safe errors and HTTP statuses

Keep the existing `detail` string convention understood by the frontend API client, adding a stable `error_category` for future UI handling:

```json
{
  "error_category": "worker_unavailable",
  "detail": "Durable automation execution is temporarily unavailable."
}
```

| Status | Category | Meaning |
| --- | --- | --- |
| `202` | — | New execution accepted as queued after readiness confirmation. |
| `200` | — | Idempotent replay; same execution resource returned with `Idempotency-Replayed: true`. |
| `401` | `authentication_required` | No valid authenticated session. |
| `403` | `csrf_failed` | BFF rejected a missing or invalid CSRF token. |
| `404` | `automation_unavailable` | Automation is absent or belongs to another user. |
| `409` | `automation_disabled` | Definition is disabled at enqueue time. |
| `409` | `unsupported_trigger` | Trigger is not manual/operational. |
| `409` | `unsupported_action` | Action is not present in the operational registry. |
| `422` | `invalid_idempotency_key` | Required UUID header is missing or malformed. |
| `503` | `worker_unavailable` | No fresh, compatible worker readiness can be confirmed; no row is created. |
| `503` | `service_unavailable` | Database or required service is unavailable; no acceptance is claimed. |
| `500` | `internal_error` | Unexpected server failure with generic safe detail. |

Messages are fixed, bounded text. Never include raw SQL, exception messages, snapshots, secrets, or stack traces. If a later API decision needs an `idempotency_conflict`, it must not replace the approved behavior of returning the original execution for the same scoped key.

## Worker-owned readiness interface

There is no readiness signal in the current repository. The existing API `/health/ready` checks PostgreSQL only and does not establish that an automation worker is running.

The M2-D worker must own a runtime readiness/heartbeat interface with these semantics:

1. A worker registers a unique worker ID and reports a state such as `starting`, `ready`, or `draining`.
2. It reports a heartbeat timestamp and the operational action types it can execute. `ready` is set only after database connectivity, schema compatibility, registry compatibility, and the worker loop are verified.
3. The worker refreshes its heartbeat periodically. M2-D sets and documents the heartbeat interval and stale threshold; no numeric values are fixed here.
4. Enqueue readiness is true only if at least one `ready` worker has a fresh heartbeat and supports the requested action. A draining, stale, incompatible, or absent worker does not satisfy readiness.
5. The API checks this signal inside the enqueue transaction before inserting a new row. If readiness cannot be established, it returns `503 worker_unavailable` and inserts nothing. A replay of an already-existing row does not create new work and returns that row after owner validation.
6. A worker marks itself draining before a planned shutdown. A crashed process naturally becomes stale after the configured threshold.

The M2-B schema has no worker registry/heartbeat table. A PostgreSQL-backed heartbeat registry would require an M2-D migration and must be reviewed there; this document does not authorize or create that migration. A process health endpoint is an alternative only if M2-D defines how the API reaches and verifies it safely. A static feature flag alone is not readiness.

## Legacy summary fields

Execution records are authoritative history for durable runs. The legacy `Automation.last_status` and `last_run_at` remain for backwards compatibility with `/run` and the existing automation list.

When durable enqueue is activated, the enqueue path may publish a queued summary only if that execution is still the latest relevant run. Worker completion may update the summary only if no newer synchronous run or durable execution superseded it. The implementation must lock or conditionally update the automation summary and compare against the latest relevant run; an older completion must never overwrite newer status/time. The exact SQL ordering/tie-break strategy belongs to implementation review, without adding schema unless separately justified.

## Frontend and BFF integration plan

No frontend changes are part of this contract-design milestone. Once M2-D readiness is operational and M2-F UI work is approved:

- Add an enqueue method in `frontend/src/services/workspace-ext.ts` with a fresh UUID per user intent and reuse that UUID only to retry the same HTTP request.
- Extend `frontend/src/lib/api-client.ts` to accept caller headers while preserving same-origin credentials and CSRF behavior.
- Allow the catch-all BFF at `frontend/src/app/api/ext/[...path]/route.ts` to forward a validated UUID `Idempotency-Key` for the execution POST only.
- Add the response/status types to `frontend/src/types/api.ts`.
- Show accepted/queued state after `202`; do not use the existing “finished” notice. Show safe failure summaries, and do not offer retry/cancel controls until the corresponding M2-E APIs exist.
- Poll a user-scoped detail endpoint only after M2-E implements it; use bounded polling and stop on terminal status. Provide a manual refresh option.
- Use cursor history pages with explicit loading, empty, failure/retry, and terminal status states. Existing Activity workspace patterns can guide skeletons, alerts, refresh, and pagination.

The existing `runAutomation` client and synchronous UI behavior remain unchanged until a separately approved frontend integration milestone.

## Activation prerequisites

Durable enqueue stays disabled until all of the following are satisfied:

1. M2-D worker code is implemented, deployed in the target environment, and pointed at the intended PostgreSQL database.
2. Migrations are at the expected head and model/schema checks pass on disposable PostgreSQL.
3. The worker reports fresh readiness and supports every action being accepted.
4. Worker tests pass for competing claims, one claimant per row, lease/heartbeat behavior, bounded attempts, crash/restart recovery, shutdown, and database outage.
5. Supported task/activity actions are verified with their effect and execution-state transaction boundaries; no arbitrary code executes.
6. The API’s readiness check is proven to fail closed: absent/stale/incompatible workers return `503` and create no row.
7. End-to-end idempotency tests prove repeated/concurrent requests create one logical execution; cross-user requests cannot enqueue or inspect executions.
8. API/BFF CSRF, authentication, error redaction, response contracts, and frontend queued-state handling pass their tests.
9. An operator can disable enqueue and stop new acceptance before draining/shutting down the worker.

No automatic deployment, worker startup, or enqueue activation is implied by this contract document.

## Test and acceptance plan

### M2-C enqueue/API tests

- Empty body accepted; unexpected body fields rejected.
- Missing, invalid, or non-UUID idempotency keys rejected without inserts.
- New request returns `202`, queued status, string execution ID, captured definition version, bounded attempts, and a location.
- Same key returns `200`, the original execution/snapshot/version, and `Idempotency-Replayed: true`, including after definition edits.
- Concurrent identical keys against disposable PostgreSQL create one row; a different key creates another logical execution.
- Disabled, planned-trigger, unknown-action, and `notify_planned` definitions are rejected.
- Owner can enqueue; another user receives 404 and creates no row.
- Worker readiness absent, stale, draining, or lacking action capability returns `503` and creates no row; ready compatible worker permits a new insert.
- Definition update after enqueue does not mutate the execution snapshot.
- Legacy `/run` remains synchronous with its current status code, response schema, and task/activity effects.
- Safe errors contain only fixed categories/messages and never raw internal details.

### M2-D worker tests

- Worker readiness transitions, heartbeat freshness/expiry, capability checks, planned shutdown, and enqueue gating.
- `FOR UPDATE SKIP LOCKED` claims are exclusive under concurrency.
- At-least-once attempts, bounded retries, crash/restart recovery, transaction boundaries, and no exactly-once external-side-effect claim.
- Disabled-before-claim cancellation and the separately specified disable/claim/committed-effect race behavior.

### M2-E/M2-F tests

- User-scoped detail/history/attempt reads, cursor ordering, status filters, and safe summaries.
- Frontend duplicate-submit prevention, queued/running/terminal rendering, bounded polling, empty/error/loading states, and accessible status announcements.

## Milestone responsibility boundary

- **M2-C:** contract, allowlisted action/definition validation, user-scoped idempotent enqueue, immutable snapshot/version capture, safe enqueue errors, and compatibility with the unchanged synchronous `/run`. Enqueue remains fail-closed until the M2-D readiness provider is available.
- **M2-D:** worker process, readiness/heartbeat implementation, claims, leases, heartbeats, retries, stale recovery, background execution, graceful shutdown, and worker-side revalidation.
- **M2-E:** retry/recovery/cancellation semantics and user-scoped execution list/detail/attempt APIs.
- **M2-F:** frontend status and execution-history UI.

The API never reports a queued execution as completed. Attempts are at-least-once; exactly-once external effects are not promised.

## M2-E implementation addendum

M2-E implementation in this repository adds these authenticated routes while keeping the synchronous `/automations/{automation_id}/run` route unchanged:

- `GET /automations/executions`: owner-scoped list. Supports optional `automation_id`, repeated `status` filters, UTC `created_from` inclusive and `created_before` exclusive bounds, `limit` default 50/max 100, and `cursor`. Ordering is `(created_at DESC, id DESC)`. Cursor payloads are opaque, HMAC-signed, bounded, and bound to the normalized filters. Every request still applies the authenticated owner predicate.
- `GET /automations/{automation_id}/executions/{execution_id}`: detail with state/timestamps, trigger type, definition version, sequence, attempt policy, safe action snapshot projection, nullable historical name snapshot, safe result/error summaries, and retry lineage. It does not return worker or lease fields.
- `GET /automations/{automation_id}/executions/{execution_id}/attempts`: bounded by `max_attempts`, ordered ascending by attempt number, with string BIGINT attempt IDs and safe summary fields only.
- `POST /automations/{automation_id}/executions/{execution_id}/cancel`: only queued/retrying executions can be cancelled; follows Automation → Execution → Attempt locks. A worker claim that wins first moves the row out of the cancellable states and produces `409`; cancellation that wins first changes the row to terminal `cancelled`, so later claim revalidation cannot execute it. Running execution interruption is not offered.
- `POST /automations/{automation_id}/executions/{execution_id}/retry`: only failed sources; requires a UUID `Idempotency-Key`; a new row returns `202`, same scoped key/source replay returns `200` with `Idempotency-Replayed: true`, and the retry child uses the original snapshot, definition version, and historical name. Current automation must remain enabled/manual and a fresh compatible worker must be ready. A unique nullable-parent constraint enforces one direct retry child; another key for a source that already has a child returns `409`.

All BIGINT execution/attempt IDs are decimal strings. Existing rows retain `automation_name_snapshot = null`; historical names are never backfilled from current mutable automation data. Current built-in actions produce allowlisted summaries (`create_task` task ID or `record_activity` event ID); unknown shapes are omitted. Existing safe error categories map to fixed summaries.

M2-E uses structured logs for lifecycle visibility and numeric timings. It does not add metrics storage/export because this repository has no metrics sink or operator authentication surface; a process-local counter/gauge would give misleading partial values in a multi-process API/worker deployment. PostgreSQL remains the durable source of truth, and logs are not an event-delivery contract. No retention cleanup or automation archival policy is implemented; restrictive foreign keys remain in effect.
