from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from backend.app.services.email_identity import normalize_email


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_identity_before_email_validation(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_email(value)
        return value


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    # Returned only by account registration; it is never read back from storage.
    initial_api_key: str | None = None

    model_config = {
        "from_attributes": True
    }

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthSessionResponse(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    current: bool

    model_config = {"from_attributes": True}


class AuthSessionListResponse(BaseModel):
    items: list[AuthSessionResponse]


class GoogleTokenRequest(BaseModel):
    id_token: str = Field(min_length=16, max_length=8192)
    nonce: str = Field(min_length=16, max_length=256)
