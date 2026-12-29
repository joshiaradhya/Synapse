# Synapse API Documentation

## 1. Overview

The Synapse backend exposes a REST API built with FastAPI.

Base URL during local development:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

Authentication uses JWT bearer tokens.

Protected endpoints require:

```http
Authorization: Bearer <access_token>
```

For new sign-ins, access JWTs also reference a PostgreSQL-backed revocable session. The BFF stores the token in an HttpOnly cookie and does not expose it in browser JSON. Legacy tokens without a session claim remain valid only until their signed expiry.

## 2. Authentication

### POST /auth/register

Registers a new user.

**Request body — JSON**

```json
{
  "email": "user@example.com",
  "password": "your-password"
}
```

**Success response — 201 Created**

Returns the registered user's public information.

The password hash must never be exposed through the API.

**Possible errors**
- `409 Conflict` — Email already registered.
- `422 Unprocessable Entity` — Invalid request data.
- `500 Internal Server Error` — Database operation failed.

### POST /auth/login

Authenticates an existing user.

**Request format**

`application/x-www-form-urlencoded`

Fields:

```text
username=user@example.com
password=your-password
```

Note: The OAuth2 password flow uses the field name `username`, even though Synapse authenticates users using their email address.

**Success response — 200 OK**

```json
{
  "access_token": "<jwt-token>",
  "token_type": "bearer"
}
```

**Possible errors**
- `401 Unauthorized` — Invalid email or password.
- `422 Unprocessable Entity` — Missing or invalid form fields.

### GET /auth/me

Returns the currently authenticated user's public profile. Requires `Authorization: Bearer <access_token>`.

**Success response — 200 OK**

```json
{
  "id": 1,
  "email": "user@example.com"
}
```

**Possible errors**
- `401 Unauthorized` — Missing, invalid, or expired token.

### Session lifecycle

- `GET /auth/sessions` returns up to 50 active sessions belonging to the authenticated user, including creation/expiry timestamps and whether the current token matches the session.
- `DELETE /auth/sessions/{session_id}` revokes one session owned by the authenticated user; returns `{ "revoked": true }`. A foreign or missing session returns 404.
- `POST /auth/sessions/revoke-others` revokes the caller's other active sessions while preserving the current session.
- `POST /auth/logout` revokes the current persisted session and returns `{ "authenticated": false }`.

Revoked and expired session IDs are rejected by subsequent backend authorization checks. There is no refresh-token endpoint. The Next.js logout BFF clears its local cookies even when it cannot reach the backend and reports whether server revocation was confirmed.

## Notifications API

All notification routes require the authenticated bearer session and are user-scoped.

- `GET /notifications/?skip=0&limit=30&unread_only=false` returns a stable ordered page and the caller's unread count.
- `PATCH /notifications/{notification_id}/read` marks one owned notification read. Repeated requests are safe.
- `POST /notifications/read-all` marks the caller's unread notifications read and returns `{ "updated_count": number }`.

Only task-completion and automation terminal outcomes described in `docs/M4_IN_APP_NOTIFICATIONS.md` currently create notifications. No external delivery provider is configured.

## Profile and Settings API

Profile and settings routes are authenticated, scoped to the current user, and normally called through the same-origin Next.js BFF. Mutations require its existing CSRF checks.

- `GET /profile/` returns email (read-only), display name, username, bio, language, timezone, country/region, date/time formats, account creation time, active account status, Google-linked status, and the caller's avatar URL if present.
- `PATCH /profile/` accepts only profile fields. Username is normalized to lowercase and must be unique. Duplicate username returns `409`; invalid locale/timezone/fields return `422`.
- `PUT /profile/avatar` accepts multipart field `image` with PNG/JPEG/WebP content no larger than 2 MiB. Invalid media returns `415`; oversized input returns `413`.
- `GET /profile/avatar` returns the authenticated user's private image bytes; another account cannot request it. `DELETE /profile/avatar` removes that image and returns `204`.
- `GET /settings/` returns account preferences. `PATCH /settings/` accepts validated partial preference updates. Supported enums and defaults are listed in `docs/PROFILE_SETTINGS.md`.
- `GET /settings/export` returns the authenticated user's existing workspace JSON export with profile and supported settings included. It excludes password hashes, tokens, session IDs and infrastructure secrets.

There is no account deletion, email/password change, AI-provider configuration, API-key management, organization scope, or external notification channel API.

