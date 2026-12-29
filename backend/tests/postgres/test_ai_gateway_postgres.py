from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from fastapi import HTTPException
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import IntegrityError

from backend.app.models.ai_gateway import (
    AiApiKey,
    AiEntitlementEvent,
    AiUsageReservation,
    AiUserEntitlement,
)
from backend.app.models.user import User
from backend.app.services.ai_gateway import (
    create_user_api_key,
    extend_student_entitlement,
    grant_student_entitlement,
    reserve_ai_request,
    revoke_student_entitlement,
    user_usage_summary,
)
from backend.tests.postgres.conftest import _new_schema_name, _test_engine_for_schema
from backend.tests.postgres.safety import validate_live_postgres_identity

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("plan", ["personal", "student"])
def test_concurrent_quota_reservations_have_one_postgres_winner(pg_session_factory, monkeypatch, plan):
    import backend.app.services.ai_gateway as gateway

    monkeypatch.setattr(gateway.settings, f"{plan}_requests_per_minute", 20)
    monkeypatch.setattr(gateway.settings, f"{plan}_daily_request_limit", 1)
    monkeypatch.setattr(gateway.settings, f"{plan}_monthly_request_limit", 10)
    monkeypatch.setattr(gateway.settings, f"{plan}_concurrent_request_limit", 10)
    with pg_session_factory() as db:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-only-hash")
        db.add(user)
        db.flush()
        user_id = user.id
        entitlement = AiUserEntitlement(user_id=user_id)
        if plan == "student":
            entitlement.plan = "student"
            entitlement.expires_at = datetime.now(timezone.utc) + timedelta(days=1)
        db.add(entitlement)
        db.commit()

    barrier = Barrier(2)

    def attempt(index: int) -> bool:
        db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            reserve_ai_request(db, user_id, str(uuid4()))
            return True
        except HTTPException as error:
            assert error.status_code == 429
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert sum(results) == 1
    with pg_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AiUsageReservation).where(
            AiUsageReservation.user_id == user_id,
        )) == 1


def test_concurrent_first_key_creation_is_serialized_per_postgres_user(pg_session_factory):
    with pg_session_factory() as db:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-only-hash")
        db.add(user)
        db.commit()
        user_id = user.id

    barrier = Barrier(2)

    def issue_one(_index: int) -> bool:
        db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            create_user_api_key(db, user_id)
            return True
        except HTTPException as error:
            assert error.status_code == 409
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(issue_one, range(2)))
    assert sum(results) == 1
    with pg_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AiApiKey).where(
            AiApiKey.user_id == user_id,
            AiApiKey.revoked_at.is_(None),
        )) == 1


def _seed_user(db) -> int:
    user = User(email=f"{uuid4()}@example.com", password_hash="test-only-hash")
    db.add(user)
    db.commit()
    return user.id


def test_student_entitlement_db_constraints_and_actor_fk_restrict(pg_db):
    operator_id = _seed_user(pg_db)
    target_id = _seed_user(pg_db)

    for invalid_plan in ("free", "developer", "researcher", "teams", "enterprise"):
        pg_db.add(AiUserEntitlement(user_id=target_id, plan=invalid_plan))
        with pytest.raises(IntegrityError):
            pg_db.commit()
        pg_db.rollback()

    pg_db.add(AiUserEntitlement(user_id=target_id, plan="personal", status="suspended"))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()

    pg_db.add(AiUserEntitlement(user_id=target_id, plan="student", status="active", expires_at=None))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()

    pg_db.add(AiUserEntitlement(
        user_id=target_id,
        plan="student",
        status="active",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    ))
    pg_db.commit()

    pg_db.add(AiEntitlementEvent(
        user_id=target_id,
        actor_user_id=operator_id,
        action="student_deleted",
        previous_plan="personal",
        new_plan="student",
        previous_status="active",
        new_status="active",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        reason="Invalid action test",
    ))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()

    pg_db.add(AiEntitlementEvent(
        user_id=target_id,
        actor_user_id=operator_id,
        action="student_granted",
        previous_plan="personal",
        new_plan="student",
        previous_status="active",
        new_status="active",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        reason="   ",
    ))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()

    pg_db.add(AiEntitlementEvent(
        user_id=target_id,
        actor_user_id=operator_id,
        action="student_granted",
        previous_plan="personal",
        new_plan="student",
        previous_status="active",
        new_status="active",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        reason="Valid operator grant",
    ))
    pg_db.commit()

    # ON DELETE RESTRICT must preserve audit accountability when deleting an actor user.
    with pytest.raises(IntegrityError):
        pg_db.execute(delete(User).where(User.id == operator_id))
        pg_db.commit()
    pg_db.rollback()


