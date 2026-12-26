from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    parsed = urlparse(stripped)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Source URL must start with http:// or https://")
    return stripped


class KnowledgeCollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class KnowledgeCollectionPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class KnowledgeCollectionResponse(BaseModel):
    id: int
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeEntryCreate(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    content: str = Field(min_length=1, max_length=20000)
    collection_id: int | None = None
    topic: str | None = Field(default=None, max_length=60)
    source_url: str | None = Field(default=None, max_length=500)
    source_label: str | None = Field(default=None, max_length=120)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class KnowledgeEntryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=150)
    content: str | None = Field(default=None, min_length=1, max_length=20000)
    collection_id: int | None = None
    topic: str | None = Field(default=None, max_length=60)
    source_url: str | None = Field(default=None, max_length=500)
    source_label: str | None = Field(default=None, max_length=120)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class KnowledgeEntryResponse(BaseModel):
    id: int
    collection_id: int | None
    title: str
    topic: str | None
    content: str
    source_url: str | None
    source_label: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
