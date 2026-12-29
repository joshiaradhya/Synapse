"""Shared worker registry and enqueue-readiness queries."""

from uuid import UUID

from sqlalchemy import func, select, text, type_coerce, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.app.models.automation_worker import AutomationWorkerInstance

WORKER_REGISTRY_VERSION = "automation-actions-v1"
WORKER_SCHEMA_REVISION = "e4b2c9a71d53"
WORKER_ACTIONS = ("create_task", "record_activity")


def _supported_action_predicate(action_type: str, dialect_name: str):
    actions_column = AutomationWorkerInstance.supported_actions
    if dialect_name == "postgresql":
        # The mapped JSON type has a PostgreSQL JSONB variant, but its generic
        # comparator otherwise selects string LIKE semantics for contains().
        return type_coerce(actions_column, JSONB).contains([action_type])
    if dialect_name == "sqlite":
        # Keep SQLite tests semantically JSON-aware without falling back to LIKE.
        action_items = func.json_each(actions_column).table_valued("value").alias("action_item")
        return (
            select(1)
            .select_from(action_items)
            .where(action_items.c.value == action_type)
            .exists()
        )
    raise ValueError("Worker action containment is unsupported for this database dialect")


def register_starting_worker(db: Session, worker_id: UUID) -> None:
    db.execute(
        insert(AutomationWorkerInstance).values(
            worker_id=worker_id,
            state="starting",
            started_at=func.clock_timestamp(),
            heartbeat_at=func.clock_timestamp(),
            supported_actions=list(WORKER_ACTIONS),
            registry_version=WORKER_REGISTRY_VERSION,
            schema_revision=WORKER_SCHEMA_REVISION,
        ).on_conflict_do_update(
            index_elements=[AutomationWorkerInstance.worker_id],
            set_={"state": "starting", "heartbeat_at": func.clock_timestamp(), "draining_at": None},
        )
    )
    db.commit()


def update_worker_state(db: Session, worker_id: UUID, state: str) -> bool:
    if state not in {"starting", "ready", "draining"}:
        raise ValueError("Invalid worker state")
    result = db.execute(
        update(AutomationWorkerInstance)
        .where(AutomationWorkerInstance.worker_id == worker_id)
        .values(
            state=state,
            heartbeat_at=func.clock_timestamp(),
            draining_at=func.clock_timestamp() if state == "draining" else None,
        )
    )
    db.commit()
    return result.rowcount == 1


def heartbeat_worker(db: Session, worker_id: UUID) -> bool:
    result = db.execute(
        update(AutomationWorkerInstance)
        .where(
            AutomationWorkerInstance.worker_id == worker_id,
            AutomationWorkerInstance.state.in_(("starting", "ready")),
        )
        .values(heartbeat_at=func.clock_timestamp())
    )
    db.commit()
    return result.rowcount == 1


def verify_schema_revision(db: Session) -> bool:
    try:
        versions = db.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
    except Exception:
        db.rollback()
        return False
    return versions == [WORKER_SCHEMA_REVISION]


def lock_ready_worker(
    db: Session, action_type: str, *, stale_seconds: int = 60
) -> AutomationWorkerInstance | None:
    """Lock one fresh, compatible registry row before the Automation row."""
    dialect_name = db.get_bind().dialect.name
    cutoff = func.clock_timestamp() - text(
        "make_interval(secs => :worker_stale_seconds)"
    ).bindparams(worker_stale_seconds=stale_seconds)
    return db.scalar(
        select(AutomationWorkerInstance)
        .where(
            AutomationWorkerInstance.state == "ready",
            AutomationWorkerInstance.heartbeat_at > cutoff,
            AutomationWorkerInstance.registry_version == WORKER_REGISTRY_VERSION,
            AutomationWorkerInstance.schema_revision == WORKER_SCHEMA_REVISION,
            _supported_action_predicate(action_type, dialect_name),
        )
        .order_by(AutomationWorkerInstance.heartbeat_at.desc())
        .limit(1)
        .with_for_update(read=True)
    )
