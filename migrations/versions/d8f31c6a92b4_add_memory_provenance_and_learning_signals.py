"""add structured memory provenance and durable learning signals

Revision ID: d8f31c6a92b4
Revises: 9a6d2f31bc40
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8f31c6a92b4"
down_revision: Union[str, Sequence[str], None] = "9a6d2f31bc40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_activity_events_action", "activity_events", type_="check")
    op.create_check_constraint(
        "ck_activity_events_action",
        "activity_events",
        "action IN ('created', 'updated', 'archived', 'restored', 'deleted', 'completed', 'consolidated')",
    )
    op.add_column("memories", sa.Column("memory_kind", sa.String(24), server_default="semantic", nullable=False))
    op.add_column("memories", sa.Column("source_type", sa.String(24), server_default="explicit", nullable=False))
    op.add_column("memories", sa.Column("source_ref", sa.String(128), nullable=True))
    op.add_column("memories", sa.Column("confidence", sa.Float(), server_default="1", nullable=False))
    op.add_column("memories", sa.Column("importance", sa.Float(), server_default="0.5", nullable=False))
    op.add_column("memories", sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memories", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_check_constraint("ck_memories_kind", "memories", "memory_kind IN ('episodic', 'semantic', 'preference', 'procedural')")
    op.create_check_constraint("ck_memories_source_type", "memories", "source_type IN ('explicit', 'task_outcome', 'automation_outcome', 'user_correction', 'imported')")
    op.create_check_constraint("ck_memories_confidence", "memories", "confidence BETWEEN 0 AND 1")
    op.create_check_constraint("ck_memories_importance", "memories", "importance BETWEEN 0 AND 1")
    op.create_index("ix_memories_user_kind_archived", "memories", ["user_id", "memory_kind", "is_archived"])
    op.create_unique_constraint("uq_memories_user_id", "memories", ["user_id", "id"])
    op.create_table(
        "learning_signals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("signal_type", sa.String(32), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("source_ref", sa.String(128), nullable=False),
        sa.Column("signal_key", sa.String(120), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("weight", sa.Float(), server_default="1", nullable=False),
        sa.Column("explicit", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("signal_type IN ('task_outcome', 'automation_outcome', 'feedback', 'correction')", name="ck_learning_signals_type"),
        sa.CheckConstraint("outcome IN ('positive', 'negative', 'neutral')", name="ck_learning_signals_outcome"),
        sa.CheckConstraint("weight BETWEEN 0 AND 1", name="ck_learning_signals_weight"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_type", "source_ref", "signal_type", name="uq_learning_signal_source"),
    )
    op.create_index("ix_learning_signals_user_captured", "learning_signals", ["user_id", "captured_at"])
    op.create_index("ix_learning_signals_user_key", "learning_signals", ["user_id", "signal_key"])

    op.create_table(
        "memory_consolidations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("target_memory_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id", "target_memory_id"], ["memories.user_id", "memories.id"], ondelete="CASCADE", name="fk_memory_consolidation_target_owner"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_memory_consolidation_user_id"),
    )
    op.create_index("ix_memory_consolidations_user_created", "memory_consolidations", ["user_id", "created_at"])
    op.create_table(
        "memory_consolidation_sources",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("consolidation_id", sa.Integer(), nullable=False),
        sa.Column("memory_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "consolidation_id"], ["memory_consolidations.user_id", "memory_consolidations.id"], ondelete="CASCADE", name="fk_memory_consolidation_source_lineage_owner"),
        sa.ForeignKeyConstraint(["user_id", "memory_id"], ["memories.user_id", "memories.id"], ondelete="CASCADE", name="fk_memory_consolidation_source_memory_owner"),
        sa.PrimaryKeyConstraint("user_id", "consolidation_id", "memory_id"),
    )
    op.create_index("ix_memory_consolidation_sources_user_memory", "memory_consolidation_sources", ["user_id", "memory_id"])

    op.create_table(
        "evaluation_datasets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("task_type", sa.String(24), server_default="retrieval", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("cases", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("task_type IN ('retrieval')", name="ck_evaluation_dataset_task_type"),
        sa.CheckConstraint("version > 0", name="ck_evaluation_dataset_version_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_evaluation_dataset_user_id"),
    )
    op.create_index("ix_evaluation_datasets_user_updated", "evaluation_datasets", ["user_id", "updated_at"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("dataset_version", sa.Integer(), nullable=False),
        sa.Column("baseline_version", sa.String(80), nullable=False),
        sa.Column("candidate_version", sa.String(80), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), server_default="completed", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('completed', 'failed')", name="ck_evaluation_run_status"),
        sa.ForeignKeyConstraint(["user_id", "dataset_id"], ["evaluation_datasets.user_id", "evaluation_datasets.id"], ondelete="CASCADE", name="fk_evaluation_run_dataset_owner"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_evaluation_run_user_id"),
    )
    op.create_index("ix_evaluation_runs_user_created", "evaluation_runs", ["user_id", "created_at"])
    op.create_index("ix_evaluation_runs_dataset_created", "evaluation_runs", ["dataset_id", "created_at"])

    op.create_table(
        "improvement_proposals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("evaluation_run_id", sa.Integer(), nullable=True),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("baseline_version", sa.String(80), nullable=False),
        sa.Column("candidate_version", sa.String(80), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("proposed_change", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), server_default="proposed", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("target_type IN ('retrieval_strategy', 'context_assembly', 'workflow', 'tool_selection', 'planning')", name="ck_improvement_proposal_target"),
        sa.CheckConstraint("status IN ('proposed', 'approved', 'rejected', 'withdrawn')", name="ck_improvement_proposal_status"),
        sa.CheckConstraint("version > 0", name="ck_improvement_proposal_version_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id", "evaluation_run_id"], ["evaluation_runs.user_id", "evaluation_runs.id"], ondelete="CASCADE", name="fk_improvement_proposal_evaluation_owner"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_improvement_proposal_user_id"),
        sa.UniqueConstraint("user_id", "target_type", "version", name="uq_improvement_proposal_user_target_version"),
    )
    op.create_index("ix_improvement_proposals_user_status", "improvement_proposals", ["user_id", "status", "created_at"])

    op.create_table(
        "improvement_proposal_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("proposal_id", sa.Integer(), nullable=False),
        sa.Column("strategy_version_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("actor_type", sa.String(16), server_default="user", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("event_type IN ('created', 'approved', 'rejected', 'withdrawn', 'adopted', 'rolled_back')", name="ck_improvement_proposal_event_type"),
        sa.ForeignKeyConstraint(["user_id", "proposal_id"], ["improvement_proposals.user_id", "improvement_proposals.id"], ondelete="CASCADE", name="fk_improvement_proposal_event_owner"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_improvement_proposal_events_user_proposal", "improvement_proposal_events", ["user_id", "proposal_id", "created_at"])

    op.create_table(
        "retrieval_strategy_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("weights", sa.JSON(), nullable=False),
        sa.Column("source_proposal_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id", "source_proposal_id"], ["improvement_proposals.user_id", "improvement_proposals.id"], ondelete="RESTRICT", name="fk_retrieval_strategy_proposal_owner"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_retrieval_strategy_user_id"),
        sa.UniqueConstraint("user_id", "version", name="uq_retrieval_strategy_user_version"),
    )
    op.create_index("ix_retrieval_strategy_user_created", "retrieval_strategy_versions", ["user_id", "created_at"])
    op.create_foreign_key(
        "fk_improvement_proposal_event_strategy_owner",
        "improvement_proposal_events",
        "retrieval_strategy_versions",
        ["user_id", "strategy_version_id"],
        ["user_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_table(
        "user_retrieval_strategies",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("strategy_version_id", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id", "strategy_version_id"], ["retrieval_strategy_versions.user_id", "retrieval_strategy_versions.id"], ondelete="RESTRICT", name="fk_user_retrieval_strategy_owner"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_index("ix_improvement_proposal_events_user_proposal", table_name="improvement_proposal_events")
    op.drop_table("improvement_proposal_events")
    op.drop_table("user_retrieval_strategies")
    op.drop_index("ix_retrieval_strategy_user_created", table_name="retrieval_strategy_versions")
    op.drop_table("retrieval_strategy_versions")
    op.drop_index("ix_memory_consolidation_sources_user_memory", table_name="memory_consolidation_sources")
    op.drop_table("memory_consolidation_sources")
    op.drop_index("ix_memory_consolidations_user_created", table_name="memory_consolidations")
    op.drop_table("memory_consolidations")
    op.drop_constraint("ck_activity_events_action", "activity_events", type_="check")
    op.create_check_constraint(
        "ck_activity_events_action",
        "activity_events",
        "action IN ('created', 'updated', 'archived', 'restored', 'deleted', 'completed')",
    )
    op.drop_index("ix_improvement_proposals_user_status", table_name="improvement_proposals")
    op.drop_table("improvement_proposals")
    op.drop_index("ix_evaluation_runs_dataset_created", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_user_created", table_name="evaluation_runs")
    op.drop_table("evaluation_runs")
    op.drop_index("ix_evaluation_datasets_user_updated", table_name="evaluation_datasets")
    op.drop_table("evaluation_datasets")
    op.drop_index("ix_learning_signals_user_key", table_name="learning_signals")
    op.drop_index("ix_learning_signals_user_captured", table_name="learning_signals")
    op.drop_table("learning_signals")
    op.drop_index("ix_memories_user_kind_archived", table_name="memories")
    op.drop_constraint("uq_memories_user_id", "memories", type_="unique")
    for name in ("ck_memories_importance", "ck_memories_confidence", "ck_memories_source_type", "ck_memories_kind"):
        op.drop_constraint(name, "memories", type_="check")
    for name in ("updated_at", "retention_until", "importance", "confidence", "source_ref", "source_type", "memory_kind"):
        op.drop_column("memories", name)
