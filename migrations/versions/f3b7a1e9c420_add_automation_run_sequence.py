"""add shared automation run ordering sequence

Revision ID: f3b7a1e9c420
Revises: e2a6d94b7c31
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f3b7a1e9c420"
down_revision: Union[str, Sequence[str], None] = "e2a6d94b7c31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "automations",
        sa.Column("run_sequence", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.add_column(
        "automation_executions",
        sa.Column("run_sequence", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.execute(
        """
        WITH run_events AS (
            SELECT automation_id, id AS execution_id, triggered_at AS occurred_at,
                   0 AS event_kind, id AS tie_breaker
              FROM automation_executions
            UNION ALL
            SELECT id AS automation_id, NULL::BIGINT AS execution_id,
                   last_run_at AS occurred_at, 1 AS event_kind, 0 AS tie_breaker
              FROM automations
             WHERE last_run_at IS NOT NULL
        ), ranked AS (
            SELECT automation_id, execution_id,
                   row_number() OVER (
                       PARTITION BY automation_id
                       ORDER BY occurred_at, event_kind, tie_breaker
                   ) AS sequence_number
              FROM run_events
        )
        UPDATE automation_executions AS execution
           SET run_sequence = ranked.sequence_number
          FROM ranked
         WHERE ranked.execution_id = execution.id
        """
    )
    op.create_unique_constraint(
        "uq_automation_executions_automation_run_sequence",
        "automation_executions",
        ["automation_id", "run_sequence"],
    )
    op.create_check_constraint(
        "ck_automation_executions_run_sequence_positive",
        "automation_executions",
        "run_sequence >= 1",
    )
    op.create_check_constraint(
        "ck_automations_run_sequence_nonnegative",
        "automations",
        "run_sequence >= 0",
    )
    op.execute(
        """
        WITH run_events AS (
            SELECT automation_id, id AS execution_id, triggered_at AS occurred_at,
                   0 AS event_kind, id AS tie_breaker
              FROM automation_executions
            UNION ALL
            SELECT id AS automation_id, NULL::BIGINT AS execution_id,
                   last_run_at AS occurred_at, 1 AS event_kind, 0 AS tie_breaker
              FROM automations
             WHERE last_run_at IS NOT NULL
        ), ranked AS (
            SELECT automation_id,
                   row_number() OVER (
                       PARTITION BY automation_id
                       ORDER BY occurred_at, event_kind, tie_breaker
                   ) AS sequence_number
              FROM run_events
        ), maxima AS (
            SELECT automation_id, max(sequence_number) AS sequence_number
              FROM ranked GROUP BY automation_id
        )
        UPDATE automations AS automation
           SET run_sequence = maxima.sequence_number
          FROM maxima
         WHERE maxima.automation_id = automation.id
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_automations_run_sequence_nonnegative", "automations", type_="check"
    )
    op.drop_constraint(
        "ck_automation_executions_run_sequence_positive",
        "automation_executions",
        type_="check",
    )
    op.drop_constraint(
        "uq_automation_executions_automation_run_sequence",
        "automation_executions",
        type_="unique",
    )
    op.drop_column("automation_executions", "run_sequence")
    op.drop_column("automations", "run_sequence")
