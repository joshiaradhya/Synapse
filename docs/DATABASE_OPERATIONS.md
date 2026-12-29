# Synapse Database Operations

Status: operational procedure draft; provider-neutral. No backup automation is installed by this repository. Do not treat Compose's named volume as a backup.

## Scope and prerequisites

The current development database is PostgreSQL 17 in Compose service `db`, container `synapse-db`, volume `postgres_data`. Production topology is intentionally unspecified. Use PostgreSQL client tools (`pg_dump`, `pg_restore`, `psql`, `createdb`) compatible with the server version. Obtain connection coordinates and credentials through the approved environment/secret mechanism; never put a password directly in a command, shell history, URL, ticket, or log.

## Production migration policy

Production schema changes are forward-only by default. Do not use `alembic downgrade` as a rollback strategy against populated production data: several feature migrations intentionally remove feature-owned tables or columns on downgrade, which can destroy user records. Recover an application release by deploying a forward-compatible previous application version where possible, or by restoring a verified backup into a new isolated database and making an approved cutover. A migration requiring destructive reversal needs a reviewed data-preservation plan and explicit preflight guards before it can be considered for production. Take and verify a backup before every production migration; `alembic check` verifies model parity, not data recoverability.

For local Compose, `.env` supplies Compose interpolation and must remain private. For non-interactive `pg_dump`, use a protected `PGPASSFILE` (PostgreSQL passfile format, owner-only permissions such as `0600`) or an approved secret-injection mechanism. Do not use `PGPASSWORD` in commands where process environments may be inspected. Remove temporary credential files securely when the operation completes.

## Full logical backup

Recommended format: PostgreSQL custom archive (`-Fc`), which is compressed by default and supports selective restore. A full backup includes schema, data, and database objects represented by `pg_dump`; cluster-global roles/tablespaces are not included. Record required role definitions separately through an approved secure process; do not put role passwords in the dump procedure output.

Example (run in a controlled shell; values are environment variables, no password argument):

```sh
umask 077
export PGHOST="$BACKUP_DB_HOST" PGPORT="$BACKUP_DB_PORT" PGUSER="$BACKUP_DB_USER" PGDATABASE="$BACKUP_DB_NAME"
export PGPASSFILE="$SECURE_PGPASSFILE"
pg_dump --format=custom --no-owner --file="$BACKUP_DIR/synapse-$(date -u +%Y%m%dT%H%M%SZ).dump"
unset PGPASSFILE PGUSER PGDATABASE PGHOST PGPORT
```

Use a directory writable only by the backup operator. The command intentionally does not upload anywhere. In production, encrypt backups at rest and in transit with keys controlled separately from the backup store; restrict read/restore access and audit access. Never store the only encryption key beside the backup.

### Verify each backup

```sh
pg_restore --list "$BACKUP_FILE" >/dev/null
sha256sum "$BACKUP_FILE" > "$BACKUP_FILE.sha256"
```

Protect the checksum alongside the archive. A successful listing/checksum only validates archive readability/integrity, not recoverability. Periodically restore into a disposable isolated database and run the recovery verification below.

### Retention recommendation

Provisional early-stage policy: daily backups retained 14 days and weekly backups retained 8 weeks, subject to storage/security review and approved RPO/RTO. Keep at least one encrypted copy outside the database host/volume. This is a recommendation, not implemented automation or a claim of compliance. Local development backups may be kept only as long as needed and must be protected like the data they contain.

## Restore into a new target (preferred)

Restoring into a newly created empty database avoids overwriting the current database and supports a safer cutover. **Do not point restore commands at the current database unless an authorized recovery decision explicitly requires replacement.**

1. Declare incident owner, target, chosen verified backup, expected recovery point, and application compatibility version. Confirm the target is isolated and empty.
2. Verify archive listing and checksum. Confirm PostgreSQL major-version compatibility and that required roles/ownership strategy is understood.
3. Create an empty target database using approved admin access. Do not use `--clean` or drop a database as a shortcut.
4. Restore:

```sh
pg_restore --exit-on-error --no-owner --dbname="$PGDATABASE" "$BACKUP_FILE"
```

Do not place credential-bearing URLs in shell history; prefer `PGPASSFILE` and safe connection variables. If restoring into a new database, use non-secret host/port/database variables and pass credentials through the protected mechanism described above.

5. Verify expected tables and migration state:

```sh
psql -X -v ON_ERROR_STOP=1 -c '\dt'
.venv/bin/alembic current
.venv/bin/alembic check
```

Ensure Alembic targets the restored database, not the old one. Verify a known non-sensitive row count or domain invariant with an operator-approved query.
6. Point a non-public application instance at the restored database using the deployment's protected configuration. Check `/health/live`, `/health/ready`, login/session, and basic read/write flows with a designated test account.
7. Record backup ID/checksum, restore start/end, observed recovery point, errors, verification, and decision owner without recording secrets or personal content.

### Failed or interrupted restore

Do not expose the partially restored target to users. Preserve logs without secrets, stop the attempt, and either discard/recreate only the isolated target after explicit operator confirmation or restore again to a fresh empty target. Never delete the source backup or current production database during troubleshooting. If integrity is uncertain, select another verified backup and escalate to the incident owner.

## Backup failure runbook

1. Alert the operator and record failure time and safe error category.
2. Check available disk space, database availability, permissions, tool/server version compatibility, and protected credential-file access; do not copy secrets into diagnostics.
3. Do not overwrite the last known-good backup. Retry to a new filename after correcting the cause.
4. Verify the new archive with `pg_restore --list` and checksum.
5. If the backup gap exceeds the proposed RPO, escalate before a deployment or destructive migration.

## Database corruption or accidental deletion

1. Stop writes if safe and authorized; avoid restarting with automated repair assumptions.
2. Preserve the current volume and available evidence. Do not run destructive repair or `docker compose down -v`.
3. Establish incident scope and the last known-good verified backup.
4. Restore to an isolated new target using the restore procedure. Compare recovery point and application compatibility.
5. Cut over only with an approved operator decision. Preserve the original target for investigation until disposition is approved.

## Development Compose notes

`compose.yml` currently runs PostgreSQL 17 with a named volume. `docker compose stop` preserves data; removing the volume destroys it. Local volume persistence is not backup protection. This file is a development arrangement and is not asserted as production deployment architecture.
