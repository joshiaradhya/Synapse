from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

ResearchStatus = Literal["active", "paused", "completed", "archived"]
SourceType = Literal["article", "paper", "book", "video", "dataset", "other"]


def _validate_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        parsed = urlsplit(stripped)
        hostname = parsed.hostname
        # HTTPS only; require a real dotted hostname and reject credentials/control chars.
        if (parsed.scheme.lower() != "https" or not hostname or "." not in hostname
                or parsed.username is not None or parsed.password is not None
                or any(ord(char) < 32 for char in stripped)):
            raise ValueError
        hostname.encode("idna")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("URL must be a valid HTTPS URL with a hostname")
    return stripped


class ResearchSourceCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    url: str | None = Field(default=None, max_length=500)
    author: str | None = Field(default=None, max_length=160)
    source_type: SourceType = "article"
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str | None) -> str | None:
        return _validate_http_url(v)


class ResearchSourceResponse(BaseModel):
    id: int
    project_id: int
    title: str
    url: str | None
    author: str | None
    source_type: SourceType
    notes: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchProjectCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    question: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=20000)
    status: ResearchStatus = "active"
    progress: int = Field(default=0, ge=0, le=100)
    knowledge_collection_id: int | None = None
    memory_id: int | None = None


class ResearchProjectPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    question: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=20000)
    status: ResearchStatus | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    knowledge_collection_id: int | None = None
    memory_id: int | None = None


class ResearchProjectSummary(BaseModel):
    id: int
    title: str
    question: str | None
    notes: str | None
    status: ResearchStatus
    progress: int
    knowledge_collection_id: int | None
    memory_id: int | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchProjectDetail(ResearchProjectSummary):
    sources: list[ResearchSourceResponse] = Field(default_factory=list)
