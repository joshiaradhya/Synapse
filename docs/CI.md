# Continuous Integration

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests targeting `main`. It does not deploy or connect to a production system.

## Jobs

- **Backend tests and migrations:** Python 3.14, pinned `requirements.txt`, disposable PostgreSQL 17 service, complete fast `backend/tests` suite, Alembic history/head inspection, fresh `upgrade head`, and `alembic check` against the isolated CI database. The job then runs `backend/tests/postgres -m postgres` with `SYNAPSE_TEST_DATABASE_URL` explicitly targeting that service. The PostgreSQL fixture rejects absent/unsafe URLs; unlike the SQLite suite, this job exercises real PostgreSQL transactions and locking.
- **Frontend checks and production build:** Node 22, `npm ci` from `frontend/package-lock.json`, TypeScript, ESLint, Node regression tests, and Next.js production build. Placeholder BFF URL/cookie values are test-only; no AI/OAuth keys are used.
- **Repository hygiene:** rejects tracked `.env` files except `.env.example`, scans tracked non-Markdown files for private-key PEM markers, and runs `git diff --check` against the PR base or prior push commit.

The workflow grants only `contents: read`, uses dependency caches, and cancels superseded runs. It has no deploy step, external scanner, or provider integration.

## Environment variables

Backend CI receives disposable PostgreSQL credentials, a test-only JWT key, `ENVIRONMENT=test`, and ordinary test values. These are literal non-production placeholders, not GitHub secrets. The database exists only for this workflow run. The frontend build receives `SYNAPSE_API_BASE_URL=https://api.example.invalid` and `SYNAPSE_COOKIE_SECURE=true`; it does not call a real backend. No `NEXT_PUBLIC_*` secrets or real provider credentials are required.

## Equivalent local checks

From repository root (with `.venv` dependencies installed and PostgreSQL available for migration commands):

```sh
.venv/bin/pytest backend/tests -q
.venv/bin/alembic history
.venv/bin/alembic heads
.venv/bin/alembic upgrade head
.venv/bin/alembic check
SYNAPSE_TEST_DATABASE_URL='postgresql+psycopg://<local-test-user>:<URL-encoded-password>@127.0.0.1:5432/synapse_test_integration' \
SYNAPSE_TEST_DATABASE_NAME=synapse_test_integration \
SYNAPSE_TEST_DATABASE_DISPOSABLE=I_CONFIRM_THIS_IS_AN_EMPTY_DISPOSABLE_TEST_DATABASE \
ENVIRONMENT=test .venv/bin/python -m pytest backend/tests/postgres -m postgres -q
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run lint
cd frontend && node --experimental-strip-types --test tests/*.test.mjs && npm run build
```

Use separate, newly created empty PostgreSQL 17 databases for migration verification and worker integration tests, never a production or normal development database. Alembic uses the backend SQLAlchemy engine built from `POSTGRES_*` settings; `DATABASE_URL` and `alembic.ini`'s placeholder URL are not used. The process `POSTGRES_DB` overrides `.env`. Verify the actual engine target before migration using the procedure in `docs/POSTGRES_TESTING.md`. The PostgreSQL test fixture requires an exact database-name match plus explicit disposable confirmation and cleans only its generated per-test schema. Set backend environment variables to test-only values. Do not put real secrets in shell commands or history.

## Diagnosing failures

- SQLite-compatible backend test failures: inspect the failing test and its fixture output.
- PostgreSQL integration failures: confirm the PostgreSQL 17 service is healthy and `SYNAPSE_TEST_DATABASE_URL` is set to the disposable service. A successful run must report executed tests, not skips; the suite covers row locks, `SKIP LOCKED`, concurrency and recovery behavior.
- Alembic failure: inspect `history`/`heads`, confirm the CI database is reachable, and compare model metadata with migrations. Do not fix CI by pointing it at another database.
- Frontend install failure: check lockfile consistency and npm registry availability.
- Build font failure: `next/font/google` fetches Instrument Serif, Inter and JetBrains Mono at build time. CI runners need outbound access to Google Fonts. This is a known network dependency; typography was not removed or replaced by CI configuration.
- Hygiene failure: remove accidentally tracked env/private-key files and inspect the exact diff. Do not print credential values in job logs.

## What CI does not verify

CI does not test production credentials, deployment infrastructure, browser/device visual behavior, backups/restores, production-scale load/capacity, external OAuth/MCP providers, paid APIs, or production database data. It does not implement deployment or migration rollback. PostgreSQL tests cover bounded correctness scenarios, not production capacity. The M1-D restore drill remains an operational requirement.

## Branch protection recommendation

Repository owners should consider requiring the Backend, Frontend, and Repository hygiene jobs before merging to `main`, plus review approval as appropriate. No branch protection settings are changed by this repository workflow.