## 3. Memory API

All memory endpoints require authentication and use the **`/memory/`** prefix.

Every memory operation is scoped to the authenticated user. A user must never be able to read, modify, or delete another user's memories.

### POST /memory/

Creates a new memory.

**Request body — JSON**

```json
{
  "title": "Machine Learning",
  "content": "Currently learning supervised learning and linear regression.",
  "category": "Learning"
}
```

**Validation**
- `title`: 3–100 characters.
- `content`: 5–5000 characters.
- `category`: 1–50 characters.

**Success response — 201 Created**

Returns the newly created memory, including `id`, `created_at`, and `is_archived` (default `false`).

### GET /memory/

Retrieves memories belonging to the authenticated user.

**Query parameters**
- `skip`: Pagination offset (`>= 0`, default `0`).
- `limit`: Maximum number of records to retrieve (`1..100`, default `20`).
- `category`: Optional exact category filter.
- `is_archived`: Optional boolean filter (`true` for archived, `false` for active; omitted returns both).

Example:

```text
GET /memory/?skip=0&limit=10&is_archived=false
```

Example with category filtering:

```text
GET /memory/?category=Learning
```

**Success response — 200 OK**

Returns a list of memory objects ordered by `id` ascending.

### GET /memory/{memory_id}

Retrieves a specific memory belonging to the authenticated user.

**Success response — 200 OK**

Returns the requested memory.

**Possible errors**
- `404 Not Found` — Memory does not exist or does not belong to the authenticated user.

### PUT /memory/{memory_id}

Replaces the editable fields of an existing memory.

**Request body — JSON**

```json
{
  "title": "Updated Machine Learning Notes",
  "content": "Updated notes about regression and classification.",
  "category": "Learning"
}
```

All editable fields are required (`is_archived` is updated via `PATCH`).

**Success response — 200 OK**

Returns the updated memory.

### PATCH /memory/{memory_id}

Partially updates an existing memory (including archiving/unarchiving).

**Request body — JSON**

```json
{
  "title": "Updated Machine Learning Notes",
  "is_archived": true
}
```

Only supplied fields are updated.

An empty update or explicit null values are rejected.

**Success response — 200 OK**

Returns the updated memory.

**Possible errors**
- `400 Bad Request` — Empty update.
- `404 Not Found` — Memory does not exist or does not belong to the authenticated user.
- `422 Unprocessable Content` — Invalid field values or explicit null values.

### DELETE /memory/{memory_id}

Deletes an existing memory belonging to the authenticated user.

**Success response — 200 OK**

```json
{
  "message": "Memory deleted successfully",
  "id": 42
}
```

**Possible errors**
- `404 Not Found` — Memory does not exist or does not belong to the authenticated user.

## 4. System & Health Check

### GET /

Checks whether the FastAPI application is responding (`{"message": "Welcome to Synapse"}`).

### GET /health

Returns `{"status": "healthy", "service": "synapse-api"}` (`200 OK`).

### GET /about

Returns `{"name": "Synapse", "purpose": "Personal Intelligence System"}` (`200 OK`).

## 4.1 Knowledge API (Phase 3)

All endpoints require Bearer JWT authentication and enforce user ownership.

- `GET /knowledge/collections` — List collections ordered by `name`, `id` (`skip`, `limit`).
- `POST /knowledge/collections` — Create collection (`name` 1–80, optional `description` ≤500). Returns `201`.
- `PATCH /knowledge/collections/{collection_id}` — Update collection name/description.
- `DELETE /knowledge/collections/{collection_id}` — Delete collection; preserves linked entries with `collection_id = null` (`ON DELETE SET NULL`).
- `GET /knowledge/entries` — List entries newest-updated first (`skip`, `limit`, `collection_id`, `topic`, `q` keyword `ILIKE` search).
- `GET /knowledge/entries/{entry_id}` — Retrieve single owned entry (`404` otherwise).
- `POST /knowledge/entries` — Create entry (`title` 3–150, `content` 1–20000, optional `collection_id`, `topic`, `source_url` http/https only, `source_label`). Cross-user `collection_id` returns `404`. Returns `201`.
- `PATCH /knowledge/entries/{entry_id}` — Partially update entry (cross-user `collection_id` returns `404`).
- `DELETE /knowledge/entries/{entry_id}` — Delete entry (`200` JSON).

## 4.2 Goals & Tasks API (Phase 3)

