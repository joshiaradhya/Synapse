from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict, model_validator


class MemoryCreate(BaseModel):
    title: str = Field(min_length=3, max_length=100)
    content: str = Field(min_length=5, max_length=5000)
    category: str = Field(min_length=1, max_length=50)
    memory_kind: Literal["episodic", "semantic", "preference", "procedural"] = "semantic"
    importance: float = Field(default=0.5, ge=0, le=1)


class MemoryResponse(BaseModel):
    id: int
    title: str
    content: str
    category: str
    created_at: datetime
    is_archived: bool
    memory_kind: Literal["episodic", "semantic", "preference", "procedural"]
    source_type: str
    source_ref: str | None
    confidence: float
    importance: float
    retention_until: datetime | None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class MemoryUpdate(BaseModel):
    title: str = Field(min_length=3, max_length=100)
    content: str = Field(min_length=5, max_length=5000)
    category: str = Field(min_length=1, max_length=50)

class MemoryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=100)
    content: str | None = Field(default=None, min_length=5, max_length=5000)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    is_archived: bool | None = None


class MemoryContextRequest(BaseModel):
    request: str = Field(min_length=2, max_length=4000)
    limit: int = Field(default=8, ge=1, le=20)
    context_budget_chars: int = Field(default=6000, ge=500, le=16000)
    retrieval_mode: Literal["lexical", "semantic", "hybrid"] | None = None


class MemoryConsolidationPreviewRequest(BaseModel):
    memory_ids: list[int] = Field(min_length=2, max_length=20)

    @model_validator(mode="after")
    def unique_ids(self):
        if len(self.memory_ids) != len(set(self.memory_ids)):
            raise ValueError("Memory IDs must be unique")
        return self


class MemoryConsolidationCreate(BaseModel):
    source_memory_ids: list[int] = Field(min_length=1, max_length=19)
    title: str = Field(min_length=3, max_length=100)
    content: str = Field(min_length=5, max_length=5000)
    memory_kind: Literal["episodic", "semantic", "preference", "procedural"]
    confidence: float = Field(default=1.0, ge=0, le=1)
    importance: float = Field(default=0.5, ge=0, le=1)

    @model_validator(mode="after")
    def unique_sources(self):
        if len(self.source_memory_ids) != len(set(self.source_memory_ids)):
            raise ValueError("Source memory IDs must be unique")
        return self
