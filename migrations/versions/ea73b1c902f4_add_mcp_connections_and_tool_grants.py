"""add user-scoped MCP connections and permission records

Revision ID: ea73b1c902f4
Revises: d8f31c6a92b4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ea73b1c902f4"
down_revision: Union[str, Sequence[str], None] = "d8f31c6a92b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mcp_connections",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("server_url", sa.String(length=2048), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'connected', 'disconnected', 'error')", name="ck_mcp_connections_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_mcp_connections_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_mcp_connections_id_user_id"),
        sa.UniqueConstraint("user_id", "server_url", name="uq_mcp_connections_user_server"),
    )
    op.create_index("ix_mcp_connections_user_status", "mcp_connections", ["user_id", "status"])
    op.create_table(
        "mcp_tool_grants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("policy", sa.String(length=12), server_default="deny", nullable=False),
        sa.Column("approval_required", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("policy IN ('allow', 'deny')", name="ck_mcp_tool_grants_policy"),
        sa.ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_grants_connection_owner", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "connection_id", "tool_name", name="uq_mcp_tool_grants_scope"),
    )
    op.create_index("ix_mcp_tool_grants_user_connection", "mcp_tool_grants", ["user_id", "connection_id"])
    op.create_table(
        "mcp_oauth_store_entries",
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("encrypted_value", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_mcp_oauth_store_expiry", "mcp_oauth_store_entries", ["expires_at"])
    op.create_table(
        "mcp_tool_approvals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("encrypted_arguments", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'expired', 'denied')", name="ck_mcp_tool_approvals_status"),
        sa.ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_approvals_connection_owner", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="uq_mcp_tool_approvals_id_user_id"),
    )
    op.create_index("ix_mcp_tool_approvals_user_status_expiry", "mcp_tool_approvals", ["user_id", "status", "expires_at"])
    op.create_table(
        "mcp_tool_executions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("approval_id", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_category", sa.String(length=40), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('completed', 'failed')", name="ck_mcp_tool_executions_status"),
        sa.ForeignKeyConstraint(
            ["approval_id", "user_id"], ["mcp_tool_approvals.id", "mcp_tool_approvals.user_id"],
            name="fk_mcp_tool_executions_approval_owner", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_executions_connection_owner", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("approval_id", name="uq_mcp_tool_executions_approval"),
    )
    op.create_index("ix_mcp_tool_executions_user_started", "mcp_tool_executions", ["user_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_mcp_tool_executions_user_started", table_name="mcp_tool_executions")
    op.drop_table("mcp_tool_executions")
    op.drop_index("ix_mcp_tool_approvals_user_status_expiry", table_name="mcp_tool_approvals")
    op.drop_table("mcp_tool_approvals")
    op.drop_index("ix_mcp_oauth_store_expiry", table_name="mcp_oauth_store_entries")
    op.drop_table("mcp_oauth_store_entries")
    op.drop_index("ix_mcp_tool_grants_user_connection", table_name="mcp_tool_grants")
    op.drop_table("mcp_tool_grants")
    op.drop_index("ix_mcp_connections_user_status", table_name="mcp_connections")
    op.drop_table("mcp_connections")
