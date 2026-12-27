from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from backend.app.models.automation_worker import AutomationWorkerInstance
from backend.app.services.automation_workers import _supported_action_predicate


def test_postgresql_worker_action_readiness_uses_jsonb_containment_and_share_lock():
    statement = (
        select(AutomationWorkerInstance)
        .where(_supported_action_predicate("record_activity", "postgresql"))
        .with_for_update(read=True)
    )

    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert " @> " in sql
    assert "LIKE" not in sql.upper()
    assert "FOR SHARE" in sql


def test_sqlite_worker_action_predicate_uses_json_each_not_string_matching():
    statement = select(AutomationWorkerInstance).where(
        _supported_action_predicate("record_activity", "sqlite")
    )

    sql = str(statement.compile(dialect=sqlite.dialect()))

    assert "json_each" in sql
    assert "LIKE" not in sql.upper()

    engine = create_engine("sqlite://")
    try:
        AutomationWorkerInstance.__table__.create(engine)
        with Session(engine) as db:
            now = datetime.now(timezone.utc)
            db.add(
                AutomationWorkerInstance(
                    worker_id=uuid4(),
                    state="ready",
                    started_at=now,
                    heartbeat_at=now,
                    supported_actions=["create_task", "record_activity"],
                    registry_version="test",
                    schema_revision="test",
                )
            )
            db.commit()
            assert db.scalar(statement) is not None
            unsupported = select(AutomationWorkerInstance).where(
                _supported_action_predicate("notify", "sqlite")
            )
            assert db.scalar(unsupported) is None
    finally:
        engine.dispose()
