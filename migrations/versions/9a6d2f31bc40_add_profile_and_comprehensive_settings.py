"""add user profiles and persisted general/appearance preferences

Revision ID: 9a6d2f31bc40
Revises: f6c18a7d9301
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "9a6d2f31bc40"
down_revision: Union[str, Sequence[str], None] = "f6c18a7d9301"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=True),
        sa.Column("bio", sa.String(length=500), nullable=True),
        sa.Column("language_code", sa.String(length=16), server_default="en", nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("date_format", sa.String(length=8), server_default="locale", nullable=False),
        sa.Column("time_format", sa.String(length=4), server_default="24h", nullable=False),
        sa.Column("avatar_data", sa.LargeBinary(), nullable=True),
        sa.Column("avatar_media_type", sa.String(length=32), nullable=True),
        sa.Column("avatar_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_profiles_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("username", name="uq_user_profiles_username"),
    )
    op.create_check_constraint(
        "ck_user_profiles_username_format", "user_profiles",
        "username IS NULL OR (username = lower(username) AND length(username) BETWEEN 3 AND 32)",
    )
    op.create_check_constraint(
        "ck_user_profiles_avatar_pair", "user_profiles",
        "(avatar_data IS NULL AND avatar_media_type IS NULL AND avatar_updated_at IS NULL) OR "
        "(avatar_data IS NOT NULL AND avatar_media_type IN ('image/png', 'image/jpeg', 'image/webp') AND avatar_updated_at IS NOT NULL)",
    )
    op.create_check_constraint("ck_user_profiles_date_format", "user_profiles", "date_format IN ('locale', 'mdy', 'dmy', 'ymd')")
    op.create_check_constraint("ck_user_profiles_time_format", "user_profiles", "time_format IN ('12h', '24h')")
    op.create_check_constraint("ck_user_profiles_avatar_size", "user_profiles", "avatar_data IS NULL OR length(avatar_data) <= 2097152")
    for name, type_, default in (
        ("default_landing_page", sa.String(24), "home"),
        ("density", sa.String(16), "comfortable"),
        ("accent_color", sa.String(16), "violet"),
        ("font_scale", sa.Integer(), "100"),
        ("reduced_motion", sa.Boolean(), sa.false()),
        ("high_contrast", sa.Boolean(), sa.false()),
    ):
        op.add_column("user_settings", sa.Column(name, type_, server_default=default, nullable=False))
    op.create_check_constraint("ck_user_settings_landing_page", "user_settings", "default_landing_page IN ('home', 'tasks-goals', 'research', 'learning', 'automations')")
    op.create_check_constraint("ck_user_settings_density", "user_settings", "density IN ('comfortable', 'compact')")
    op.create_check_constraint("ck_user_settings_accent", "user_settings", "accent_color IN ('violet', 'blue', 'teal', 'amber')")
    op.create_check_constraint("ck_user_settings_font_scale", "user_settings", "font_scale IN (90, 100, 110, 125)")


def downgrade() -> None:
    for name in (
        "ck_user_settings_font_scale", "ck_user_settings_accent", "ck_user_settings_density",
        "ck_user_settings_landing_page",
    ):
        op.drop_constraint(name, "user_settings", type_="check")
    for name in (
        "high_contrast", "reduced_motion", "font_scale", "accent_color", "density",
        "default_landing_page",
    ):
        op.drop_column("user_settings", name)
    op.drop_constraint("ck_user_profiles_avatar_pair", "user_profiles", type_="check")
    op.drop_constraint("ck_user_profiles_avatar_size", "user_profiles", type_="check")
    op.drop_constraint("ck_user_profiles_time_format", "user_profiles", type_="check")
    op.drop_constraint("ck_user_profiles_date_format", "user_profiles", type_="check")
    op.drop_constraint("ck_user_profiles_username_format", "user_profiles", type_="check")
    op.drop_table("user_profiles")
