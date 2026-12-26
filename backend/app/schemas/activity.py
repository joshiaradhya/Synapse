from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

ActivityModule = Literal[
    "memory",
    "knowledge",
    "tasks",
    "goals",
    "studio",
    "research",
    "learning",
    "integrations",
    "automations",
    "settings",
]
ActivityAction = Literal[
    "created",
    "updated",
    "archived",
    "restored",
    "deleted",
    "completed",
]


class ActivityEventResponse(BaseModel):
    id: int
    module: ActivityModule
    action: ActivityAction
    entity_type: str
    entity_id: int | None
    summary: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
