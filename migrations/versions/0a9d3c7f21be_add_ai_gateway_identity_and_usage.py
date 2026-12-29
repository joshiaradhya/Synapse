"""add user-scoped AI gateway keys, entitlements, and usage

Revision ID: 0a9d3c7f21be
Revises: f78c31b9a2d0
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0a9d3c7f21be"
down_revision: Union[str, Sequence[str], None] = "f78c31b9a2d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_user_entitlements",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("plan", sa.String(length=16), server_default="free", nullable=False),
        sa.Column("requests_per_minute", sa.Integer(), server_default="5", nullable=False),
        sa.Column("daily_request_limit", sa.Integer(), server_default="100", nullable=False),
        sa.Column("monthly_request_limit", sa.Integer(), server_default="2000", nullable=False),
        sa.Column("concurrent_request_limit", sa.Integer(), server_default="2", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("plan = 'free'", name="ck_ai_user_entitlements_supported_plan"),
        sa.CheckConstraint("requests_per_minute > 0 AND daily_request_limit > 0 AND monthly_request_limit > 0", name="ck_ai_user_entitlements_positive_limits"),
        sa.CheckConstraint("concurrent_request_limit > 0", name="ck_ai_user_entitlements_positive_concurrency"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "ai_api_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("key_prefix", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash", name="uq_ai_api_keys_hash"),
    )
    op.create_index("uq_ai_api_keys_one_active_user", "ai_api_keys", ["user_id"], unique=True, postgresql_where=sa.text("revoked_at IS NULL"), sqlite_where=sa.text("revoked_at IS NULL"))
    op.create_index("ix_ai_api_keys_user_created", "ai_api_keys", ["user_id", "created_at"])
    op.create_table(
        "ai_api_key_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("api_key_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("action IN ('created', 'rotated', 'revoked')", name="ck_ai_api_key_events_action"),
        sa.ForeignKeyConstraint(["api_key_id"], ["ai_api_keys.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_api_key_events_user_created", "ai_api_key_events", ["user_id", "created_at"])
    op.create_table(
        "ai_usage_reservations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id", name="uq_ai_usage_reservations_request"),
    )
    op.create_index("ix_ai_usage_reservations_user_expiry", "ai_usage_reservations", ["user_id", "expires_at"])
    op.create_table(
        "ai_usage_events",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("input_tokens_estimated", sa.Integer(), nullable=False),
        sa.Column("output_tokens_estimated", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('succeeded', 'failed')", name="ck_ai_usage_events_status"),
        sa.CheckConstraint("input_tokens_estimated >= 0 AND output_tokens_estimated >= 0 AND latency_ms >= 0", name="ck_ai_usage_events_nonnegative_metrics"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id", name="uq_ai_usage_events_request"),
    )
    op.create_index("ix_ai_usage_events_user_created", "ai_usage_events", ["user_id", "created_at", "id"])
    op.create_index("ix_ai_usage_events_user_status_created", "ai_usage_events", ["user_id", "status", "created_at"])
    op.create_table(
        "ai_rate_limit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("minute_bucket", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("category IN ('rate', 'daily', 'monthly', 'concurrency')", name="ck_ai_rate_limit_events_category"),
        sa.CheckConstraint("event_count > 0", name="ck_ai_rate_limit_events_positive_count"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "category", "minute_bucket", name="uq_ai_rate_limit_events_bucket"),
    )
    op.create_index("ix_ai_rate_limit_events_user_bucket", "ai_rate_limit_events", ["user_id", "minute_bucket"])


def downgrade() -> None:
    bind = op.get_bind()
    retained_rows = sum(
        bind.execute(sa.text(f"SELECT count(*) FROM {table_name}")).scalar_one()
        for table_name in (
            "ai_user_entitlements", "ai_api_keys", "ai_api_key_events",
            "ai_usage_reservations", "ai_usage_events", "ai_rate_limit_events",
        )
    )
    if retained_rows:
        raise RuntimeError(
            "Cannot downgrade the AI Gateway migration while keys, entitlements, or usage rows exist; "
            "export or retain them before reverting this migration."
        )
    op.drop_index("ix_ai_rate_limit_events_user_bucket", table_name="ai_rate_limit_events")
    op.drop_table("ai_rate_limit_events")
    op.drop_index("ix_ai_usage_events_user_status_created", table_name="ai_usage_events")
    op.drop_index("ix_ai_usage_events_user_created", table_name="ai_usage_events")
    op.drop_table("ai_usage_events")
    op.drop_index("ix_ai_usage_reservations_user_expiry", table_name="ai_usage_reservations")
    op.drop_table("ai_usage_reservations")
    op.drop_index("ix_ai_api_key_events_user_created", table_name="ai_api_key_events")
    op.drop_table("ai_api_key_events")
    op.drop_index("ix_ai_api_keys_user_created", table_name="ai_api_keys")
    op.drop_index("uq_ai_api_keys_one_active_user", table_name="ai_api_keys")
    op.drop_table("ai_api_keys")
    op.drop_table("ai_user_entitlements")
