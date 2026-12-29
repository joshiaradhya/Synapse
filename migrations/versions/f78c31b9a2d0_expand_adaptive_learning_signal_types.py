"""expand learning signals for measured retrieval, context, and tool outcomes

Revision ID: f78c31b9a2d0
Revises: ea73b1c902f4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f78c31b9a2d0"
down_revision: Union[str, Sequence[str], None] = "ea73b1c902f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_TYPES = "'task_outcome', 'automation_outcome', 'feedback', 'correction'"
_NEW_TYPES = "'task_outcome', 'automation_outcome', 'feedback', 'correction', 'retrieval_relevance', 'retrieval_outcome', 'context_usefulness', 'tool_outcome'"


def upgrade() -> None:
    op.drop_constraint("ck_learning_signals_type", "learning_signals", type_="check")
    op.create_check_constraint(
        "ck_learning_signals_type",
        "learning_signals",
        f"signal_type IN ({_NEW_TYPES})",
    )


def downgrade() -> None:
    bind = op.get_bind()
    new_signal_count = bind.execute(sa.text(
        "SELECT count(*) FROM learning_signals "
        "WHERE signal_type IN ('retrieval_relevance', 'retrieval_outcome', 'context_usefulness', 'tool_outcome')"
    )).scalar_one()
    if new_signal_count:
        raise RuntimeError(
            "Cannot downgrade learning signal types while newer signal rows exist; "
            "export or retain them before reverting this migration."
        )
    op.drop_constraint("ck_learning_signals_type", "learning_signals", type_="check")
    op.create_check_constraint(
        "ck_learning_signals_type",
        "learning_signals",
        f"signal_type IN ({_OLD_TYPES})",
    )
