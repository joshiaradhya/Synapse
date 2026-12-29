# Profile and Settings

Status: implementation is present in the current worktree. PostgreSQL migration verification and browser acceptance are pending; see `docs/EXECUTION_STATUS.md`.

## Ownership and storage

- `users` remains the source for email, account creation time, password hash, and Google identity. Email is displayed read-only; this feature does not change credentials or identity linking.
- `user_profiles` stores optional unique username, bio, language, IANA timezone, country/region code, and an optional validated avatar. Its primary key is also a foreign key to the owning user. Avatar data is limited to 2 MiB and PNG/JPEG/WebP signatures; SVG and arbitrary file types are rejected.
- `user_settings` remains the single row for application preferences, appearance, supported notification categories, and the existing display name. Date/time formats are owned by `user_profiles`; they are not duplicated in `user_settings`.
- All profile and settings operations use the authenticated user's ID. Profile avatar reads require a valid session and return `private, no-store` media responses. Mutations pass through the existing same-origin and double-submit CSRF protected BFF.
- Migration `9a6d2f31bc40` follows `f6c18a7d9301`. It adds a profile table and preference columns with server defaults/check constraints, preserving existing account and settings rows. Use the normal reviewed Alembic deployment procedure; application startup does not create or migrate tables.

## Current API

- `GET /profile/` returns the authenticated account's public profile fields, account creation/status, whether Google is linked, and an authenticated avatar URL when one exists.
- `PATCH /profile/` updates only supplied display/profile fields. Username is trimmed and lowercased; duplicate usernames return 409. Language tags and IANA timezone names are validated. Email, account status, provider identity, and creation date are read-only.
- `PUT /profile/avatar` accepts multipart field `image`, PNG/JPEG/WebP only, maximum 2 MiB. `GET /profile/avatar` streams only the caller's image. `DELETE /profile/avatar` removes the caller's image.
- `GET/PATCH /settings/` reads or partially updates the caller's preferences. Supported controls are theme, accent, density, text scale, reduced motion, contrast, default landing page, task/automation in-app notification preferences, existing legacy memory-auto-context preference, and bounded privacy note.
- `GET /settings/export` is the existing account-scoped JSON export; it now includes profile and supported settings. It never contains password hashes, JWTs, session IDs, provider tokens, or backend secrets. Avatar data is included as base64 only in the explicit user-requested export.

## Functional controls and limits

Profile identity, account date, linked Google status, avatar, bio, username, locale/timezone and formats are persisted. Session inventory/revocation/logout reuse M3. The workspace JSON export and task/automation notification preferences reuse M4.

Appearance controls persist to PostgreSQL and apply across the frontend: light/dark/system theme, violet/blue/teal/amber accent, compact/comfortable shared card spacing, base text scale, reduced motion, and stronger outlines. The default landing page is used after signup/signin when no explicit `next` URL was requested. Language/timezone are persisted and the Profile account timestamp uses them; unrelated modules may still use browser locale formatting. Week-start preference is not exposed because no calendar currently consumes it.

User-selectable AI provider/model selection, BYOK secrets, premium-provider fallback, autonomy controls, memory retention policies, and account adaptation history are not implemented. The server-side AI Gateway provisions a per-user Synapse key for new accounts, offers create/rotate/revoke for accounts without an active key, and displays the effective Personal or Student request allowance. Personal is the default; Student is operator-provisioned and audited, has a required expiration, and receives only higher request/concurrency limits over the same model pool. No payment processing or self-service upgrade is active. The current Memory workspace remains user-managed and memory behavior is identical across plans; the old `memory_auto_context` setting is retained for compatibility and is not presented as a user-facing toggle. Email/push/sound security notifications, measured storage, MCP credentials and diagnostics export, account deletion, email/password changes, and organization settings remain unavailable and are not represented as functional controls.

## Verification and extension

SQLite-backed API tests cover ownership, defaults, validation, username conflicts, avatar limits and formats, and persistence shapes. PostgreSQL-specific tests also cover API persistence/isolation and database username uniqueness, but they were skipped in the latest run because no guarded database URL was available. They do not verify the migration or database constraints until actually run against PostgreSQL 17. Manual browser checks should cover profile editing, avatar upload/removal, settings search/categories, appearance persistence after reload and on another browser session, mobile layouts, and keyboard focus.

Future workspace/organization policy should be introduced through an explicit settings scope and capability service rather than client-side feature hiding. Adaptive Intelligence options should appear only when there is a backend-enforced, observable capability they govern.
