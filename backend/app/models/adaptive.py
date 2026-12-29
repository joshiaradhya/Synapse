from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class EvaluationDataset(Base):
    __tablename__ = "evaluation_datasets"
    __table_args__ = (
        CheckConstraint("task_type IN ('retrieval')", name="ck_evaluation_dataset_task_type"),
        CheckConstraint("version > 0", name="ck_evaluation_dataset_version_positive"),
        UniqueConstraint("user_id", "id", name="uq_evaluation_dataset_user_id"),
        Index("ix_evaluation_datasets_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    task_type: Mapped[str] = mapped_column(String(24), default="retrieval", server_default="retrieval", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    cases: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        CheckConstraint("status IN ('completed', 'failed')", name="ck_evaluation_run_status"),
        ForeignKeyConstraint(["user_id", "dataset_id"], ["evaluation_datasets.user_id", "evaluation_datasets.id"], ondelete="CASCADE", name="fk_evaluation_run_dataset_owner"),
        UniqueConstraint("user_id", "id", name="uq_evaluation_run_user_id"),
        Index("ix_evaluation_runs_user_created", "user_id", "created_at"),
        Index("ix_evaluation_runs_dataset_created", "dataset_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_version: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_version: Mapped[str] = mapped_column(String(80), nullable=False)
    candidate_version: Mapped[str] = mapped_column(String(80), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="completed", server_default="completed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ImprovementProposal(Base):
    __tablename__ = "improvement_proposals"
    __table_args__ = (
        CheckConstraint("target_type IN ('retrieval_strategy', 'context_assembly', 'workflow', 'tool_selection', 'planning')", name="ck_improvement_proposal_target"),
        CheckConstraint("status IN ('proposed', 'approved', 'rejected', 'withdrawn')", name="ck_improvement_proposal_status"),
        CheckConstraint("version > 0", name="ck_improvement_proposal_version_positive"),
        ForeignKeyConstraint(["user_id", "evaluation_run_id"], ["evaluation_runs.user_id", "evaluation_runs.id"], ondelete="CASCADE", name="fk_improvement_proposal_evaluation_owner"),
        Index("ix_improvement_proposals_user_status", "user_id", "status", "created_at"),
        UniqueConstraint("user_id", "id", name="uq_improvement_proposal_user_id"),
        UniqueConstraint("user_id", "target_type", "version", name="uq_improvement_proposal_user_target_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    evaluation_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    baseline_version: Mapped[str] = mapped_column(String(80), nullable=False)
    candidate_version: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_change: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="proposed", server_default="proposed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ImprovementProposalEvent(Base):
    __tablename__ = "improvement_proposal_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('created', 'approved', 'rejected', 'withdrawn', 'adopted', 'rolled_back')", name="ck_improvement_proposal_event_type"),
        ForeignKeyConstraint(["user_id", "proposal_id"], ["improvement_proposals.user_id", "improvement_proposals.id"], ondelete="CASCADE", name="fk_improvement_proposal_event_owner"),
        ForeignKeyConstraint(["user_id", "strategy_version_id"], ["retrieval_strategy_versions.user_id", "retrieval_strategy_versions.id"], ondelete="RESTRICT", name="fk_improvement_proposal_event_strategy_owner"),
        Index("ix_improvement_proposal_events_user_proposal", "user_id", "proposal_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    proposal_id: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), default="user", server_default="user", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RetrievalStrategyVersion(Base):
    """Immutable, user-scoped retrieval weights that can be selected at runtime."""

    __tablename__ = "retrieval_strategy_versions"
    __table_args__ = (
        UniqueConstraint("user_id", "version", name="uq_retrieval_strategy_user_version"),
        UniqueConstraint("user_id", "id", name="uq_retrieval_strategy_user_id"),
        ForeignKeyConstraint(
            ["user_id", "source_proposal_id"],
            ["improvement_proposals.user_id", "improvement_proposals.id"],
            ondelete="RESTRICT",
            name="fk_retrieval_strategy_proposal_owner",
        ),
        Index("ix_retrieval_strategy_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    weights: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)
    source_proposal_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class UserRetrievalStrategy(Base):
    """Per-user pointer to the immutable strategy currently used by retrieval."""

    __tablename__ = "user_retrieval_strategies"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    strategy_version_id: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "strategy_version_id"],
            ["retrieval_strategy_versions.user_id", "retrieval_strategy_versions.id"],
            ondelete="RESTRICT",
            name="fk_user_retrieval_strategy_owner",
        ),
    )
