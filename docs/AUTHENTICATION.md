# Authentication and account persistence

## Account storage

User accounts, password hashes, and Google subject links live in PostgreSQL through the configured SQLAlchemy database. FastAPI startup does not create, reset, or drop application tables. The development Compose service uses the named `postgres_data` volume; stopping Compose preserves it, while removing that volume destroys local data. Do not use test databases for normal development accounts.

The repository does not define a production deployment provider. Production must supply a durable PostgreSQL service with persistent storage, backups, and a tested recovery process. Provision separate development, test, and production databases. Keep production database coordinates and credentials in the deployment's protected environment/secret mechanism; never copy local test accounts to production.

## Application sessions (M3)

New password and Google sign-ins create a PostgreSQL `auth_sessions` row and issue an HS256 access JWT containing its opaque session ID. The BFF keeps the JWT in the existing HttpOnly, SameSite=Lax cookie; the backend stores only the session identifier and lifecycle timestamps, not the JWT. Each new-format authenticated request verifies that its session belongs to the token's user, is not revoked, and has not expired. `POST /auth/logout`, `DELETE /auth/sessions/{session_id}`, and `POST /auth/sessions/revoke-others` revoke server-side state. `GET /auth/sessions` returns the current account's active sessions only.

Existing JWTs issued before the session migration have no session ID and remain accepted until their original expiry for compatibility. They do not appear in session inventory or gain per-session revocation. Newly issued tokens use the configured fixed lifetime; no refresh token or sliding lifetime is implemented. When a protected BFF request returns 401, the frontend clears its local auth context and returns to sign-in. The logout BFF always clears local cookies; it separately reports when server revocation could not be confirmed because the backend was unavailable. Such a copied JWT remains valid only until its signed expiry.

Session audit rows record only session creation/revocation type, owning user, session ID, and timestamp. No request body, password, token, user agent, or IP address is stored. An in-flight request that passed authentication before a concurrent revocation may finish; later checks reject the revoked session. Expired session/audit retention is not automated yet.

Email identity normalization is explicit: trim only ASCII space, tab, line feed, carriage return, form feed, and vertical tab from both edges, then lowercase and validate the address. PostgreSQL enforces uniqueness using the same trim-character set and lowercase expression. Internal whitespace is not removed. The migration preflights existing identities under the expanded rule and stops without changing accounts when collisions exist; resolve those conflicts manually without merging or deleting accounts.

Email/password login attempts use PostgreSQL-backed, atomic HMAC-keyed counters shared across backend instances. A request reserves the account counter before password verification, closing the concurrent stale-read window; successful authentication clears the account bucket. The account threshold is five attempts per 15-minute window, followed by a 15-minute lockout; the sixth attempt is rejected. Only keyed digests are stored, not email addresses or IPs. Network throttling is applied only when `TRUSTED_PROXY_CIDRS` is configured and the immediate TCP peer matches one of those CIDRs. In that case, FastAPI accepts exactly one valid `X-Forwarded-For` IP from that peer; missing, chained, malformed, or untrusted headers do not create a network bucket. The ingress must overwrite the header with the verified client IP and prevent direct access that bypasses the ingress. The Next.js BFF does not forward browser-supplied IP headers. Therefore, BFF-based login is account-throttled by default and does not share a global BFF-address bucket. Network throttling is not production-ready until the deployment has a verified ingress identity boundary and configures its proxy CIDRs. The table is required for login after migration `e4b2c9a71d53` is applied.

## Environment contract

