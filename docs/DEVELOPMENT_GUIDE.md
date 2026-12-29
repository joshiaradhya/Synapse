# Synapse Development Guide

## 1. Prerequisites

The following tools are required for backend development:

- Python 3.14
- Git
- Docker Desktop
- PostgreSQL (provided through Docker Compose)
- pip

A Python virtual environment is recommended.

## 2. Project Setup

Clone the repository:

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd Synapse
```

Create a virtual environment:

```bash
python3.14 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## 3. Environment Configuration

Create a `.env` file in the project root.

Required configuration:

```env
POSTGRES_USER=synapse
POSTGRES_PASSWORD=your-local-database-password
POSTGRES_DB=synapse_db
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

JWT_SECRET_KEY=your-generated-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Generate a strong JWT secret locally:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Never commit `.env` or expose secrets in source code, logs, documentation, or public repositories.

## 4. Start the Database

Start Docker Desktop.

From the project root, run:

```bash
docker compose up -d
```

Check the running container:

```bash
docker ps
```

Check PostgreSQL readiness:

```bash
docker exec synapse-db pg_isready -U synapse -d synapse_db
```

To stop the database without deleting its persistent data:

```bash
docker compose stop
```

To start it again:

```bash
docker compose up -d
```

Do not use `docker compose down -v` unless intentionally deleting the database volume and its contents.

## 5. Database Migrations

Synapse uses Alembic to manage database schema changes.

Check the current migration:

```bash
alembic current
```

List available migration heads:

```bash
alembic heads
```

View migration history:

```bash
alembic history
```

Apply pending migrations:

```bash
alembic upgrade head
```

Verify the schema matches SQLAlchemy models:

```bash
alembic check
```

## 6. Start the Backend Server

```bash
.venv/bin/python -m uvicorn backend.app.main:app --reload
```

API base URL: `http://127.0.0.1:8000`
OpenAPI docs: `http://127.0.0.1:8000/docs`

## 7. Frontend Development (Next.js)

Requires Node.js 20+ (LTS recommended).

```bash
cp frontend/.env.example frontend/.env.local
npm --prefix frontend install
npm --prefix frontend run dev
```

Frontend URL: `http://127.0.0.1:3000`

