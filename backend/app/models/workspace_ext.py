from datetime import datetime

from sqlalchemy import (
    Boolean,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base


class Automation(Base):
    __tablename__ = "automations"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_automations_id_user_id"),
        CheckConstraint("definition_version >= 1", name="ck_automations_definition_version_positive"),
        CheckConstraint("run_sequence >= 0", name="ck_automations_run_sequence_nonnegative"),
        CheckConstraint(
            "trigger_type IN ('manual', 'memory_created', 'task_completed', 'knowledge_created', 'schedule_planned')",
            name="ck_automations_trigger_type",
        ),
        CheckConstraint(
            "action_type IN ('create_task', 'record_activity', 'notify_planned')",
            name="ck_automations_action_type",
        ),
        Index("ix_automations_user_enabled", "user_id", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_automations_user_id_users"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    trigger_type: Mapped[str] = mapped_column(
        String(30), default="manual", server_default="manual", nullable=False
    )
    action_type: Mapped[str] = mapped_column(
        String(30), default="record_activity", server_default="record_activity", nullable=False
    )
    action_label: Mapped[str | None] = mapped_column(String(180), nullable=True)
    definition_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    run_sequence: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    last_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    executions = relationship("AutomationExecution", back_populates="automation")


class IntegrationPreference(Base):
    """Stores user-level integration catalog preferences (never plaintext OAuth/API secrets)."""

    __tablename__ = "integration_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "provider_key", name="uq_integration_prefs_user_provider"),
        CheckConstraint(
            "status IN ('not_connected', 'coming_soon')",
            name="ck_integration_prefs_status",
        ),
        Index("ix_integration_prefs_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_integration_prefs_user_id_users"),
        nullable=False,
    )
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="not_connected", server_default="not_connected", nullable=False
    )
    is_pinned: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    notes: Mapped[str | None] = mapped_column(String(240), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_settings_user_id"),
        CheckConstraint(
            "appearance IN ('dark', 'light', 'system')",
            name="ck_user_settings_appearance",
        ),
        CheckConstraint("density IN ('comfortable', 'compact')", name="ck_user_settings_density"),
        CheckConstraint("accent_color IN ('violet', 'blue', 'teal', 'amber')", name="ck_user_settings_accent"),
        CheckConstraint("font_scale IN (90, 100, 110, 125)", name="ck_user_settings_font_scale"),
        CheckConstraint("default_landing_page IN ('home', 'tasks-goals', 'research', 'learning', 'automations')", name="ck_user_settings_landing_page"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_user_settings_user_id_users"),
        nullable=False,
    )
    display_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    appearance: Mapped[str] = mapped_column(
        String(16), default="dark", server_default="dark", nullable=False
    )
    notify_tasks: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    notify_automations: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    memory_auto_context: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    default_landing_page: Mapped[str] = mapped_column(String(24), default="home", server_default="home", nullable=False)
    density: Mapped[str] = mapped_column(String(16), default="comfortable", server_default="comfortable", nullable=False)
    accent_color: Mapped[str] = mapped_column(String(16), default="violet", server_default="violet", nullable=False)
    font_scale: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)
    reduced_motion: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    high_contrast: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    privacy_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
