from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class MemoryCreate(BaseModel):
    title: str = Field(min_length=3, max_length=100)
    content: str = Field(min_length=5, max_length=5000)
    category: str = Field(min_length=1, max_length=50)


class MemoryResponse(BaseModel):
    id: int
    title: str
    content: str
    category: str
    created_at: datetime
    is_archived: bool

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