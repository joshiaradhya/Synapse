from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AutomationTrigger = Literal[
    "manual",
    "memory_created",
    "task_completed",
    "knowledge_created",
    "schedule_planned",
]
AutomationAction = Literal["create_task", "record_activity", "notify_planned"]
AppearanceMode = Literal["dark", "light", "system"]
DateFormat = Literal["locale", "mdy", "dmy", "ymd"]
TimeFormat = Literal["12h", "24h"]
Density = Literal["comfortable", "compact"]
AccentColor = Literal["violet", "blue", "teal", "amber"]
LandingPage = Literal["home", "tasks-goals", "research", "learning", "automations"]


class AutomationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    trigger_type: AutomationTrigger = "manual"
    action_type: AutomationAction = "record_activity"
    action_label: str | None = Field(default=None, max_length=180)
    is_enabled: bool = True


class AutomationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    trigger_type: AutomationTrigger | None = None
    action_type: AutomationAction | None = None
    action_label: str | None = Field(default=None, max_length=180)
    is_enabled: bool | None = None


class AutomationResponse(BaseModel):
    id: int
    name: str
    description: str | None
    trigger_type: AutomationTrigger
    action_type: AutomationAction
    action_label: str | None
    is_enabled: bool
    last_status: str | None
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AutomationExecutionAccepted(BaseModel):
    execution_id: str
    automation_id: int
    status: str
    trigger_type: Literal["manual"]
    definition_version: int
    triggered_at: datetime
    created_at: datetime
    available_at: datetime
    attempt_count: int
    max_attempts: int


ExecutionStatus = Literal["queued", "running", "retrying", "succeeded", "failed", "cancelled"]
AttemptStatus = Literal["running", "succeeded", "retrying", "failed", "abandoned"]


class AutomationExecutionListItem(BaseModel):
    execution_id: str
    automation_id: int
    status: ExecutionStatus
    trigger_type: str
    definition_version: int
    run_sequence: int
    triggered_at: datetime
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    attempt_count: int
    max_attempts: int
    retry_of_execution_id: str | None
    error_category: str | None
    error_summary: str | None


class AutomationExecutionDetail(AutomationExecutionListItem):
    available_at: datetime
    automation_name_snapshot: str | None
    action_snapshot: dict[str, str] | None
    result_summary: dict[str, str] | None
    retry_execution_id: str | None


class AutomationExecutionHistory(BaseModel):
    items: list[AutomationExecutionListItem]
    next_cursor: str | None


class AutomationExecutionAttemptResponse(BaseModel):
    attempt_id: str
    attempt_number: int
    status: AttemptStatus
    started_at: datetime
    finished_at: datetime | None
    error_category: str | None
    error_summary: str | None
    result_summary: dict[str, str] | None


class IntegrationCatalogItem(BaseModel):
    provider_key: str
    name: str
    category: str
    description: str
    permissions: list[str]
    status: Literal["not_connected", "coming_soon"]
    is_pinned: bool
    notes: str | None


class IntegrationPreferencePatch(BaseModel):
    is_pinned: bool | None = None
    notes: str | None = Field(default=None, max_length=240)


class UserSettingsPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    appearance: AppearanceMode | None = None
    notify_tasks: bool | None = None
    notify_automations: bool | None = None
    memory_auto_context: bool | None = None
    privacy_note: str | None = Field(default=None, max_length=1000)
    default_landing_page: LandingPage | None = None
    density: Density | None = None
    accent_color: AccentColor | None = None
    font_scale: Literal[90, 100, 110, 125] | None = None
    reduced_motion: bool | None = None
    high_contrast: bool | None = None


class UserSettingsResponse(BaseModel):
    display_name: str | None
    appearance: AppearanceMode
    notify_tasks: bool
    notify_automations: bool
    memory_auto_context: bool
    privacy_note: str | None
    default_landing_page: LandingPage = "home"
    density: Density = "comfortable"
    accent_color: AccentColor = "violet"
    font_scale: Literal[90, 100, 110, 125] = 100
    reduced_motion: bool = False
    high_contrast: bool = False
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
