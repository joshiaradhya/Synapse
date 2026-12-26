from datetime import datetime

from sqlalchemy import (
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


class ResearchProject(Base):
    __tablename__ = "research_projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'archived')",
            name="ck_research_projects_status",
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_research_projects_progress_range",
        ),
        Index("ix_research_projects_user_status", "user_id", "status"),
        Index("ix_research_projects_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_research_projects_user_id_users"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    question: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False
    )
    progress: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    knowledge_collection_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "knowledge_collections.id",
            name="fk_research_projects_collection_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    memory_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("memories.id", name="fk_research_projects_memory_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    sources = relationship(
        "ResearchSource", back_populates="project", cascade="all, delete-orphan"
    )


class ResearchSource(Base):
    __tablename__ = "research_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('article', 'paper', 'book', 'video', 'dataset', 'other')",
            name="ck_research_sources_type",
        ),
        Index("ix_research_sources_user_project", "user_id", "project_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_research_sources_user_id_users"),
        nullable=False,
    )
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("research_projects.id", name="fk_research_sources_project_id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(20), default="article", server_default="article", nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    project = relationship("ResearchProject", back_populates="sources")
