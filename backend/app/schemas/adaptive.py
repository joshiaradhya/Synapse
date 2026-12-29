from datetime import datetime
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RetrievalEvaluationCase(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    relevant_memory_ids: list[int] = Field(min_length=1, max_length=100)


class EvaluationDatasetCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    cases: list[RetrievalEvaluationCase] = Field(min_length=1, max_length=100)


class EvaluationDatasetResponse(BaseModel):
    id: int
    name: str
    task_type: Literal["retrieval"]
    version: int
    cases: list[RetrievalEvaluationCase]
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RetrievalWeightsInput(BaseModel):
    lexical: float = Field(ge=0, le=1)
    semantic: float = Field(default=0, ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    importance: float = Field(ge=0, le=1)
    recency: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def weights_sum_to_one(self):
        if abs(self.lexical + self.semantic + self.confidence + self.importance + self.recency - 1.0) > 1e-6:
            raise ValueError("Retrieval weights must sum to one")
        return self


class EvaluationRunCreate(BaseModel):
    candidate_version: str = Field(min_length=1, max_length=80)
    candidate_weights: RetrievalWeightsInput
    retrieval_mode: Literal["lexical", "semantic", "hybrid"] = "lexical"
    k: int = Field(default=5, ge=1, le=20)


class EvaluationRunResponse(BaseModel):
    id: int
    dataset_id: int
    dataset_version: int
    baseline_version: str
    candidate_version: str
    metrics: dict[str, Any]
    status: Literal["completed", "failed"]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ImprovementProposalCreate(BaseModel):
    target_type: Literal["retrieval_strategy", "context_assembly", "workflow", "tool_selection", "planning"]
    baseline_version: str = Field(min_length=1, max_length=80)
    candidate_version: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=8, max_length=2000)
    proposed_change: dict[str, Any] = Field(max_length=32)
    evidence: dict[str, Any] = Field(max_length=32)
    evaluation_run_id: int | None = None

    @field_validator("proposed_change", "evidence")
    @classmethod
    def bounded_non_secret_json(cls, value: dict[str, Any]) -> dict[str, Any]:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(serialized.encode("utf-8")) > 16000:
            raise ValueError("Proposal JSON must be at most 16000 bytes")
        if re.search(r'"(?:password|secret|token|api[_-]?key|authorization|cookie)"\s*:', serialized, re.I):
            raise ValueError("Proposal JSON cannot contain credential fields")
        return value


class ImprovementProposalDecision(BaseModel):
    status: Literal["approved", "rejected", "withdrawn"]


class ImprovementProposalResponse(BaseModel):
    id: int
    target_type: str
    version: int
    baseline_version: str
    candidate_version: str
    reason: str
    proposed_change: dict[str, Any]
    evidence: dict[str, Any]
    evaluation_run_id: int | None
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RetrievalStrategyRollback(BaseModel):
    version_id: int = Field(gt=0)


class RetrievalStrategyResponse(BaseModel):
    version_id: int | None
    version: int | None
    weights: RetrievalWeightsInput
    mode: Literal["lexical", "semantic", "hybrid"] = "lexical"
    source_proposal_id: int | None = None
    baseline: bool = False


class RetrievalStrategyVersionResponse(RetrievalStrategyResponse):
    active: bool
