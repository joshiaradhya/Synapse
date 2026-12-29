from datetime import datetime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.models.base import Base
from sqlalchemy import CheckConstraint, Integer, String, Text, DateTime, func, Boolean, text, Index, ForeignKey, ForeignKeyConstraint, UniqueConstraint, Float

class Memory(Base):

    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("memory_kind IN ('episodic', 'semantic', 'preference', 'procedural')", name="ck_memories_kind"),
        CheckConstraint("source_type IN ('explicit', 'task_outcome', 'automation_outcome', 'user_correction', 'imported')", name="ck_memories_source_type"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="ck_memories_confidence"),
        CheckConstraint("importance BETWEEN 0 AND 1", name="ck_memories_importance"),
        Index("ix_memories_user_kind_archived", "user_id", "memory_kind", "is_archived"),
        UniqueConstraint("user_id", "id", name="uq_memories_user_id"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    memory_kind: Mapped[str] = mapped_column(String(24), default="semantic", server_default="semantic", nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), default="explicit", server_default="explicit", nullable=False)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, server_default="1", nullable=False)
    importance: Mapped[float] = mapped_column(Float, default=0.5, server_default="0.5", nullable=False)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "users.id",
            name="fk_memories_user_id_users"
        ),
        nullable=False
    )

    user = relationship(
        "User",
        back_populates="memories"
    )


class LearningSignal(Base):
    """Small, user-scoped learning evidence without copying task or tool content."""

    __tablename__ = "learning_signals"
    __table_args__ = (
        CheckConstraint("signal_type IN ('task_outcome', 'automation_outcome', 'feedback', 'correction', 'retrieval_relevance', 'retrieval_outcome', 'context_usefulness', 'tool_outcome')", name="ck_learning_signals_type"),
        CheckConstraint("outcome IN ('positive', 'negative', 'neutral')", name="ck_learning_signals_outcome"),
        CheckConstraint("weight BETWEEN 0 AND 1", name="ck_learning_signals_weight"),
        UniqueConstraint("user_id", "source_type", "source_ref", "signal_type", name="uq_learning_signal_source"),
        Index("ix_learning_signals_user_captured", "user_id", "captured_at"),
        Index("ix_learning_signals_user_key", "user_id", "signal_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    signal_key: Mapped[str] = mapped_column(String(120), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, server_default="1", nullable=False)
    explicit: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MemoryConsolidation(Base):
    """Audit lineage for a user-confirmed memory consolidation."""

    __tablename__ = "memory_consolidations"
    __table_args__ = (
        Index("ix_memory_consolidations_user_created", "user_id", "created_at"),
        UniqueConstraint("user_id", "id", name="uq_memory_consolidation_user_id"),
        ForeignKeyConstraint(
            ["user_id", "target_memory_id"], ["memories.user_id", "memories.id"],
            ondelete="CASCADE", name="fk_memory_consolidation_target_owner",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_memory_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    source_links = relationship("MemoryConsolidationSource", back_populates="consolidation", cascade="all, delete-orphan")


class MemoryConsolidationSource(Base):
    """Database-enforced same-user lineage link for a consolidated source memory."""

    __tablename__ = "memory_consolidation_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "consolidation_id"],
            ["memory_consolidations.user_id", "memory_consolidations.id"],
            ondelete="CASCADE", name="fk_memory_consolidation_source_lineage_owner",
        ),
        ForeignKeyConstraint(
            ["user_id", "memory_id"], ["memories.user_id", "memories.id"],
            ondelete="CASCADE", name="fk_memory_consolidation_source_memory_owner",
        ),
        Index("ix_memory_consolidation_sources_user_memory", "user_id", "memory_id"),
    )

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    consolidation_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    memory_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    consolidation = relationship("MemoryConsolidation", back_populates="source_links")
