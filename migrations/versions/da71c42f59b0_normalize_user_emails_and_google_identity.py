"""enforce normalized user emails and add Google identity

Revision ID: da71c42f59b0
Revises: c42e81d9a735
Create Date: 2027-01-15 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


revision: str = "da71c42f59b0"
down_revision: Union[str, Sequence[str], None] = "c42e81d9a735"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not context.is_offline_mode():
        bind = op.get_bind()
        duplicate = bind.execute(sa.text(
            "SELECT 1 FROM users GROUP BY lower(btrim(email)) HAVING count(*) > 1 LIMIT 1"
        )).first()
        if duplicate:
            raise RuntimeError(
                "Cannot enforce normalized user email uniqueness: existing accounts have conflicting normalized emails. "
                "Resolve the account ownership conflict before retrying this migration; no accounts were changed."
            )

    op.add_column("users", sa.Column("google_sub", sa.String(length=255), nullable=True))
    op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)
    op.create_index(
        "uq_users_normalized_email",
        "users",
        [sa.text("lower(btrim(email))")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_users_normalized_email", table_name="users")
    op.drop_index("ix_users_google_sub", table_name="users")
    op.drop_column("users", "google_sub")
