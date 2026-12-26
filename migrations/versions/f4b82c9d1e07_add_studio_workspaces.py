"""add studio workspaces

Revision ID: f4b82c9d1e07
Revises: e3a71f8c2b90
Create Date: 2026-12-26 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "f4b82c9d1e07"
down_revision: Union[str, Sequence[str], None] = "e3a71f8c2b90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "studio_workspaces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "template",
            sa.String(length=30),
            server_default="blank",
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            server_default="1",
            nullable=False,
        ),
        sa.Column(
            "canvas_data",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "template IN ('blank', 'flowchart', 'mind_map', 'architecture', 'process')",
            name="ck_studio_workspaces_template",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_studio_workspaces_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_studio_workspaces_user_id_users",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_studio_workspaces_user_updated",
        "studio_workspaces",
        ["user_id", "updated_at"],
    )

    op.drop_constraint(
        "ck_activity_events_module",
        "activity_events",
        type_="check",
    )
    op.create_check_constraint(
        "ck_activity_events_module",
        "activity_events",
        "module IN ('memory', 'knowledge', 'tasks', 'goals', 'studio')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "ck_activity_events_module",
        "activity_events",
        type_="check",
    )
    op.create_check_constraint(
        "ck_activity_events_module",
        "activity_events",
        "module IN ('memory', 'knowledge', 'tasks', 'goals')",
    )

    op.drop_index("ix_studio_workspaces_user_updated", table_name="studio_workspaces")
    op.drop_table("studio_workspaces")
