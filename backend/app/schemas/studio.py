import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

StudioTemplate = Literal["blank", "flowchart", "mind_map", "architecture", "process"]

MAX_CANVAS_NODES = 500
MAX_CANVAS_EDGES = 1000
MAX_CANVAS_BYTES = 2 * 1024 * 1024  # 2 MiB serialized JSON limit


class CanvasViewport(BaseModel):
    x: float = 0.0
    y: float = 0.0
    zoom: float = Field(default=1.0, gt=0.05, le=8.0)


class CanvasDocument(BaseModel):
    nodes: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_CANVAS_NODES)
    edges: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_CANVAS_EDGES)
    viewport: CanvasViewport = Field(default_factory=CanvasViewport)

    @field_validator("nodes")
    @classmethod
    def validate_nodes(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for idx, node in enumerate(value):
            if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"]:
                raise ValueError(f"Node at index {idx} must include a non-empty string 'id'")
            pos = node.get("position")
            if (
                not isinstance(pos, dict)
                or not isinstance(pos.get("x"), (int, float))
                or not isinstance(pos.get("y"), (int, float))
            ):
                raise ValueError(f"Node '{node.get('id')}' must include numeric position.x and position.y")
        return value

    @field_validator("edges")
    @classmethod
    def validate_edges(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for idx, edge in enumerate(value):
            if (
                not isinstance(edge, dict)
                or not isinstance(edge.get("id"), str)
                or not isinstance(edge.get("source"), str)
                or not isinstance(edge.get("target"), str)
            ):
                raise ValueError(f"Edge at index {idx} must include string 'id', 'source', and 'target'")
        return value


def ensure_canvas_size_limit(doc: CanvasDocument) -> dict[str, Any]:
    dumped = doc.model_dump(mode="json")
    encoded = json.dumps(dumped, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_CANVAS_BYTES:
        raise ValueError("Canvas document exceeds the 2 MiB size limit")
    return dumped


class StudioWorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    template: StudioTemplate = "blank"
    canvas_data: CanvasDocument | None = None


class StudioWorkspacePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class StudioDocumentUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    canvas_data: CanvasDocument


class StudioWorkspaceSummary(BaseModel):
    id: int
    name: str
    description: str | None
    template: StudioTemplate
    version: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StudioWorkspaceDetail(StudioWorkspaceSummary):
    canvas_data: dict[str, Any]
