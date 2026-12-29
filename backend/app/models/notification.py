from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class Notification(Base):
    """Durable, user-scoped in-app message created in the source event transaction."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key", name="uq_notifications_user_event_key"),
        CheckConstraint(
            "event_type IN ('task.completed', 'automation.succeeded', 'automation.failed', 'automation.cancelled')",
            name="ck_notifications_event_type",
        ),
        CheckConstraint("event_version >= 1", name="ck_notifications_event_version_positive"),
        Index("ix_notifications_user_created_id", "user_id", "created_at", "id"),
        Index(
            "ix_notifications_user_unread_created", "user_id", "created_at", "id",
            postgresql_where=text("read_at IS NULL"), sqlite_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_notifications_user_id_users", ondelete="CASCADE"),
        nullable=False,
    )
    event_key: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    event_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str] = mapped_column(String(240), nullable=False)
    target_path: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
