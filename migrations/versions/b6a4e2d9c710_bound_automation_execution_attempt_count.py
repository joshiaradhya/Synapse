"""bound automation execution attempt count

Revision ID: b6a4e2d9c710
Revises: f3b7a1e9c420
"""
from typing import Sequence, Union

from alembic import op

revision: str = "b6a4e2d9c710"
down_revision: Union[str, Sequence[str], None] = "f3b7a1e9c420"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_automation_executions_attempt_count_bound",
        "automation_executions",
        "attempt_count <= max_attempts",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_automation_executions_attempt_count_bound",
        "automation_executions",
        type_="check",
    )
