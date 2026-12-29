"""Add execution history snapshot and linear retry constraint.

Revision ID: c42e81d9a735
Revises: b6a4e2d9c710
Create Date: 2026-12-26
"""

from alembic import op
import sqlalchemy as sa

revision = "c42e81d9a735"
down_revision = "b6a4e2d9c710"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicate_parent = bind.execute(
        sa.text(
            "SELECT retry_of_execution_id FROM automation_executions "
            "WHERE retry_of_execution_id IS NOT NULL "
            "GROUP BY retry_of_execution_id HAVING count(*) > 1 LIMIT 1"
        )
    ).first()
    if duplicate_parent is not None:
        raise RuntimeError(
            "Cannot enforce linear automation retry lineage: duplicate retry children exist"
        )

    op.add_column(
        "automation_executions",
        sa.Column("automation_name_snapshot", sa.String(length=120), nullable=True),
    )
    op.create_unique_constraint(
        "uq_automation_executions_retry_child",
        "automation_executions",
        ["retry_of_execution_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_automation_executions_retry_child",
        "automation_executions",
        type_="unique",
    )
    op.drop_column("automation_executions", "automation_name_snapshot")
