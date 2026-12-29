"""Allowlisted, transaction-neutral automation action definitions.

Every action validates the persisted snapshot before it stages database effects.
Callers own the surrounding transaction so route and future worker callers can
commit action effects atomically with their respective execution state changes.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Literal, Mapping, Type

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from backend.app.models.planning import Task
from backend.app.models.workspace_ext import Automation
from backend.app.services.activity import record_activity


class AutomationActionError(ValueError):
    """Safe action configuration/availability error with no user payload details."""


class CreateTaskConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    action_type: Literal["create_task"]
    title: str = Field(min_length=1, max_length=140)


class RecordActivityConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    action_type: Literal["record_activity"]
    automation_name: str = Field(min_length=1, max_length=120)


ActionConfig = CreateTaskConfig | RecordActivityConfig
ActionExecutor = Callable[[Session, int, int, ActionConfig], dict[str, str]]


@dataclass(frozen=True)
class ActionDefinition:
    config_model: Type[BaseModel]
    snapshot_for_automation: Callable[[Automation], dict[str, str]]
    execute: ActionExecutor


def _task_snapshot(automation: Automation) -> dict[str, str]:
    title = automation.action_label or f"Follow-up: {automation.name}"
    return {"action_type": "create_task", "title": title[:140]}


def _activity_snapshot(automation: Automation) -> dict[str, str]:
    return {"action_type": "record_activity", "automation_name": automation.name}


def _execute_create_task(
    db: Session, user_id: int, automation_id: int, config: ActionConfig
) -> dict[str, str]:
    if not isinstance(config, CreateTaskConfig):
        raise AutomationActionError("Invalid automation action configuration")
    task = Task(user_id=user_id, title=config.title, status="todo", priority="medium")
    db.add(task)
    db.flush()
    record_activity(
        db,
        user_id=user_id,
        module="tasks",
        action="created",
        entity_type="task",
        entity_id=task.id,
        summary=f"Automation created task '{task.title}'",
    )
    return {"action_type": "create_task", "outcome": "created", "task_id": str(task.id)}


def _execute_record_activity(
    db: Session, user_id: int, automation_id: int, config: ActionConfig
) -> dict[str, str]:
    if not isinstance(config, RecordActivityConfig):
        raise AutomationActionError("Invalid automation action configuration")
    activity = record_activity(
        db,
        user_id=user_id,
        module="automations",
        action="completed",
        entity_type="automation",
        entity_id=automation_id,
        summary=f"Ran automation '{config.automation_name}'",
    )
    db.flush()
    return {"action_type": "record_activity", "outcome": "recorded", "activity_id": str(activity.id)}


ACTION_REGISTRY: Mapping[str, ActionDefinition] = MappingProxyType(
    {
        "create_task": ActionDefinition(
            config_model=CreateTaskConfig,
            snapshot_for_automation=_task_snapshot,
            execute=_execute_create_task,
        ),
        "record_activity": ActionDefinition(
            config_model=RecordActivityConfig,
            snapshot_for_automation=_activity_snapshot,
            execute=_execute_record_activity,
        ),
    }
)


def build_action_snapshot(automation: Automation) -> dict[str, str]:
    """Build a fresh, minimal immutable snapshot from an allowed definition."""
    definition = ACTION_REGISTRY.get(automation.action_type)
    if definition is None:
        raise AutomationActionError("Automation action is unavailable")
    raw_config = definition.snapshot_for_automation(automation)
    try:
        config = definition.config_model.model_validate(raw_config)
    except ValidationError:
        raise AutomationActionError("Automation action configuration is invalid") from None
    return config.model_dump(mode="json")


def validate_action_snapshot(snapshot: Mapping[str, Any]) -> tuple[ActionDefinition, ActionConfig]:
    """Validate stored JSON before either synchronous or future worker execution."""
    action_type = snapshot.get("action_type") if isinstance(snapshot, Mapping) else None
    definition = ACTION_REGISTRY.get(action_type) if isinstance(action_type, str) else None
    if definition is None:
        raise AutomationActionError("Automation action is unavailable")
    try:
        config = definition.config_model.model_validate(dict(snapshot))
    except (ValidationError, TypeError, ValueError):
        raise AutomationActionError("Automation action configuration is invalid") from None
    return definition, config


def execute_action_snapshot(
    db: Session,
    *,
    user_id: int,
    automation_id: int,
    snapshot: Mapping[str, Any],
) -> dict[str, str]:
    """Stage action effects without committing; the caller owns atomicity."""
    definition, config = validate_action_snapshot(snapshot)
    return definition.execute(db, user_id, automation_id, config)



