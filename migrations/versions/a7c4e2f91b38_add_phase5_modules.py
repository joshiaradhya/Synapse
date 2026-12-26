"""add phase 5 modules

Revision ID: a7c4e2f91b38
Revises: f4b82c9d1e07
Create Date: 2026-12-26 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7c4e2f91b38"
down_revision: Union[str, Sequence[str], None] = "f4b82c9d1e07"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("question", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("knowledge_collection_id", sa.Integer(), nullable=True),
        sa.Column("memory_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'paused', 'completed', 'archived')", name="ck_research_projects_status"),
        sa.CheckConstraint("progress >= 0 AND progress <= 100", name="ck_research_projects_progress_range"),
        sa.ForeignKeyConstraint(["knowledge_collection_id"], ["knowledge_collections.id"], name="fk_research_projects_collection_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["memory_id"], ["memories.id"], name="fk_research_projects_memory_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_research_projects_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_research_projects_user_status", "research_projects", ["user_id", "status"])
    op.create_index("ix_research_projects_user_updated", "research_projects", ["user_id", "updated_at"])

    op.create_table(
        "research_sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("author", sa.String(length=160), nullable=True),
        sa.Column("source_type", sa.String(length=20), server_default="article", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("source_type IN ('article', 'paper', 'book', 'video', 'dataset', 'other')", name="ck_research_sources_type"),
        sa.ForeignKeyConstraint(["project_id"], ["research_projects.id"], name="fk_research_sources_project_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_research_sources_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_research_sources_user_project", "research_sources", ["user_id", "project_id"])

    op.create_table(
        "learning_paths",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("topic", sa.String(length=80), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("goal_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'completed', 'paused')", name="ck_learning_paths_status"),
        sa.ForeignKeyConstraint(["goal_id"], ["goals.id"], name="fk_learning_paths_goal_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_learning_paths_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_paths_user_status", "learning_paths", ["user_id", "status"])

    op.create_table(
        "learning_lessons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("path_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_completed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("study_minutes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("knowledge_entry_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_learning_lessons_position_nonneg"),
        sa.CheckConstraint("study_minutes >= 0", name="ck_learning_lessons_minutes_nonneg"),
        sa.ForeignKeyConstraint(["knowledge_entry_id"], ["knowledge_entries.id"], name="fk_learning_lessons_entry_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["path_id"], ["learning_paths.id"], name="fk_learning_lessons_path_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_learning_lessons_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_lessons_user_path_pos", "learning_lessons", ["user_id", "path_id", "position"])

    op.create_table(
        "automations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("trigger_type", sa.String(length=30), server_default="manual", nullable=False),
        sa.Column("action_type", sa.String(length=30), server_default="record_activity", nullable=False),
        sa.Column("action_label", sa.String(length=180), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_status", sa.String(length=40), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("trigger_type IN ('manual', 'memory_created', 'task_completed', 'knowledge_created', 'schedule_planned')", name="ck_automations_trigger_type"),
        sa.CheckConstraint("action_type IN ('create_task', 'record_activity', 'notify_planned')", name="ck_automations_action_type"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_automations_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_automations_user_enabled", "automations", ["user_id", "is_enabled"])

    op.create_table(
        "integration_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider_key", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="not_connected", nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("notes", sa.String(length=240), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('not_connected', 'coming_soon')", name="ck_integration_prefs_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_integration_prefs_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider_key", name="uq_integration_prefs_user_provider"),
    )
    op.create_index("ix_integration_prefs_user", "integration_preferences", ["user_id"])

    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=True),
        sa.Column("appearance", sa.String(length=16), server_default="dark", nullable=False),
        sa.Column("notify_tasks", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("notify_automations", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("memory_auto_context", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("privacy_note", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("appearance IN ('dark', 'light', 'system')", name="ck_user_settings_appearance"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_settings_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_user_settings_user_id"),
    )

    op.drop_constraint("ck_activity_events_module", "activity_events", type_="check")
    op.create_check_constraint(
        "ck_activity_events_module",
        "activity_events",
        "module IN ('memory', 'knowledge', 'tasks', 'goals', 'studio', 'research', 'learning', 'integrations', 'automations', 'settings')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_activity_events_module", "activity_events", type_="check")
    op.create_check_constraint(
        "ck_activity_events_module",
        "activity_events",
        "module IN ('memory', 'knowledge', 'tasks', 'goals', 'studio')",
    )

    op.drop_table("user_settings")
    op.drop_index("ix_integration_prefs_user", table_name="integration_preferences")
    op.drop_table("integration_preferences")
    op.drop_index("ix_automations_user_enabled", table_name="automations")
    op.drop_table("automations")
    op.drop_index("ix_learning_lessons_user_path_pos", table_name="learning_lessons")
    op.drop_table("learning_lessons")
    op.drop_index("ix_learning_paths_user_status", table_name="learning_paths")
    op.drop_table("learning_paths")
    op.drop_index("ix_research_sources_user_project", table_name="research_sources")
    op.drop_table("research_sources")
    op.drop_index("ix_research_projects_user_updated", table_name="research_projects")
    op.drop_index("ix_research_projects_user_status", table_name="research_projects")
    op.drop_table("research_projects")
