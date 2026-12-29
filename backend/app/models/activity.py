from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class ActivityEvent(Base):
    __tablename__ = "activity_events"
    __table_args__ = (
        CheckConstraint(
            "module IN ('memory', 'knowledge', 'tasks', 'goals', 'studio', 'research', 'learning', 'integrations', 'automations', 'settings')",
            name="ck_activity_events_module",
        ),
        CheckConstraint(
            "action IN ('created', 'updated', 'archived', 'restored', 'deleted', 'completed', 'consolidated')",
            name="ck_activity_events_action",
        ),
        Index("ix_activity_events_user_created", "user_id", "created_at"),
        Index("ix_activity_events_user_module_created", "user_id", "module", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_activity_events_user_id_users"),
        nullable=False,
    )
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
