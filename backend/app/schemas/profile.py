from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserProfilePatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    username: str | None = Field(default=None, min_length=3, max_length=32)
    bio: str | None = Field(default=None, max_length=500)
    language_code: str | None = Field(default=None, min_length=2, max_length=16)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    date_format: Literal["locale", "mdy", "dmy", "ymd"] | None = None
    time_format: Literal["12h", "24h"] | None = None

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip().lower()
            if value and not value.replace("_", "").isalnum():
                raise ValueError("Username may contain letters, numbers, and underscores.")
        return value or None

    @field_validator("language_code")
    @classmethod
    def validate_language_code(cls, value: str | None) -> str | None:
        if value is None:
            return value
        import re

        if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,3}", value):
            raise ValueError("Enter a valid language code, such as en or en-GB.")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Choose a supported time zone.") from exc
        return value

    @field_validator("country_code")
    @classmethod
    def normalize_country(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip().upper()
        if value and (len(value) != 2 or not value.isalpha() or not value.isascii()):
            raise ValueError("Enter a two-letter country or region code.")
        return value or None


class UserProfileResponse(BaseModel):
    email: str
    display_name: str | None
    username: str | None
    bio: str | None
    language_code: str
    timezone: str
    country_code: str | None
    date_format: str
    time_format: str
    account_created_at: datetime
    account_status: Literal["active"]
    google_connected: bool
    avatar_url: str | None
    avatar_updated_at: datetime | None
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)
