"""initial schema

Revision ID: bcccd8ea706b
Revises: 
Create Date: 2026-12-25 19:04:42.734426

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bcccd8ea706b'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("memories"):
        existing_columns = {
            col["name"]: col for col in inspector.get_columns("memories")
        }
        expected_base_columns = {"id", "title", "content", "category", "created_at"}
        missing_columns = expected_base_columns - existing_columns.keys()
        if missing_columns:
            raise RuntimeError(
                "Existing 'memories' table is missing expected base columns: "
                + ", ".join(sorted(missing_columns))
            )

        for col_name in ("title", "content", "category"):
            if existing_columns[col_name]["nullable"]:
                raise RuntimeError(
                    f"Existing 'memories.{col_name}' column must be NOT NULL"
                )
        return

    op.create_table(
        "memories",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("memories"):
        op.drop_table("memories")