def test_student_entitlement_lifecycle_and_expiry_on_postgres(pg_session_factory):
    with pg_session_factory() as db:
        operator_id = _seed_user(db)
        target_id = _seed_user(db)
        other_id = _seed_user(db)

        first_expiry = datetime.now(timezone.utc) + timedelta(days=5)
        granted = grant_student_entitlement(
            db, user_id=target_id, actor_user_id=operator_id,
            expires_at=first_expiry, reason="Pilot Student grant",
        )
        assert granted.plan == "student" and granted.status == "active"

        # Other accounts remain strictly Personal.
        assert user_usage_summary(db, other_id)["plan"] == "personal"

        extended = extend_student_entitlement(
            db, user_id=target_id, actor_user_id=operator_id,
            expires_at=first_expiry + timedelta(days=10), reason="Term extended",
        )
        assert extended.status == "active"

        revoked = revoke_student_entitlement(
            db, user_id=target_id, actor_user_id=operator_id, reason="Access ended",
        )
        assert revoked.status == "revoked"
        summary_revoked = user_usage_summary(db, target_id)
        assert summary_revoked["plan"] == "personal"
        assert summary_revoked["subscription_status"] == "revoked"

        reactivated = grant_student_entitlement(
            db, user_id=target_id, actor_user_id=operator_id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=3), reason="Reactivated",
        )
        assert reactivated.plan == "student" and reactivated.status == "active"

        # Force expiry directly and verify automatic fallback + system audit row.
        row = db.get(AiUserEntitlement, target_id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

        summary_expired = user_usage_summary(db, target_id)
        assert summary_expired["plan"] == "personal"
        assert summary_expired["subscription_status"] == "expired"

        events = db.scalars(
            select(AiEntitlementEvent)
            .where(AiEntitlementEvent.user_id == target_id)
            .order_by(AiEntitlementEvent.id)
        ).all()
        assert [event.action for event in events] == [
            "student_granted",
            "student_extended",
            "student_revoked",
            "student_reactivated",
            "student_expired",
        ]
        assert all(event.actor_user_id == operator_id for event in events[:-1])
        assert events[-1].actor_user_id is None


def test_concurrent_student_grant_revoke_and_expiry_reserve_on_postgres(pg_session_factory, monkeypatch):
    import backend.app.services.ai_gateway as gateway

    monkeypatch.setattr(gateway.settings, "personal_requests_per_minute", 20)
    monkeypatch.setattr(gateway.settings, "personal_daily_request_limit", 1)
    monkeypatch.setattr(gateway.settings, "personal_monthly_request_limit", 10)
    monkeypatch.setattr(gateway.settings, "personal_concurrent_request_limit", 5)
    monkeypatch.setattr(gateway.settings, "student_daily_request_limit", 5)

    with pg_session_factory() as db:
        operator_id = _seed_user(db)
        target_id = _seed_user(db)

    expiry = datetime.now(timezone.utc) + timedelta(days=5)
    grant_barrier = Barrier(2)

    def race_grant(_index: int) -> bool:
        db = pg_session_factory()
        try:
            grant_barrier.wait(timeout=5)
            grant_student_entitlement(
                db, user_id=target_id, actor_user_id=operator_id,
                expires_at=expiry, reason="Concurrent grant race",
            )
            return True
        except HTTPException as error:
            assert error.status_code == 409
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(race_grant, range(2))) == 1

    revoke_barrier = Barrier(2)

    def race_revoke(_index: int) -> bool:
        db = pg_session_factory()
        try:
            revoke_barrier.wait(timeout=5)
            revoke_student_entitlement(
                db, user_id=target_id, actor_user_id=operator_id,
                reason="Concurrent revoke race",
            )
            return True
        except HTTPException as error:
            assert error.status_code == 409
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(race_revoke, range(2))) == 1

    with pg_session_factory() as db:
        grant_student_entitlement(
            db, user_id=target_id, actor_user_id=operator_id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1), reason="Setup expiry race",
        )
        row = db.get(AiUserEntitlement, target_id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    reserve_barrier = Barrier(2)

    def race_reserve_after_expiry(_index: int) -> bool:
        db = pg_session_factory()
        try:
            reserve_barrier.wait(timeout=5)
            reserve_ai_request(db, target_id, str(uuid4()))
            return True
        except HTTPException as error:
            assert error.status_code == 429
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        # Personal daily limit is 1; expired Student must not get Student's limit of 5.
        assert sum(pool.map(race_reserve_after_expiry, range(2))) == 1

    with pg_session_factory() as db:
        actions = db.scalars(
            select(AiEntitlementEvent.action)
            .where(AiEntitlementEvent.user_id == target_id)
            .order_by(AiEntitlementEvent.id)
        ).all()
        assert actions.count("student_granted") == 1
        assert actions.count("student_revoked") == 1
        assert actions.count("student_expired") == 1


def test_migration_41a6c9e2bd70_backfills_free_to_personal_and_blocks_unsafe_downgrade(pg_test_target):
    migration_path = (
        Path(__file__).resolve().parents[3]
        / "migrations"
        / "versions"
        / "41a6c9e2bd70_add_operator_managed_ai_entitlements.py"
    )
    spec = spec_from_file_location("migration_41a6c9e2bd70", migration_path)
    assert spec is not None and spec.loader is not None
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    schema_name = _new_schema_name()
    bootstrap = create_engine(pg_test_target.url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    engine = None
    schema_created = False
    try:
        with bootstrap.connect() as conn:
            validate_live_postgres_identity(
                conn.scalar(text("SELECT current_database()")),
                conn.scalar(text("SHOW server_version")),
                conn.scalar(text("SELECT inet_server_port()")),
                pg_test_target.database_name,
            )
        with bootstrap.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))
        schema_created = True
        engine = _test_engine_for_schema(pg_test_target, schema_name)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id SERIAL PRIMARY KEY)"))
            conn.execute(text(
                """
                CREATE TABLE ai_user_entitlements (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    plan VARCHAR(16) NOT NULL DEFAULT 'free',
                    requests_per_minute INTEGER NOT NULL DEFAULT 5,
                    daily_request_limit INTEGER NOT NULL DEFAULT 100,
                    monthly_request_limit INTEGER NOT NULL DEFAULT 2000,
                    concurrent_request_limit INTEGER NOT NULL DEFAULT 2,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    CONSTRAINT ck_ai_user_entitlements_supported_plan CHECK (plan = 'free')
                )
                """
            ))
            legacy_user_id = conn.scalar(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
            conn.execute(
                text("INSERT INTO ai_user_entitlements (user_id, plan) VALUES (:uid, 'free')"),
                {"uid": legacy_user_id},
            )

            original_op = migration.op
            migration.op = Operations(MigrationContext.configure(conn))
            try:
                migration.upgrade()
            finally:
                migration.op = original_op

            upgraded = conn.execute(
                text("SELECT plan, status, expires_at FROM ai_user_entitlements WHERE user_id = :uid"),
                {"uid": legacy_user_id},
            ).one()
            assert tuple(upgraded) == ("personal", "active", None)

            # Insert a Student row and verify downgrade refuses to drop Student state.
            student_user_id = conn.scalar(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
            conn.execute(
                text(
                    "INSERT INTO ai_user_entitlements (user_id, plan, status, expires_at) "
                    "VALUES (:uid, 'student', 'active', now() + interval '7 days')"
                ),
                {"uid": student_user_id},
            )
            migration.op = Operations(MigrationContext.configure(conn))
            try:
                with pytest.raises(RuntimeError, match="Cannot downgrade AI entitlement lifecycle"):
                    migration.downgrade()
            finally:
                migration.op = original_op

            # Also verify audit-event-only guard after removing Student row.
            conn.execute(text("DELETE FROM ai_user_entitlements WHERE user_id = :uid"), {"uid": student_user_id})
            conn.execute(
                text(
                    "INSERT INTO ai_entitlement_events "
                    "(user_id, actor_user_id, action, previous_plan, new_plan, previous_status, new_status, reason) "
                    "VALUES (:uid, NULL, 'student_expired', 'student', 'student', 'active', 'expired', 'Audit retained')"
                ),
                {"uid": legacy_user_id},
            )
            migration.op = Operations(MigrationContext.configure(conn))
            try:
                with pytest.raises(RuntimeError, match="Cannot downgrade AI entitlement lifecycle"):
                    migration.downgrade()
            finally:
                migration.op = original_op

            # Once Student state and audit events are removed, clean downgrade restores legacy 'free'.
            conn.execute(text("DELETE FROM ai_entitlement_events"))
            migration.op = Operations(MigrationContext.configure(conn))
            try:
                migration.downgrade()
            finally:
                migration.op = original_op

            downgraded_plan = conn.scalar(
                text("SELECT plan FROM ai_user_entitlements WHERE user_id = :uid"),
                {"uid": legacy_user_id},
            )
            assert downgraded_plan == "free"
    finally:
        try:
            if engine is not None:
                engine.dispose()
        finally:
            try:
                if schema_created:
                    with bootstrap.begin() as conn:
                        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
            finally:
                bootstrap.dispose()
