# PostgreSQL integration testing

## Connection URL resolution

`alembic.ini` contains only Alembic's template placeholder (`driver://user:pass@localhost/dbname`). The project's `migrations/env.py` does not read or replace that option. It imports `engine` from `backend.app.database`, which constructs a `postgresql+psycopg` SQLAlchemy URL from the singleton `backend.app.config.settings` fields `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, and `POSTGRES_DB`.

Settings are loaded by Pydantic Settings: process environment variables override values from the repository-root `.env`; `.env` is not loaded when process `ENVIRONMENT=production`. The Settings singleton is initialized at import time, so set overrides before launching Alembic. Therefore an explicit process `POSTGRES_DB=...` does control the Alembic database. The repository does not read `DATABASE_URL` in the application or Alembic path; it cannot override `POSTGRES_DB`. Older documentation that sets `DATABASE_URL` for Alembic was incorrect. The commands below unset `DATABASE_URL` for clarity and verify the SQLAlchemy engine and live connection used by Alembic before migration.

## Safety contract

PostgreSQL integration tests require an explicitly named disposable database. The fixture does not drop tables or rewrite `alembic_version` in the database's default schema. Each fixture invocation creates a random `synapse_test_<uuid>` schema. Its SQLAlchemy engine passes libpq's connection-startup `options=-csearch_path=<schema>` to psycopg, so every physical DBAPI connection, including connections opened concurrently by worker threads, starts in that schema. The fixture creates application metadata and one test-only worker revision row there, then drops only that newly created schema. Separate schemas isolate concurrent tests and pytest workers.

Do not replace connection-startup options with a `SET search_path` call in a SQLAlchemy `connect` listener. With psycopg 3's default transaction behavior, `SET` starts a transaction; SQLAlchemy rollback-on-return can roll it back, silently returning a pooled connection to `public`. The earlier fixture checked `current_schema()` on one connection before returning it to the pool, then initialized metadata/version tables after that rollback. This explains the reported combination: the explicit `CREATE TABLE alembic_version` could encounter an existing relation in the schema selected at that point, while another connection targeting the generated empty schema could not find `users`. `alembic_version` is not part of `Base.metadata`; the fixture creates exactly one version table explicitly after application metadata creation.

Before creating the schema, the fixture requires all of the following:

- `SYNAPSE_TEST_DATABASE_URL` is a PostgreSQL URL on `localhost`/loopback using host port 5432 or 5433, or the CI `db`/`postgres` service using port 5432. Port 5433 is accepted only for loopback hosts.
- `SYNAPSE_TEST_DATABASE_NAME` exactly matches the URL database name and has a test/CI/verify/integration marker.
- `SYNAPSE_TEST_DATABASE_DISPOSABLE` is exactly `I_CONFIRM_THIS_IS_AN_EMPTY_DISPOSABLE_TEST_DATABASE`.
- The target name is not the configured application database, `synapse_db`, `synapse_m2e_acceptance`, `synapse_m5_m6_test`, or `synapse_m5_m6_migration_verify`, and is not production-named.
- A live connection reports the exact configured database and PostgreSQL 17.x.
- The live server reports its internal PostgreSQL port 5432, independent of the host-published port.
- The test connection reports its generated schema as `current_schema()` before metadata creation.

Keep **integration-test** databases strictly separate from **migration-verification** databases:
- Integration-test database (for `backend/tests/postgres`): creates/drops ephemeral `synapse_test_<uuid>` schemas from `Base.metadata`; never run Alembic migrations against it.
- Migration-verification database (for `alembic upgrade head` / `alembic check`): must be a separate brand-new empty database with a unique timestamp suffix; never reuse it for `backend/tests/postgres`.

If any condition fails, the fixture stops before schema creation. If the URL is absent, PostgreSQL-only tests are skipped; skipped tests are not acceptance evidence. The fixture never runs Alembic migrations. It uses model metadata only inside its generated schema.

## Local setup

Create a new empty database under a unique test name that is not blocked by `backend/tests/postgres/safety.py` and does not match the configured application database. In this Mac setup, Docker PostgreSQL is published at `127.0.0.1:5433` because Homebrew PostgreSQL owns host port 5432; the Docker container's PostgreSQL server still listens internally on 5432. `createdb` must fail if that name already exists; choose a different unique name instead of dropping or reusing an existing database. For example:

```sh
export SYNAPSE_TEST_DATABASE_NAME="synapse_m5_m6_pg_test_$(date -u +%Y%m%d%H%M%S)"
createdb -h 127.0.0.1 -p 5433 "$SYNAPSE_TEST_DATABASE_NAME"
psql -X -h 127.0.0.1 -p 5433 -d "$SYNAPSE_TEST_DATABASE_NAME" -Atc \
  "SELECT current_database(), current_setting('server_version'), inet_server_port()"
