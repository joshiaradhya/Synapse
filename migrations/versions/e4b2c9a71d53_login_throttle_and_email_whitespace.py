"""add shared login throttling and complete email whitespace normalization

Revision ID: e4b2c9a71d53
Revises: da71c42f59b0
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4b2c9a71d53"
down_revision: Union[str, Sequence[str], None] = "da71c42f59b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_EDGE_WHITESPACE = " \t\n\r\f\v"
_NORMALIZED_EMAIL_SQL = f"lower(btrim(email, '{_EDGE_WHITESPACE}'))"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        collision = bind.execute(sa.text(
            f"SELECT 1 FROM users GROUP BY {_NORMALIZED_EMAIL_SQL} "
            "HAVING count(*) > 1 LIMIT 1"
        )).first()
        if collision:
            raise RuntimeError(
                "Cannot enforce complete normalized-email uniqueness: existing accounts "
                "have conflicting identities after ASCII whitespace normalization. "
                "Review and resolve ownership manually before retrying; no accounts were changed."
            )

    op.drop_index("uq_users_normalized_email", table_name="users")
    op.create_index(
        "uq_users_normalized_email", "users", [sa.text(_NORMALIZED_EMAIL_SQL)], unique=True
    )
    op.create_table(
        "login_attempt_buckets",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("failure_count >= 1", name="ck_login_attempt_buckets_failure_positive"),
        sa.PrimaryKeyConstraint("key_hash"),
    )
    op.create_index("ix_login_attempt_buckets_updated_at", "login_attempt_buckets", ["updated_at"])


def downgrade() -> None:
    op.drop_index("ix_login_attempt_buckets_updated_at", table_name="login_attempt_buckets")
    op.drop_table("login_attempt_buckets")
    op.drop_index("uq_users_normalized_email", table_name="users")
    op.create_index(
        "uq_users_normalized_email", "users", [sa.text("lower(btrim(email))")], unique=True
    )
