"""add lifecycle and audit support for operator-managed AI plans

Revision ID: 41a6c9e2bd70
Revises: c6f2a8d14b70
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "41a6c9e2bd70"
down_revision: Union[str, Sequence[str], None] = "c6f2a8d14b70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_ai_user_entitlements_supported_plan", "ai_user_entitlements", type_="check")
    op.add_column(
        "ai_user_entitlements",
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
    )
    op.add_column("ai_user_entitlements", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE ai_user_entitlements SET plan = 'personal' WHERE plan = 'free'")
    op.alter_column("ai_user_entitlements", "plan", server_default="personal", existing_type=sa.String(length=16), nullable=False)
    op.create_check_constraint(
        "ck_ai_user_entitlements_supported_plan",
        "ai_user_entitlements",
        "plan IN ('personal', 'student')",
    )
    op.create_check_constraint(
        "ck_ai_user_entitlements_status",
        "ai_user_entitlements",
        "status IN ('active', 'expired', 'revoked')",
    )
    op.create_check_constraint(
        "ck_ai_user_entitlements_student_expiry",
        "ai_user_entitlements",
        "plan != 'student' OR expires_at IS NOT NULL",
    )
    op.create_table(
        "ai_entitlement_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("previous_plan", sa.String(length=16), nullable=False),
        sa.Column("new_plan", sa.String(length=16), nullable=False),
        sa.Column("previous_status", sa.String(length=16), nullable=False),
        sa.Column("new_status", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "action IN ('student_granted', 'student_reactivated', 'student_extended', 'student_revoked', 'student_expired')",
            name="ck_ai_entitlement_events_action",
        ),
        sa.CheckConstraint("length(trim(reason)) BETWEEN 1 AND 500", name="ck_ai_entitlement_events_reason"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_ai_entitlement_events_user_created", "ai_entitlement_events", ["user_id", "created_at", "id"])
    op.create_index("ix_ai_entitlement_events_actor_created", "ai_entitlement_events", ["actor_user_id", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    student_count = bind.execute(sa.text("SELECT count(*) FROM ai_user_entitlements WHERE plan = 'student'")).scalar_one()
    event_count = bind.execute(sa.text("SELECT count(*) FROM ai_entitlement_events")).scalar_one()
    if student_count or event_count:
        raise RuntimeError(
            "Cannot downgrade AI entitlement lifecycle while Student entitlements or audit events exist; "
            "preserve/export lifecycle history and explicitly resolve Student accounts first."
        )
    op.drop_index("ix_ai_entitlement_events_actor_created", table_name="ai_entitlement_events")
    op.drop_index("ix_ai_entitlement_events_user_created", table_name="ai_entitlement_events")
    op.drop_table("ai_entitlement_events")
    op.drop_constraint("ck_ai_user_entitlements_student_expiry", "ai_user_entitlements", type_="check")
    op.drop_constraint("ck_ai_user_entitlements_status", "ai_user_entitlements", type_="check")
    op.drop_constraint("ck_ai_user_entitlements_supported_plan", "ai_user_entitlements", type_="check")
    op.alter_column("ai_user_entitlements", "plan", server_default="free", existing_type=sa.String(length=16), nullable=False)
    op.execute("UPDATE ai_user_entitlements SET plan = 'free' WHERE plan = 'personal'")
    op.drop_column("ai_user_entitlements", "expires_at")
    op.drop_column("ai_user_entitlements", "status")
    op.create_check_constraint("ck_ai_user_entitlements_supported_plan", "ai_user_entitlements", "plan = 'free'")