```

Confirm that the output names only the new database and PostgreSQL 17.x, with `inet_server_port()` equal to 5432. The `createdb`/`psql` command line targets Docker's host port 5433. Then configure the test process using the local PostgreSQL authentication method; do not put a real password in shell history or project documentation:

```sh
export SYNAPSE_TEST_DATABASE_URL="postgresql+psycopg://<local-test-user>:<URL-encoded-password>@127.0.0.1:5433/${SYNAPSE_TEST_DATABASE_NAME}"
export SYNAPSE_TEST_DATABASE_DISPOSABLE=I_CONFIRM_THIS_IS_AN_EMPTY_DISPOSABLE_TEST_DATABASE
```

Replace the placeholders locally. If local PostgreSQL uses trusted socket/passwordless authentication, use the matching local URL format without adding a password. Keep `POSTGRES_DB` pointed at the application's ordinary development database; the test fixture independently validates that its explicit test URL does not target that configured application database. If the application role lacks `CREATEDB`, create the empty database owned by that role using the container admin role (for example `docker exec synapse-db psql -U synapse -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${SYNAPSE_TEST_DATABASE_NAME}\" OWNER <app-role>"`).

Run the PostgreSQL suite and then the full backend suite:

```sh
ENVIRONMENT=test .venv/bin/pytest -q backend/tests/postgres
ENVIRONMENT=test .venv/bin/pytest -q
```

The fixture creates and removes a unique schema for each integration test. It does not delete the database. Do not run Alembic against the integration-test database. The blocked names `synapse_db`, `synapse_m2e_acceptance`, `synapse_m5_m6_test`, and `synapse_m5_m6_migration_verify` are explicitly rejected by `safety.py` and must not be reused.

## Migration acceptance (separate database)

Use a second newly created empty database with a unique timestamp suffix; do not use the development database or the integration-test database. In this Mac setup, target Docker's host port 5433, not Homebrew's host port 5432. Before any migration command, confirm the database does not already exist, then confirm `current_database()`, PostgreSQL version, host port, and `inet_server_port()` with `psql`. The host port should be 5433 while `inet_server_port()` should be 5432. Configure the backend connection variables for that dedicated migration database, then run:

```sh
export SYNAPSE_EXPECTED_MIGRATION_DATABASE="synapse_m5_m6_mig_verify_$(date -u +%Y%m%d%H%M%S)"
createdb -h 127.0.0.1 -p 5433 "$SYNAPSE_EXPECTED_MIGRATION_DATABASE"
psql -X -h 127.0.0.1 -p 5433 -d "$SYNAPSE_EXPECTED_MIGRATION_DATABASE" -Atc \
  "SELECT current_database(), current_setting('server_version'), inet_client_addr(), inet_server_port()"

unset DATABASE_URL
export ENVIRONMENT=test
export POSTGRES_DB="$SYNAPSE_EXPECTED_MIGRATION_DATABASE"
export POSTGRES_HOST=127.0.0.1
export POSTGRES_PORT=5433
.venv/bin/python - <<'PY'
import os
from sqlalchemy import text
from backend.app.database import engine

expected = os.environ["SYNAPSE_EXPECTED_MIGRATION_DATABASE"]
if engine.url.database != expected or engine.url.host not in {"localhost", "127.0.0.1"} or engine.url.port != 5433:
    raise SystemExit("Refusing migration: configured SQLAlchemy target does not match the verified local target")
with engine.connect() as connection:
    actual = connection.scalar(text("SELECT current_database()"))
    version = connection.scalar(text("SHOW server_version"))
    server_port = connection.scalar(text("SELECT inet_server_port()"))
if actual != expected or not version.split()[0].startswith("17.") or server_port != 5432:
    raise SystemExit("Refusing migration: live PostgreSQL identity does not match the verified target")
print(f"Verified Alembic engine target: database={actual}, PostgreSQL={version}, host_port={engine.url.port}, server_port={server_port}")
PY

.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/alembic check
```

Expected sole head: `41a6c9e2bd70`. A downgrade/re-upgrade drill is destructive to the schema and must be limited to a separately verified, empty disposable migration database; never perform it on a database with user data. This repository change does not run or authorize any migration.

For PostgreSQL integration tests, create a **different** new empty database from the migration-verification database. Keep `POSTGRES_DB` set to the normal application/development DB (as configured in `.env`) so the fixture can reject accidental use of that DB. Set `SYNAPSE_TEST_DATABASE_URL`, `SYNAPSE_TEST_DATABASE_NAME`, and `SYNAPSE_TEST_DATABASE_DISPOSABLE` only for pytest. The fixture URL may use Docker's host port 5433 on loopback; it independently requires the live container server to report internal port 5432. The fixture URL must name the separate test database and its random-schema cleanup never targets the application's default schema.

If you used the migration preflight exports in the same shell, restore the application DB settings from `.env` before starting pytest so the test-target guard can compare against the application's configured DB:

```sh
unset POSTGRES_DB POSTGRES_HOST POSTGRES_PORT
```

## CI

CI must provide its own disposable PostgreSQL 17 service database and the three explicit test variables above. The fixture allows the service host names `db` and `postgres`; it still checks the database name, version, confirmation, and isolated schema. Never pass a developer, acceptance, staging, or production database URL to CI tests.
