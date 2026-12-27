from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, JSON, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class AutomationWorkerInstance(Base):
    """Ephemeral process registration used for enqueue readiness and draining."""

    __tablename__ = "automation_worker_instances"
    __table_args__ = (
        CheckConstraint(
            "state IN ('starting', 'ready', 'draining')",
            name="ck_automation_worker_instances_state",
        ),
        Index("ix_automation_worker_instances_state_heartbeat", "state", "heartbeat_at"),
    )

    worker_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    draining_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    supported_actions: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
    registry_version: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False
    )
