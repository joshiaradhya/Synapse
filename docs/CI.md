# Continuous Integration

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests targeting `main`. It does not deploy or connect to a production system.

## Jobs

- **Backend tests and migrations:** Python 3.14, pinned `requirements.txt`, disposable PostgreSQL 17 service, complete `backend/tests` suite, Alembic history/head inspection, fresh `upgrade head`, and `alembic check` against the isolated CI database.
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
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run lint
cd frontend && node --experimental-strip-types --test tests/*.test.mjs && npm run build
```

Use a disposable local database for `alembic upgrade head` and `alembic check`, never a production database. Set backend environment variables to test-only values. Do not put secrets in shell commands or history.

## Diagnosing failures

- Backend test failures: inspect the failing test and PostgreSQL service health output; the suite intentionally targets SQLite fixtures while Alembic uses the disposable PostgreSQL service.
- Alembic failure: inspect `history`/`heads`, confirm the CI database is reachable, and compare model metadata with migrations. Do not fix CI by pointing it at another database.
- Frontend install failure: check lockfile consistency and npm registry availability.
- Build font failure: `next/font/google` fetches Instrument Serif, Inter and JetBrains Mono at build time. CI runners need outbound access to Google Fonts. This is a known network dependency; typography was not removed or replaced by CI configuration.
- Hygiene failure: remove accidentally tracked env/private-key files and inspect the exact diff. Do not print credential values in job logs.

## What CI does not verify

CI does not test production credentials, deployment infrastructure, browser/device visual behavior, backups/restores, load or concurrency capacity, external OAuth/MCP providers, paid APIs, or production database data. It does not implement deployment or migration rollback. The M1-D restore drill remains an operational requirement.

## Branch protection recommendation

Repository owners should consider requiring the Backend, Frontend, and Repository hygiene jobs before merging to `main`, plus review approval as appropriate. No branch protection settings are changed by this repository workflow.
