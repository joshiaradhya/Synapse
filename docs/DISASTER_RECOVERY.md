# Synapse Disaster Recovery and Deployment Rollback

Status: provider-neutral runbook and provisional objectives. There is no configured production provider, backup automation, deployment automation, or tested production restore in this repository.

## Recovery objectives

RPO (recovery point objective) is the maximum tolerable data loss measured backward from an incident. RTO (recovery time objective) is the target elapsed time to restore service. Neither is a backup frequency by itself; both require tested infrastructure, staffing, access, and restore performance.

Proposed early-stage SaaS objectives for approval:

- **RPO: 24 hours** (at most one day of data loss).
- **RTO: 8 hours** (restore critical service within eight hours).

These are provisional targets only. They are not achieved or guaranteed by the current Compose volume, and no scheduled backup system is implemented. Deployment-specific approval and restore drills are required.

## Scheduled backup operation

Until automation is selected, an assigned operator should run the full logical backup procedure in `DATABASE_OPERATIONS.md` on the approved cadence. Verify each archive, protect/encrypt it, store a separate checksum, and record completion/failure without secret values. Production backup storage, encryption key ownership, retention, and alerts must be selected before launch. Provider-managed backups, if later available, supplement rather than replace independent restore verification.

## Failed migration runbook

1. Stop rollout progression; capture safe migration output and current application version.
2. Determine whether the migration transaction rolled back. Inspect `alembic current`, `alembic history`, and database schema read-only before retrying.
3. Do not blindly rerun or downgrade. Consult the migration author and assess partial/non-transactional DDL effects.
4. If the DB remains compatible, correct the migration with a forward fix and test it against a restored copy.
5. Restore from a verified pre-migration backup only when the incident owner accepts the resulting data-loss window and the target is isolated.
6. Re-run integrity, schema, readiness, and application smoke checks before resuming rollout.

## Failed deployment and application rollback

1. Identify the last known-good backend and frontend artifact/version and the failing release. Preserve logs with request IDs; exclude secrets and request bodies.
2. Pause rollout and assess database migration state and compatibility. Application artifacts may be rolled back only if they can operate against the current schema.
3. Prefer expand/contract migrations: add backward-compatible schema first, deploy code, then remove obsolete schema in a later release after all old code is gone.
4. If a migration is backward-compatible, roll back backend and frontend to matched known-good versions using the selected host's deployment controls. No such controls are currently configured here.
5. If a migration is not backward-compatible, do not simply roll back application code. Use a forward-fix or restore/cutover plan approved by the incident owner. Database restore may discard writes made after the backup.
6. Confirm JWT signing and database secrets remain compatible. M1-A warns that JWT key changes invalidate existing sessions; do not rotate secrets during rollback unless separately planned.
7. Check `/health/live`, `/health/ready`, authentication, and representative user-scoped reads/writes. Watch error rates and request IDs. Keep the previous DB/backup protected until recovery is verified.

## Full restoration runbook

1. Declare incident lead, impact, target, data-loss tolerance, and authorization for any cutover or replacement.
2. Select the most recent verified backup meeting the approved RPO. Verify checksum and archive listing.
3. Create an isolated empty target and restore using `DATABASE_OPERATIONS.md`; avoid replacing the current target.
4. Verify roles/ownership, tables, indexes/constraints, migration state, and application connectivity. Run `alembic current` and `alembic check` against the restored target.
5. Run live/ready health, login/session, and basic product workflows on a private instance.
6. Compare recovery point and integrity; obtain operator approval before cutover. Keep source data unchanged until approved cleanup.
7. Monitor errors and record timeline, result, actual RPO/RTO, and follow-up actions.

## Recovery verification checklist

- [ ] Backup identity and checksum verified.
- [ ] Restore completed with exit code zero and no ignored errors.
- [ ] Expected tables and Alembic revision verified.
- [ ] Database readiness is successful.
- [ ] Authentication and representative user-scoped workflows work.
- [ ] Data isolation and recent expected records are checked using approved non-sensitive test queries.
- [ ] Measured RPO/RTO recorded and compared with approved objectives.
- [ ] Incident owner approved cutover; original target/backup retained per policy.

## Migration safety and rollback principles

Before migration, review the full Alembic diff and migration code, test against a recent restored copy, estimate locks/duration, and create/verify a pre-migration backup. Inspect pending revisions with `alembic history`, `alembic heads`, and `alembic current`; apply with `alembic upgrade head`; verify with `alembic current` and `alembic check`.

Alembic downgrade is safe only when the downgrade is explicitly reviewed, tested, data-preserving for the current state, and compatible with all deployed application versions. Destructive column/table downgrades can lose user data. Prefer forward-fix migrations when a migration has run in a shared/production database, when data transformation occurred, when downgrade drops data, or when multiple application versions may be running.

Database schema and application versions must be coordinated. A database backup does not make old code schema-compatible; an app rollback does not reverse the schema. Restore/cutover can lose writes after the backup. Use expand/contract and explicit compatibility windows.

## Operational limitations

No provider, scheduler, CI/CD system, backup uploader, encryption product, or alerting service is selected or configured. This documentation does not claim an operational recovery capability until a deployment owner implements and rehearses these steps against a disposable/non-production environment.