All endpoints require Bearer JWT authentication and enforce user ownership.

- `GET /goals/` — List goals (`skip`, `limit`, `status`: `active | completed | paused`).
- `GET /goals/{goal_id}` — Retrieve single owned goal.
- `POST /goals/` — Create goal (`title` 3–120, optional `description`, `status`, `target_date`, `progress` `0..100`). Returns `201`.
- `PATCH /goals/{goal_id}` — Partially update goal (records `completed` activity when transitioning to `completed`).
- `DELETE /goals/{goal_id}` — Delete goal; preserves linked tasks with `goal_id = null` (`ON DELETE SET NULL`).
- `GET /tasks/` — List tasks (`skip`, `limit`, `status`: `todo | in_progress | review | done`, `priority`: `low | medium | high`, `goal_id`).
- `GET /tasks/{task_id}` — Retrieve single owned task.
- `POST /tasks/` — Create task (`title` 3–140, optional `description`, `status`, `priority`, `due_date`, `goal_id`). Cross-user `goal_id` returns `404`. Returns `201`.
- `PATCH /tasks/{task_id}` — Partially update task (cross-user `goal_id` returns `404`; records `completed` activity when transitioning to `done`).
- `DELETE /tasks/{task_id}` — Delete task (`200` JSON).

## 4.3 Activity API (Phase 3 — Append-Only)

- `GET /activity/` — List authenticated user's activity events newest-first (`skip`, `limit`, `module`: `memory | knowledge | tasks | goals | studio`, `action`: `created | updated | archived | restored | deleted | completed`).
- No `POST`, `PUT`, `PATCH`, or `DELETE` endpoints are exposed. Events are written atomically inside entity mutation transactions (deletion events are recorded before deleting the entity).

## 4.4 Studio API (Phase 4)

All endpoints require Bearer JWT authentication and enforce user ownership. Canvas documents are stored as PostgreSQL `JSONB` (max 500 nodes, 1,000 edges, 2 MiB serialized).

- `GET /studio/workspaces` — List workspace metadata summaries (no heavy `canvas_data` blob) newest-updated first (`skip`, `limit`).
- `POST /studio/workspaces` — Create workspace (`name` 1–120, optional `description` ≤500, `template`: `blank | flowchart | mind_map | architecture | process`, optional `canvas_data`). Returns `201` with `version: 1`.
- `GET /studio/workspaces/{workspace_id}` — Retrieve full workspace including `canvas_data` and `version`.
- `PATCH /studio/workspaces/{workspace_id}` — Rename or update workspace description.
- `POST /studio/workspaces/{workspace_id}/duplicate` — Duplicate owned workspace and its `canvas_data` (`version: 1`).
- `PUT /studio/workspaces/{workspace_id}/document` — Save `canvas_data` with optimistic concurrency (`expected_version`). Increments `version` on success; returns `409 Conflict` with `current_version` if stale.
- `DELETE /studio/workspaces/{workspace_id}` — Delete workspace (records activity event first inside the same transaction).

## 5. Common HTTP Status Codes

| Status | Meaning |
|---|---|
| 200 | Request successful |
| 201 | Resource created |
| 204 | Resource deleted successfully |
| 400 | Invalid operation |
| 401 | Authentication required or invalid |
| 404 | Resource not found |
| 409 | Resource conflict |
| 422 | Validation failed |
| 500 | Internal server error |

## 6. Authentication Workflow

The frontend should follow this sequence:

1. Send registration details to `/auth/register`.
2. Authenticate through `/auth/login`.
3. Store the returned access token using an appropriate secure authentication strategy.
4. Include the token in protected API requests.
5. Handle `401 Unauthorized` responses by requesting authentication again.

The frontend must not attempt to determine user ownership independently. The backend is responsible for authorization.

## 7. Frontend Integration Guidelines

- Use the backend API rather than directly accessing the database.
- Keep API communication in a dedicated frontend service layer.
- Centralize the backend base URL in environment configuration.
- Include bearer authentication on protected requests.
- Handle loading, validation, authentication, and server errors.
- Never expose database credentials, JWT signing secrets, or other backend secrets.
- Do not assume an endpoint exists unless it is implemented in the backend.

## 8. Documentation Maintenance

Whenever an API endpoint, request schema, response schema, or authentication behavior changes, update this document.

The actual FastAPI implementation and its generated OpenAPI documentation remain the source of truth.
