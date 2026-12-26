from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base


class LearningPath(Base):
    __tablename__ = "learning_paths"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'paused')",
            name="ck_learning_paths_status",
        ),
        Index("ix_learning_paths_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_learning_paths_user_id_users"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False
    )
    goal_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("goals.id", name="fk_learning_paths_goal_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    lessons = relationship(
        "LearningLesson", back_populates="path", cascade="all, delete-orphan"
    )


class LearningLesson(Base):
    __tablename__ = "learning_lessons"
    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_learning_lessons_position_nonneg"),
        CheckConstraint("study_minutes >= 0", name="ck_learning_lessons_minutes_nonneg"),
        Index("ix_learning_lessons_user_path_pos", "user_id", "path_id", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_learning_lessons_user_id_users"),
        nullable=False,
    )
    path_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("learning_paths.id", name="fk_learning_lessons_path_id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    study_minutes: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    knowledge_entry_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "knowledge_entries.id",
            name="fk_learning_lessons_entry_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    path = relationship("LearningPath", back_populates="lessons")
