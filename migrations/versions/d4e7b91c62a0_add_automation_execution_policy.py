"""add automation execution policy and definition version

Revision ID: d4e7b91c62a0
Revises: c8d49a2f10e6
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d4e7b91c62a0"
down_revision: Union[str, Sequence[str], None] = "c8d49a2f10e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "automations",
        sa.Column("definition_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_check_constraint(
        "ck_automations_definition_version_positive",
        "automations",
        "definition_version >= 1",
    )
    op.drop_constraint(
        "ck_automation_executions_max_attempts_positive",
        "automation_executions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_automation_executions_max_attempts_range",
        "automation_executions",
        "max_attempts BETWEEN 1 AND 10",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_automation_executions_max_attempts_range",
        "automation_executions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_automation_executions_max_attempts_positive",
        "automation_executions",
        "max_attempts >= 1",
    )
    op.drop_constraint(
        "ck_automations_definition_version_positive", "automations", type_="check"
    )
    op.drop_column("automations", "definition_version")
