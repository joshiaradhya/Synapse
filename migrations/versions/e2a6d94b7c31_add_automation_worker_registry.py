"""add automation worker readiness registry

Revision ID: e2a6d94b7c31
Revises: d4e7b91c62a0
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "e2a6d94b7c31"
down_revision: Union[str, Sequence[str], None] = "d4e7b91c62a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "automation_worker_instances",
        sa.Column("worker_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("draining_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("supported_actions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("registry_version", sa.String(length=64), nullable=False),
        sa.Column("schema_revision", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("state IN ('starting', 'ready', 'draining')", name="ck_automation_worker_instances_state"),
        sa.PrimaryKeyConstraint("worker_id"),
    )
    op.create_index(
        "ix_automation_worker_instances_state_heartbeat",
        "automation_worker_instances",
        ["state", "heartbeat_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_automation_worker_instances_state_heartbeat", table_name="automation_worker_instances")
    op.drop_table("automation_worker_instances")
