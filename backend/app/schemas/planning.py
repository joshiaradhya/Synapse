from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

GoalStatus = Literal["active", "completed", "paused"]
TaskStatus = Literal["todo", "in_progress", "review", "done"]
TaskPriority = Literal["low", "medium", "high"]


class GoalCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    status: GoalStatus = "active"
    target_date: date | None = None
    progress: int = Field(default=0, ge=0, le=100)


class GoalPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    status: GoalStatus | None = None
    target_date: date | None = None
    progress: int | None = Field(default=None, ge=0, le=100)


class GoalResponse(BaseModel):
    id: int
    title: str
    description: str | None
    status: GoalStatus
    target_date: date | None
    progress: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    due_date: date | None = None
    goal_id: int | None = None


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None
    goal_id: int | None = None


class TaskResponse(BaseModel):
    id: int
    goal_id: int | None
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
