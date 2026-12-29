from pydantic import BaseModel, Field, field_validator, model_validator


class MCPConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    server_url: str = Field(min_length=1, max_length=2048)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Connection name is required")
        return normalized


class MCPConnectionSummary(BaseModel):
    id: int
    name: str
    server_url: str
    status: str
    created_at: str


class MCPToolSummary(BaseModel):
    name: str
    description: str
    input_schema: dict
    policy: str = "deny"
    approval_required: bool = True


class MCPToolGrantUpdate(BaseModel):
    allow: bool
    approval_required: bool = True

    @model_validator(mode="after")
    def require_confirmation(self):
        if self.allow and not self.approval_required:
            raise ValueError("MCP tool calls require explicit per-call user approval")
        return self
