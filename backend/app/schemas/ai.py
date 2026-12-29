from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AiMessageInput(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class AiChatRequest(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=80)
    messages: list[AiMessageInput] = Field(min_length=1, max_length=24)
    include_memory: bool = True
    retrieval_mode: Literal["lexical", "semantic", "hybrid"] | None = None
    context_budget_chars: int = Field(default=5000, ge=500, le=8000)

    @model_validator(mode="after")
    def final_message_must_be_user(self):
        if self.messages[-1].role != "user":
            raise ValueError("The final conversation message must be from the user")
        return self


class StudentEntitlementGrantRequest(BaseModel):
    expires_at: datetime
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_operator_input(self):
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        self.reason = self.reason.strip()
        if not self.reason:
            raise ValueError("reason must not be blank")
        return self


class StudentEntitlementExtensionRequest(BaseModel):
    expires_at: datetime
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_operator_input(self):
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        self.reason = self.reason.strip()
        if not self.reason:
            raise ValueError("reason must not be blank")
        return self


class StudentEntitlementRevocationRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_reason(self):
        self.reason = self.reason.strip()
        if not self.reason:
            raise ValueError("reason must not be blank")
        return self


class AiContextSource(BaseModel):
    memory_id: str
    memory_kind: str
    provenance: str
    confidence: float
    score: float


class AiToolApproval(BaseModel):
    approval_id: int
    connection_name: str
    tool_name: str
    status: Literal["pending", "running"] = "pending"
    arguments: dict | None = None
    expires_at: str | None = None
    started_at: str | None = None
    reconcile_after: str | None = None


class AiChatResponse(BaseModel):
    conversation_id: str
    content: str
    model: str
    retrieval_mode: Literal["none", "lexical", "semantic", "hybrid"]
    context_sources: list[AiContextSource]
    context_chars: int
    pending_tool_approvals: list[AiToolApproval] = Field(default_factory=list)
    tool_warning: str | None = None


class AiToolExecutionResult(BaseModel):
    approval_id: int
    status: str
    is_error: bool
    conversation_id: str | None = None
    content: str | None = None
    structured_content: dict | list | str | int | float | bool | None = None
    assistant_content: str | None = None
    pending_tool_approvals: list[AiToolApproval] = Field(default_factory=list)
    continuation_warning: str | None = None


class AiPlanCatalogItem(BaseModel):
    plan: Literal["personal", "student"]
    name: str
    billing_model: Literal["free", "paid_beta_unavailable"]
    verification_required: bool
    requests_per_minute_limit: int
    daily_request_limit: int
    monthly_request_limit: int
    concurrent_request_limit: int


class AiPlanCatalogResponse(BaseModel):
    beta: bool = True
    self_service_upgrades_enabled: bool = False
    plans: list[AiPlanCatalogItem]
    future_plans: list[str]
