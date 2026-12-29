from datetime import datetime
from typing import Literal
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LearningStatus = Literal["active", "completed", "paused"]


class LearningLessonCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    notes: str | None = Field(default=None, max_length=8000)
    position: int = Field(default=0, ge=0, le=1000)
    study_minutes: int = Field(default=0, ge=0, le=10000)
    knowledge_entry_id: int | None = None


class LearningLessonPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    notes: str | None = Field(default=None, max_length=8000)
    is_completed: bool | None = None
    position: int | None = Field(default=None, ge=0, le=1000)
    study_minutes: int | None = Field(default=None, ge=0, le=10000)
    knowledge_entry_id: int | None = None


class LearningLessonResponse(BaseModel):
    id: int
    path_id: int
    title: str
    notes: str | None
    is_completed: bool
    position: int
    study_minutes: int
    knowledge_entry_id: int | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LearningPathCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    topic: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=4000)
    status: LearningStatus = "active"
    goal_id: int | None = None


class LearningPathPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    topic: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=4000)
    status: LearningStatus | None = None
    goal_id: int | None = None


class LearningPathResponse(BaseModel):
    id: int
    title: str
    topic: str | None
    description: str | None
    status: LearningStatus
    goal_id: int | None
    created_at: datetime
    updated_at: datetime
    lessons: list[LearningLessonResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class LearningFeedbackCreate(BaseModel):
    kind: Literal["feedback", "correction", "context_usefulness"]
    topic: str = Field(min_length=2, max_length=120)
    outcome: Literal["positive", "negative", "neutral"]
    detail: str | None = Field(default=None, max_length=1000)
    idempotency_key: UUID


class LearningSignalResponse(BaseModel):
    id: int
    signal_type: str
    source_type: str
    source_ref: str
    signal_key: str
    detail: str | None
    outcome: str
    weight: float
    explicit: bool
    captured_at: datetime

    model_config = ConfigDict(from_attributes=True)