Checks:

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
```

## 8. Running Tests

```bash
.venv/bin/pytest backend/tests -v
```

*(Note: run against `backend/tests` directly rather than bare `pytest` so standalone helper script `backend/test_db.py` is not collected.)*
## Production configuration contract (M1-A)

Backend settings are server-only and must be supplied through the process environment in production. `ENVIRONMENT=production` disables loading the repository-root `.env`; production requires PostgreSQL settings and `JWT_SECRET_KEY` from the environment. The API fails at startup when required values are missing or invalid. `DEBUG=true`, a JWT key under 32 bytes, a database password under 16 characters, non-HS256 algorithm, invalid ports, insecure frontend origin, or explicit insecure cookies are rejected in production. These length thresholds are baseline safeguards; provision randomly generated secrets and do not reuse local values.

Copy root `.env.example` to `.env` for local backend and Compose development only. It contains placeholders, not working credentials. Keep `.env` untracked. Never put backend credentials, JWT keys, or session tokens in `NEXT_PUBLIC_*` variables.

Frontend BFF variables belong to the Next.js server environment. `SYNAPSE_API_BASE_URL` is an absolute backend URL; production requires HTTPS. `SYNAPSE_COOKIE_SECURE` is optional; production rejects `false` and sets cookies Secure. `frontend/.env.example` is a local-only example. The browser receives neither variable.

### Secret classification

| Variable | Classification | Guidance |
|---|---|---|
| `POSTGRES_PASSWORD` | Required runtime secret | Long random unique value in production; local placeholder in development |
| `JWT_SECRET_KEY` | Required runtime secret | At least 32 bytes in production; generate with a cryptographically secure generator |
| `POSTGRES_USER`, `POSTGRES_DB` | Required configuration, not intrinsically secret | Restrict deployment access; never include passwords in these values |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Required/optional connection configuration | Host defaults to localhost and port to 5432 for development; production must explicitly configure reachable database endpoint |
| `ENVIRONMENT`, `DEBUG`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `FRONTEND_ORIGIN`, `COOKIE_SECURE` | Non-secret security/runtime configuration | Production validation applies; `DEBUG` must remain false |
| `SYNAPSE_API_BASE_URL` | Frontend server-only configuration | Production HTTPS URL; do not expose with `NEXT_PUBLIC_` |
| `SYNAPSE_COOKIE_SECURE` | Frontend server-only cookie configuration | Optional; never false in production |

No browser-public environment variable is required by the current application. The CSRF token is intentionally a non-HttpOnly same-site cookie so same-origin JavaScript can submit the double-submit header; it is not a backend secret. Session JWT remains HttpOnly.

### Provisioning and rotation

For production, inject secrets through the selected hosting platform's protected environment/secret facility; the repository does not assume a provider. Do not copy a developer `.env` to production, print values, include them in diagnostics, or commit them. Restrict who can read/update them and keep backups protected. Rotation is an operational change: changing the JWT signing key invalidates existing sessions; coordinate it as a planned incident/security action. Rotate the database credential in coordination with the database service. M1-A does not rotate current secrets.

### Deployment-specific decisions still open

Choose deployment host, trusted reverse-proxy headers, PostgreSQL endpoint/TLS policy, secret storage facility, backup ownership, and whether API/frontend are deployed together. The repository does not configure CORS or trusted-host middleware; current browser traffic uses the same-origin BFF. If direct cross-origin browser API access is later needed, define exact allowlists before enabling it.

## Structured logging and request correlation (M1-C)

The FastAPI process configures standard-library logging once during application initialization. Production emits one-line JSON records; development emits readable text. Request lifecycle records include timestamp, level, service, environment, event, request ID, method, route template, status and duration. Error records include an error category, not raw exception text.

The API accepts `X-Request-ID` only when it matches 1–64 ASCII letters, digits, dot, underscore or hyphen. Otherwise it generates a UUID hex ID. The response returns the selected ID in `X-Request-ID`, and context-local state correlates records safely across concurrent requests. The Next.js protected BFF preserves a valid incoming ID or generates one, forwards it upstream, returns it to the client, and emits a structured server-side event only when the upstream is unreachable.

Inspect local backend logs in the terminal running Uvicorn. In production, capture stdout/stderr using the chosen host's normal process log facility; no cloud logging provider is assumed or configured here.

Intentionally excluded: request/response bodies, passwords, JWTs, cookies, authorization/CSRF headers, API keys, database URLs, SQL parameters, and user-authored Memory/Research/Learning/Task/AI content. Database failures record a generic category and request context only. Do not add logging of exception messages or payloads without a separate redaction review.

## Durable automation worker (M2-D)

The API and worker are separate processes sharing PostgreSQL. The API never starts the worker, and worker startup never applies migrations. Apply reviewed migrations explicitly with `alembic upgrade head` before starting either process. The worker validates database access, the expected schema revision, and the supported action registry before it reports `ready`.

Start the API and worker independently from the repository root:

```bash
.venv/bin/python -m uvicorn backend.app.main:app --reload
.venv/bin/python -m backend.app.worker
```

The worker exits or remains non-ready when configuration/schema/action compatibility fails. On shutdown it marks its registry row `draining`, stops claiming, and gives current actions the configured grace period; unfinished leases become recoverable after expiry. Do not run multiple processes with the same worker ID; the runtime generates a UUID identity per process.

Worker configuration is optional for API-only deployments and uses safe defaults from `.env.example`: `WORKER_CONCURRENCY=2`, `WORKER_POLL_SECONDS=1`, `WORKER_POLL_MAX_SECONDS=5`, `WORKER_LEASE_SECONDS=60`, `WORKER_HEARTBEAT_SECONDS=20`, `WORKER_READINESS_STALE_SECONDS=60`, `WORKER_ACTION_TIMEOUT_SECONDS=30`, `WORKER_RETRY_BASE_SECONDS=5`, `WORKER_RETRY_MAX_SECONDS=300`, and `WORKER_SHUTDOWN_GRACE_SECONDS=30`. Bounds are validated by application settings. The initial values need workload-specific operational validation; they are not production capacity guarantees.

Durable enqueue readiness requires at least one fresh `ready` registry row with compatible schema/action registry and capability for the saved action. `starting`, `draining`, stale, incompatible, and absent workers do not count. Replays of already accepted idempotency keys return the original execution without needing a currently ready worker. New requests fail closed with `503` when readiness cannot be established.

### PostgreSQL integration tests

The fast backend suite uses SQLite and cannot establish PostgreSQL locking, `SKIP LOCKED`, or isolation behavior. Run those tests only against a newly created, empty disposable PostgreSQL 17 database using `SYNAPSE_TEST_DATABASE_URL`, `SYNAPSE_TEST_DATABASE_NAME`, and the exact disposable confirmation described in `docs/POSTGRES_TESTING.md`. The fixture creates a random schema per test and drops only that schema. Never point it at the development database or an existing acceptance database.

```bash
export SYNAPSE_TEST_DATABASE_NAME=synapse_test_integration
export SYNAPSE_TEST_DATABASE_URL='postgresql+psycopg://<local-test-user>:<URL-encoded-password>@127.0.0.1:5433/synapse_test_integration'
export SYNAPSE_TEST_DATABASE_DISPOSABLE=I_CONFIRM_THIS_IS_AN_EMPTY_DISPOSABLE_TEST_DATABASE
ENVIRONMENT=test .venv/bin/python -m pytest backend/tests/postgres -m postgres -q
```

Replace the credential placeholders locally and do not put real passwords in command history. CI uses a dedicated database separate from the migration-verification database. A passing SQLite suite does not replace this test.

For readiness troubleshooting, inspect the worker process logs and its registry row using the normal database operator account; do not print connection strings or secrets. Verify the worker schema revision matches the Alembic head, the registry is `ready`, the database-generated heartbeat is fresh, and `supported_actions` contains the action. A non-ready worker does not authorize enqueue.
