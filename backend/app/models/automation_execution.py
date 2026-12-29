from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base

JsonDocument = JSON().with_variant(JSONB(), "postgresql")


class AutomationExecution(Base):
    __tablename__ = "automation_executions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["automation_id", "user_id"],
            ["automations.id", "automations.user_id"],
            name="fk_automation_executions_automation_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["retry_of_execution_id", "user_id", "automation_id"],
            ["automation_executions.id", "automation_executions.user_id", "automation_executions.automation_id"],
            name="fk_automation_executions_retry_of", ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'retrying', 'succeeded', 'failed', 'cancelled')",
            name="ck_automation_executions_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_automation_executions_attempt_nonnegative"),
        CheckConstraint(
            "attempt_count <= max_attempts",
            name="ck_automation_executions_attempt_count_bound",
        ),
        CheckConstraint("run_sequence >= 1", name="ck_automation_executions_run_sequence_positive"),
        CheckConstraint(
            "max_attempts BETWEEN 1 AND 10", name="ck_automation_executions_max_attempts_range"
        ),
        CheckConstraint(
            "(status = 'running' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL) "
            "OR (status <> 'running' AND lease_owner IS NULL AND lease_expires_at IS NULL)",
            name="ck_automation_executions_lease_state",
        ),
        UniqueConstraint(
            "user_id", "automation_id", "idempotency_key",
            name="uq_automation_executions_user_automation_idempotency",
        ),
        UniqueConstraint(
            "id", "user_id", "automation_id", name="uq_automation_executions_id_user_automation"
        ),
        UniqueConstraint(
            "automation_id", "run_sequence", name="uq_automation_executions_automation_run_sequence"
        ),
        UniqueConstraint(
            "retry_of_execution_id", name="uq_automation_executions_retry_child"
        ),
        Index(
            "ix_automation_executions_claim",
            "available_at", "created_at", "id",
            postgresql_where=text("status IN ('queued', 'retrying')"),
            sqlite_where=text("status IN ('queued', 'retrying')"),
        ),
        Index(
            "ix_automation_executions_stale_lease",
            "lease_expires_at",
            postgresql_where=text("status = 'running'"),
            sqlite_where=text("status = 'running'"),
        ),
        Index("ix_automation_executions_history", "user_id", "automation_id", desc("created_at")),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", name="fk_automation_executions_user_id_users", ondelete="RESTRICT"), nullable=False
    )
    automation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(30), nullable=False)
    definition_version: Mapped[int] = mapped_column(Integer, nullable=False)
    run_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    lease_owner: Mapped[str | None] = mapped_column(String(100))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    action_snapshot: Mapped[dict] = mapped_column(JsonDocument, nullable=False)
    automation_name_snapshot: Mapped[str | None] = mapped_column(String(120))
    error_category: Mapped[str | None] = mapped_column(String(64))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    retry_of_execution_id: Mapped[int | None] = mapped_column(BigInteger)

    automation = relationship("Automation", back_populates="executions")
    attempts = relationship("AutomationExecutionAttempt", back_populates="execution", cascade="all, delete-orphan")
    retry_of = relationship("AutomationExecution", remote_side="AutomationExecution.id", foreign_keys=[retry_of_execution_id])


class AutomationExecutionAttempt(Base):
    __tablename__ = "automation_execution_attempts"
    __table_args__ = (
        CheckConstraint("attempt_number >= 1", name="ck_automation_execution_attempt_number_positive"),
        CheckConstraint(
            "status IN ('running', 'succeeded', 'retrying', 'failed', 'abandoned')",
            name="ck_automation_execution_attempt_status",
        ),
        UniqueConstraint("execution_id", "attempt_number", name="uq_automation_execution_attempt_number"),
        Index("ix_automation_execution_attempts_lease", "status", "lease_expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    execution_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("automation_executions.id", name="fk_automation_attempts_execution", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(64))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    result_summary: Mapped[dict | None] = mapped_column(JsonDocument)

    execution = relationship("AutomationExecution", back_populates="attempts")