The backend requires `ENVIRONMENT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, and `JWT_SECRET_KEY` (plus optional host/port). `TRUSTED_PROXY_CIDRS` is optional and must contain only immediate ingress proxy CIDRs whose configuration overwrites `X-Forwarded-For` with a single verified client IP. Never configure broad or user-controlled ranges. Production additionally requires a strong stable `JWT_SECRET_KEY` (at least 32 bytes), a strong database password, `DEBUG=false`, secure cookies, and an HTTPS `FRONTEND_ORIGIN`. Configure these values identically across backend instances. Changing the JWT key invalidates existing sessions; it does not change stored passwords or delete accounts.

The Next.js BFF uses server-only `SYNAPSE_API_BASE_URL` and `SYNAPSE_COOKIE_SECURE`; production requires an HTTPS API URL and secure cookies. Never put backend secrets or the Google client secret in `NEXT_PUBLIC_*` variables.

For Google sign-in, set the backend `GOOGLE_CLIENT_ID` and the Next.js server-only `SYNAPSE_GOOGLE_CLIENT_ID`, `SYNAPSE_GOOGLE_CLIENT_SECRET`, and `SYNAPSE_GOOGLE_REDIRECT_URI`. The client IDs must match. Empty/example values in `.env.example` are placeholders only; credentials are not included in this repository.

## Google Cloud Console setup

1. Create or select a Google Cloud project and configure the OAuth consent screen for the intended audience.
2. Create an OAuth 2.0 **Web application** client.
3. Add the exact BFF callback URL as an authorized redirect URI. Local example: `http://127.0.0.1:3000/api/auth/google/callback`. Production must use the public HTTPS BFF origin and the same `/api/auth/google/callback` path.
4. Put the client ID in both backend and BFF server environments; put the client secret only in the BFF server environment. Do not paste either credential into source, browser variables, logs, or support messages.
5. Restart the backend/BFF after configuration. Google sign-in uses authorization code + PKCE, short-lived HttpOnly state/nonce/verifier cookies, and an HMAC binding over state, nonce, and verifier. The backend verifies Google's signed ID token and verified email before linking by normalized email or creating an account.

The OAuth flow requires a reachable Google token/JWKS endpoint. No provider credential is required for email/password authentication or local tests.

## Migration and recovery

Apply the versioned schema through the controlled deployment process before deploying code that depends on it. For a locally configured target, inspect `alembic current` and `alembic heads`, then apply `.venv/bin/alembic upgrade head` to that explicitly selected database and verify with `.venv/bin/alembic check`. Never point migration commands at a production database without the deployment's reviewed release procedure and backup.

Migration `da71c42f59b0` adds a nullable unique Google subject and the initial normalized-email index. Migration `e4b2c9a71d53` expands the email index to the complete ASCII whitespace contract and creates the shared login-throttle table. Migration `f6c18a7d9301` adds revocable session and in-app notification tables without rewriting account rows. The email migration's collision preflight runs before schema changes and fails without changing account rows if addresses collide under the expanded rule. Resolve ownership conflicts through an approved account-recovery process; never delete or merge accounts automatically.

Both migrations advance the worker registry schema compatibility marker. Drain/stop older worker processes before applying the latest migration, then deploy/start API and worker code built for the new head. Durable enqueue intentionally remains unavailable until a compatible worker is ready.

Keep a stable JWT signing secret across restarts and all instances. Plan secret rotation as a deliberate session-invalidation event. Database backup and restore procedures are documented in [Database Operations](DATABASE_OPERATIONS.md) and [Disaster Recovery](DISASTER_RECOVERY.md); Compose volume persistence is not a backup.

## Known diagnosis boundary

Registration and login now share the explicit ASCII-edge-whitespace/lowercase normalization contract, and PostgreSQL enforces it with an expression unique index. The application uses PostgreSQL and normal startup has no schema-reset path; the local Compose database has a named volume. Repository evidence therefore does not establish that a restart deletes accounts. If a user sees that behavior, compare the non-secret database name/host/environment and confirm that all backend instances use the same database and JWT configuration. A changed JWT secret affects sessions, not password verification.

During this implementation pass, the effective settings projection reported the local PostgreSQL database name `synapse_m2e_acceptance` over a local Unix socket; this differs from the `synapse_db` placeholder in `.env.example`. No connection or data query was made. This demonstrates that launch environments can resolve different configured database targets; it does not establish which target was used when an account was registered or whether that explains a reported login failure.
