"""record MCP approval execution start for safe stale reconciliation

Revision ID: c6f2a8d14b70
Revises: 0a9d3c7f21be
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c6f2a8d14b70"
down_revision: Union[str, Sequence[str], None] = "0a9d3c7f21be"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mcp_tool_approvals", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    # Legacy running rows have no trustworthy start timestamp. Start their
    # reconciliation grace at migration time instead of guessing an earlier
    # action start and risking reconciliation while an old request is active.
    op.execute(
        "UPDATE mcp_tool_approvals SET started_at = now() "
        "WHERE status = 'running' AND started_at IS NULL"
    )


def downgrade() -> None:
    op.drop_column("mcp_tool_approvals", "started_at")
