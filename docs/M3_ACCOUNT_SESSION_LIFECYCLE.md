# M3 — Account and Session Lifecycle

Status: implementation is present in the current worktree; milestone acceptance is pending full verification and review.

## Scope and behavior

- Existing PostgreSQL users, Argon2 password hashes, normalized-email uniqueness, Google OIDC identity linking, and user settings remain the account source of truth. `UserSettings.display_name` remains the profile field; email and password changes are not part of this batch.
- New password and Google logins create a random server-recorded session and a signed access JWT containing its opaque session ID. The JWT remains in the existing HttpOnly, SameSite=Lax BFF cookie; the bearer token is not stored in the database or returned by the BFF.
- Protected backend requests validate both JWT signature/expiry and, when present, the session row's owner, revocation state, and database expiry. Session creation and revocation events are stored without passwords, tokens, IP addresses, user agents, or request bodies.
- Existing short-lived JWTs without a session claim remain valid until their original JWT expiry for rollout compatibility. They are not listed or individually revocable. New sign-ins use revocable records.
- The configured access-token lifetime is fixed. There is no refresh token or sliding renewal endpoint; expiration requires sign-in again. This keeps the existing token format and avoids a second long-lived credential.
- `POST /auth/logout` revokes the current persisted session. The Next.js logout BFF clears its cookies even if the API is unreachable and returns whether server revocation was confirmed. A 401 means the server already rejects the token. Other upstream failures mean the browser is cleared but revocation could not be confirmed; copied credentials remain valid only until JWT expiry.
- `GET /auth/sessions` lists up to 50 active sessions scoped to the account. `DELETE /auth/sessions/{session_id}` revokes one owned session. `POST /auth/sessions/revoke-others` revokes all other active sessions and leaves the current one active.
- A revocation prevents later authorization checks from accepting that session. Requests that already passed authentication before the revocation transaction commits may finish; every protected mutation does not hold a session-row lock for its entire application transaction.
- A protected-request 401 signals the frontend auth context to clear local user state and return to sign-in. Existing same-origin and double-submit CSRF checks remain on BFF mutations.

## Storage and operations

Migration `f6c18a7d9301` adds `auth_sessions` and `auth_session_events`. The migration is additive. Apply it with the controlled Alembic procedure after reviewing the target and backup; do not run schema creation on startup. Sessions and audit rows are account-owned and cascade only if an account is deleted through a future approved lifecycle. Expired session cleanup/retention is not automated in M3 and must be designed before long-term high-volume operation.

## Acceptance criteria

- A login persists a session record and an authenticated request survives API process reinitialization against the same PostgreSQL database and stable signing secret.
- Logout, single-session revocation, and revoke-others prevent subsequent requests from using the revoked JWT, without affecting another account.
- Google OIDC and password login both issue the same session type; password login and existing email behavior remain compatible.
- Expired records are rejected even if the signed JWT has not yet expired; malformed and legacy tokens retain safe behavior.
- Settings profile/preferences still persist, session failures are surfaced safely, and no credential or private content is logged or serialized.
- PostgreSQL migration, concurrency, and multi-instance verification are required before M3 acceptance. Local SQLite/API tests are not a substitute for that verification.

## Known limits

- No refresh-token rotation, device fingerprinting, session IP/UA collection, password-change flow, account deletion, email change, or automatic audit/session retention is implemented.
- A request authenticated immediately before a concurrent revocation is not forcibly interrupted. This is the documented request-boundary semantics.
- Live Google provider testing still requires privately provisioned credentials and a configured redirect; no credentials are stored in the repository.

## Latest verification status

The latest Codex-run full backend suite reports **162 passed, 37 skipped, 0 failed**; the skips are PostgreSQL integration tests because `SYNAPSE_TEST_DATABASE_URL` was unset. PostgreSQL 17.12 is installed locally, but this execution environment cannot verify/connect to the local service (`Operation not permitted` on socket and process probes), so no disposable database was created or used. `alembic heads` reports the code-level head `f6c18a7d9301`; no live migration, `alembic check`, PostgreSQL concurrency or schema-parity result is claimed. M3 PostgreSQL acceptance remains pending host-side verification against a newly provisioned disposable database. Live Google OIDC and deployed multi-instance durability remain separate unverified gates.

Profile fields and comprehensive user settings are now tracked as a separate M3-P extension in `docs/PROFILE_SETTINGS.md`; the M3 session behavior above is unchanged.
