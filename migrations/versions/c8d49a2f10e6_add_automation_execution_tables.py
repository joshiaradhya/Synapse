"""add durable automation execution tables

Revision ID: c8d49a2f10e6
Revises: a7c4e2f91b38
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c8d49a2f10e6"
down_revision: Union[str, Sequence[str], None] = "a7c4e2f91b38"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint("uq_automations_id_user_id", "automations", ["id", "user_id"])
    op.create_table(
        "automation_executions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("automation_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("trigger_type", sa.String(length=30), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(length=100), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("action_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("retry_of_execution_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint("status IN ('queued', 'running', 'retrying', 'succeeded', 'failed', 'cancelled')", name="ck_automation_executions_status"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_automation_executions_attempt_nonnegative"),
        sa.CheckConstraint("max_attempts >= 1", name="ck_automation_executions_max_attempts_positive"),
        sa.CheckConstraint("(status = 'running' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL) OR (status <> 'running' AND lease_owner IS NULL AND lease_expires_at IS NULL)", name="ck_automation_executions_lease_state"),
        sa.ForeignKeyConstraint(["automation_id", "user_id"], ["automations.id", "automations.user_id"], name="fk_automation_executions_automation_user", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["retry_of_execution_id", "user_id", "automation_id"], ["automation_executions.id", "automation_executions.user_id", "automation_executions.automation_id"], name="fk_automation_executions_retry_of", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_automation_executions_user_id_users", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "automation_id", "idempotency_key", name="uq_automation_executions_user_automation_idempotency"),
        sa.UniqueConstraint("id", "user_id", "automation_id", name="uq_automation_executions_id_user_automation"),
    )
    op.create_index("ix_automation_executions_claim", "automation_executions", ["available_at", "created_at", "id"], postgresql_where=sa.text("status IN ('queued', 'retrying')"))
    op.create_index("ix_automation_executions_stale_lease", "automation_executions", ["lease_expires_at"], postgresql_where=sa.text("status = 'running'"))
    op.create_index("ix_automation_executions_history", "automation_executions", ["user_id", "automation_id", sa.text("created_at DESC")])

    op.create_table(
        "automation_execution_attempts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("execution_id", sa.BigInteger(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(length=100), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("result_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint("attempt_number >= 1", name="ck_automation_execution_attempt_number_positive"),
        sa.CheckConstraint("status IN ('running', 'succeeded', 'retrying', 'failed', 'abandoned')", name="ck_automation_execution_attempt_status"),
        sa.ForeignKeyConstraint(["execution_id"], ["automation_executions.id"], name="fk_automation_attempts_execution", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("execution_id", "attempt_number", name="uq_automation_execution_attempt_number"),
    )
    op.create_index("ix_automation_execution_attempts_lease", "automation_execution_attempts", ["status", "lease_expires_at"])


def downgrade() -> None:
    op.drop_index("ix_automation_execution_attempts_lease", table_name="automation_execution_attempts")
    op.drop_table("automation_execution_attempts")
    op.drop_index("ix_automation_executions_history", table_name="automation_executions")
    op.drop_index("ix_automation_executions_stale_lease", table_name="automation_executions")
    op.drop_index("ix_automation_executions_claim", table_name="automation_executions")
    op.drop_table("automation_executions")
    op.drop_constraint("uq_automations_id_user_id", "automations", type_="unique")
