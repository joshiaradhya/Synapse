from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models.activity import ActivityEvent
from backend.app.models.automation_execution import AutomationExecution
from backend.app.models.knowledge import KnowledgeCollection, KnowledgeEntry
from backend.app.models.learning import LearningPath
from backend.app.models.memory import Memory
from backend.app.models.planning import Goal, Task
from backend.app.models.research import ResearchProject
from backend.app.models.studio import StudioWorkspace
from backend.app.models.user import User
from backend.app.models.workspace_ext import Automation, IntegrationPreference, UserSettings
from backend.app.schemas.workspace_ext import (
    AutomationCreate,
    AutomationPatch,
    AutomationResponse,
    AutomationExecutionAccepted,
    IntegrationCatalogItem,
    IntegrationPreferencePatch,
    UserSettingsPatch,
    UserSettingsResponse,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity
from backend.app.services.automation_actions import (
    AutomationActionError,
    build_action_snapshot,
    execute_action_snapshot,
)
from backend.app.services.automation_execution import (
    ExecutionErrorCategory,
    ExecutionServiceError,
    get_or_create_automation_execution,
)
from backend.app.services.automation_workers import lock_ready_worker

# ---------------- INTEGRATIONS (Catalog + honest status; no fake connections) ----------------

INTEGRATION_CATALOG: tuple[dict, ...] = (
    {
        "provider_key": "google_workspace",
        "name": "Google Workspace",
        "category": "Productivity",
        "description": "Planned OAuth connection for Drive, Calendar, and Docs references.",
        "permissions": ["read_calendar", "read_drive_metadata"],
        "status": "coming_soon",
    },
    {
        "provider_key": "arxiv",
        "name": "arXiv",
        "category": "Research",
        "description": "Planned scholarly paper lookup to import metadata into Research projects.",
        "permissions": ["read_public_papers"],
        "status": "not_connected",
    },
    {
        "provider_key": "github",
        "name": "GitHub",
        "category": "Developer",
        "description": "Planned repository and issue references linked to Tasks and Studio.",
        "permissions": ["read_repositories", "read_issues"],
        "status": "coming_soon",
    },
    {
        "provider_key": "postgres_mcp",
        "name": "PostgreSQL MCP",
        "category": "MCP",
        "description": "Planned Model Context Protocol bridge for read-only structured queries.",
        "permissions": ["read_only_schema"],
        "status": "coming_soon",
    },
    {
        "provider_key": "calendar_ics",
        "name": "Calendar (ICS)",
        "category": "Productivity",
        "description": "Planned read-only schedule sync for deadlines and study sessions.",
        "permissions": ["read_events"],
        "status": "not_connected",
    },
)

VALID_PROVIDER_KEYS = {item["provider_key"] for item in INTEGRATION_CATALOG}

integrations_router = APIRouter(prefix="/integrations", tags=["Integrations"])


@integrations_router.get("/", response_model=list[IntegrationCatalogItem])
def list_integrations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    prefs = db.scalars(
        select(IntegrationPreference).where(IntegrationPreference.user_id == current_user.id)
    ).all()
    pref_map = {p.provider_key: p for p in prefs}
    return [
        IntegrationCatalogItem(
            provider_key=item["provider_key"],
            name=item["name"],
            category=item["category"],
            description=item["description"],
            permissions=item["permissions"],
            status=item["status"],
            is_pinned=pref_map[item["provider_key"]].is_pinned
            if item["provider_key"] in pref_map
            else False,
            notes=pref_map[item["provider_key"]].notes
            if item["provider_key"] in pref_map
            else None,
        )
        for item in INTEGRATION_CATALOG
    ]


@integrations_router.patch("/{provider_key}", response_model=IntegrationCatalogItem)
def update_integration_preference(
    provider_key: str,
    payload: IntegrationPreferencePatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if provider_key not in VALID_PROVIDER_KEYS:
        raise HTTPException(status_code=404, detail="Integration provider not found")
    catalog_item = next(i for i in INTEGRATION_CATALOG if i["provider_key"] == provider_key)
    pref = db.scalar(
        select(IntegrationPreference).where(
            IntegrationPreference.user_id == current_user.id,
            IntegrationPreference.provider_key == provider_key,
        )
    )
    if pref is None:
        pref = IntegrationPreference(
            user_id=current_user.id,
            provider_key=provider_key,
            status=catalog_item["status"],
        )
        db.add(pref)

    data = payload.model_dump(exclude_unset=True)
    if "is_pinned" in data and data["is_pinned"] is not None:
        pref.is_pinned = data["is_pinned"]
    if "notes" in data:
        pref.notes = data["notes"].strip() if isinstance(data["notes"], str) and data["notes"].strip() else None

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="integrations",
            action="updated",
            entity_type="integration_preference",
            entity_id=None,
            summary=f"Updated integration preference for '{catalog_item['name']}'",
        )
        db.commit()
        db.refresh(pref)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update integration preference")

    return IntegrationCatalogItem(
        **catalog_item,
        is_pinned=pref.is_pinned,
        notes=pref.notes,
    )


# ---------------- AUTOMATIONS (Validated rule definitions; no arbitrary code / fake scheduler) ----------------

automations_router = APIRouter(prefix="/automations", tags=["Automations"])


@automations_router.get("/", response_model=list[AutomationResponse])
def list_automations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(Automation)
        .where(Automation.user_id == current_user.id)
        .order_by(Automation.updated_at.desc(), Automation.id.desc())
        .offset(skip)
        .limit(limit)
    )
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Could not retrieve automations")


@automations_router.post("/", response_model=AutomationResponse, status_code=status.HTTP_201_CREATED)
def create_automation(
    payload: AutomationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    automation = Automation(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        trigger_type=payload.trigger_type,
        action_type=payload.action_type,
        action_label=payload.action_label.strip() if payload.action_label else None,
        is_enabled=payload.is_enabled,
        last_status="configured_not_scheduled",
    )
    try:
        db.add(automation)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="automations",
            action="created",
            entity_type="automation",
            entity_id=automation.id,
            summary=f"Created automation '{automation.name}'",
        )
        db.commit()
        db.refresh(automation)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not create automation")
    return automation


@automations_router.patch("/{automation_id}", response_model=AutomationResponse)
def patch_automation(
    automation_id: int,
    payload: AutomationPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    automation = db.scalar(
        select(Automation).where(
            Automation.id == automation_id, Automation.user_id == current_user.id
        ).with_for_update()
    )
    if automation is None:
        raise HTTPException(status_code=404, detail="Automation not found")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    semantic_fields = {"name", "trigger_type", "action_type", "action_label"}
    if any(
        key in semantic_fields and getattr(automation, key) != value
        for key, value in data.items()
    ):
        automation.definition_version += 1
    for k, v in data.items():
        if v is None and k in ("name", "trigger_type", "action_type", "is_enabled"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{k}' cannot be null")
        setattr(automation, k, v.strip() if isinstance(v, str) and k in ("name", "description", "action_label") else v)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="automations",
            action="updated",
            entity_type="automation",
            entity_id=automation.id,
            summary=f"Updated automation '{automation.name}'",
        )
        db.commit()
        db.refresh(automation)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update automation")
    return automation


@automations_router.post("/{automation_id}/run", response_model=AutomationResponse)
def run_automation_manually(
    automation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Safely executes only built-in declarative actions (never arbitrary user code)."""
    automation = db.scalar(
        select(Automation).where(
            Automation.id == automation_id, Automation.user_id == current_user.id
        ).with_for_update()
    )
    if automation is None:
        raise HTTPException(status_code=404, detail="Automation not found")
    if not automation.is_enabled:
        raise HTTPException(status_code=400, detail="Automation is disabled")
    if automation.trigger_type != "manual":
        raise HTTPException(
            status_code=409,
            detail="This trigger is planned and cannot be run until its event or scheduler is implemented",
        )

    try:
        automation.run_sequence += 1
        automation.last_run_at = datetime.now(timezone.utc)
        if automation.action_type == "notify_planned":
            # Preserve the existing synchronous API result while keeping this
            # planned, unavailable action out of the executable registry.
            automation.last_status = "skipped_not_connected"
        else:
            snapshot = build_action_snapshot(automation)
            execute_action_snapshot(
                db,
                user_id=current_user.id,
                automation_id=automation.id,
                snapshot=snapshot,
            )
            automation.last_status = "completed"

        # Flush task/activity and automation status before the one commit. A
        # failure anywhere in the action transaction rolls back all three.
        db.flush()
        db.refresh(automation)
        db.commit()
    except AutomationActionError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Automation action is unavailable") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not run automation")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not run automation") from None
    return automation


def _execution_error(status_code: int, category: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error_category": category, "detail": detail},
    )


def _execution_response(execution: AutomationExecution) -> AutomationExecutionAccepted:
    return AutomationExecutionAccepted(
        execution_id=str(execution.id),
        automation_id=execution.automation_id,
        status=execution.status,
        trigger_type="manual",
        definition_version=execution.definition_version,
        triggered_at=execution.triggered_at,
        created_at=execution.created_at,
        available_at=execution.available_at,
        attempt_count=execution.attempt_count,
        max_attempts=execution.max_attempts,
    )


@automations_router.post(
    "/{automation_id}/executions",
    response_model=AutomationExecutionAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def enqueue_automation_execution(
    automation_id: int,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Accept one durable run only when a compatible worker is ready."""
    if await request.body():
        return _execution_error(422, "invalid_request", "The execution request body must be empty.")
    try:
        parsed_key = UUID(idempotency_key or "")
    except (ValueError, AttributeError):
        return _execution_error(
            422, "invalid_idempotency_key", "A valid UUID Idempotency-Key header is required."
        )
    normalized_key = str(parsed_key)

    def find_replay() -> AutomationExecution | None:
        return db.scalar(
            select(AutomationExecution).where(
                AutomationExecution.user_id == current_user.id,
                AutomationExecution.automation_id == automation_id,
                AutomationExecution.idempotency_key == normalized_key,
            )
        )

    try:
        existing = find_replay()
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            response.headers["Idempotency-Replayed"] = "true"
            response.headers["Location"] = f"/automations/{automation_id}/executions/{existing.id}"
            return _execution_response(existing)

        automation = db.scalar(
            select(Automation).where(
                Automation.id == automation_id,
                Automation.user_id == current_user.id,
            )
        )
        if automation is None:
            return _execution_error(404, "automation_unavailable", "The automation is unavailable.")
        if not automation.is_enabled:
            return _execution_error(409, "automation_disabled", "The automation is disabled.")
        if automation.trigger_type != "manual":
            return _execution_error(409, "unsupported_trigger", "This automation trigger is not available.")
        try:
            snapshot = build_action_snapshot(automation)
        except AutomationActionError:
            return _execution_error(409, "unsupported_action", "This automation action is not available.")

        worker = lock_ready_worker(
            db,
            snapshot["action_type"],
            stale_seconds=settings.worker_readiness_stale_seconds,
        )
        if worker is None:
            # A concurrent request may have committed the same intent while this
            # request was checking readiness. Replays never require a live worker.
            existing = find_replay()
            if existing is not None:
                response.status_code = status.HTTP_200_OK
                response.headers["Idempotency-Replayed"] = "true"
                response.headers["Location"] = f"/automations/{automation_id}/executions/{existing.id}"
                return _execution_response(existing)
            db.rollback()
            return _execution_error(
                503, "worker_unavailable", "Durable automation execution is temporarily unavailable."
            )

        execution, replayed = get_or_create_automation_execution(
            db,
            user_id=current_user.id,
            automation_id=automation_id,
            idempotency_key=normalized_key,
        )
        # The initial definition read is intentionally nonlocking so the
        # readiness row can be locked first. The execution service then locks
        # and revalidates the automation definition. A concurrent edit may
        # therefore change the snapshot's action after readiness was checked;
        # fail closed instead of accepting work no ready worker can execute.
        if not replayed and execution.action_snapshot.get("action_type") not in (
            worker.supported_actions or []
        ):
            db.rollback()
            return _execution_error(
                503, "worker_unavailable", "Durable automation execution is temporarily unavailable."
            )
        db.commit()
        db.refresh(execution)
        response.status_code = status.HTTP_200_OK if replayed else status.HTTP_202_ACCEPTED
        response.headers["Location"] = f"/automations/{automation_id}/executions/{execution.id}"
        if replayed:
            response.headers["Idempotency-Replayed"] = "true"
        return _execution_response(execution)
    except ExecutionServiceError as exc:
        db.rollback()
        if exc.category == ExecutionErrorCategory.AUTOMATION_UNAVAILABLE:
            return _execution_error(404, "automation_unavailable", "The automation is unavailable.")
        if exc.category == ExecutionErrorCategory.AUTOMATION_DISABLED:
            return _execution_error(409, "automation_disabled", "The automation is disabled.")
        if exc.category == ExecutionErrorCategory.UNSUPPORTED_TRIGGER:
            return _execution_error(409, "unsupported_trigger", "This automation trigger is not available.")
        if exc.category == ExecutionErrorCategory.UNSUPPORTED_ACTION:
            return _execution_error(409, "unsupported_action", "This automation action is not available.")
        return _execution_error(422, "invalid_request", "The execution request is invalid.")
    except SQLAlchemyError:
        db.rollback()
        return _execution_error(503, "service_unavailable", "The service is temporarily unavailable.")
    except Exception:
        db.rollback()
        return _execution_error(500, "internal_error", "The request could not be completed.")


@automations_router.delete("/{automation_id}")
def delete_automation(
    automation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    automation = db.scalar(
        select(Automation).where(
            Automation.id == automation_id, Automation.user_id == current_user.id
        )
    )
    if automation is None:
        raise HTTPException(status_code=404, detail="Automation not found")
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="automations",
            action="deleted",
            entity_type="automation",
            entity_id=automation.id,
            summary=f"Deleted automation '{automation.name}'",
        )
        db.delete(automation)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete automation")
    return {"message": "Automation deleted successfully", "id": automation_id}


# ---------------- SETTINGS (Preferences + JSON data export) ----------------

settings_router = APIRouter(prefix="/settings", tags=["Settings"])


@settings_router.get("/", response_model=UserSettingsResponse)
def get_user_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    if row is None:
        return UserSettingsResponse(
            display_name=None,
            appearance="dark",
            notify_tasks=True,
            notify_automations=True,
            memory_auto_context=True,
            privacy_note=None,
            updated_at=None,
        )
    return row


@settings_router.patch("/", response_model=UserSettingsResponse)
def patch_user_settings(
    payload: UserSettingsPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    if row is None:
        row = UserSettings(user_id=current_user.id)
        db.add(row)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is None and k in ("appearance", "notify_tasks", "notify_automations", "memory_auto_context"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{k}' cannot be null")
        if k in ("display_name", "privacy_note") and isinstance(v, str):
            setattr(row, k, v.strip() or None)
        else:
            setattr(row, k, v)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="settings",
            action="updated",
            entity_type="user_settings",
            entity_id=None,
            summary="Updated workspace preferences",
        )
        db.commit()
        db.refresh(row)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save settings")
    return row


@settings_router.get("/export")
def export_user_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export the authenticated user's own workspace records (never password hashes)."""
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": {"id": current_user.id, "email": current_user.email},
        "memories": [
            {
                "id": m.id,
                "title": m.title,
                "content": m.content,
                "category": m.category,
                "is_archived": m.is_archived,
                "created_at": m.created_at.isoformat(),
            }
            for m in db.scalars(select(Memory).where(Memory.user_id == current_user.id)).all()
        ],
        "knowledge_collections": [
            {"id": c.id, "name": c.name, "description": c.description}
            for c in db.scalars(
                select(KnowledgeCollection).where(KnowledgeCollection.user_id == current_user.id)
            ).all()
        ],
        "knowledge_entries": [
            {"id": e.id, "collection_id": e.collection_id, "title": e.title, "topic": e.topic, "content": e.content, "source_url": e.source_url}
            for e in db.scalars(
                select(KnowledgeEntry).where(KnowledgeEntry.user_id == current_user.id)
            ).all()
        ],
        "goals": [
            {"id": g.id, "title": g.title, "status": g.status, "progress": g.progress}
            for g in db.scalars(select(Goal).where(Goal.user_id == current_user.id)).all()
        ],
        "tasks": [
            {"id": t.id, "goal_id": t.goal_id, "title": t.title, "status": t.status, "priority": t.priority}
            for t in db.scalars(select(Task).where(Task.user_id == current_user.id)).all()
        ],
        "research_projects": [
            {"id": r.id, "title": r.title, "status": r.status, "progress": r.progress, "question": r.question}
            for r in db.scalars(
                select(ResearchProject).where(ResearchProject.user_id == current_user.id)
            ).all()
        ],
        "learning_paths": [
            {"id": p.id, "title": p.title, "status": p.status, "topic": p.topic}
            for p in db.scalars(
                select(LearningPath).where(LearningPath.user_id == current_user.id)
            ).all()
        ],
        "studio_workspaces": [
            {"id": w.id, "name": w.name, "template": w.template, "version": w.version, "canvas_data": w.canvas_data}
            for w in db.scalars(
                select(StudioWorkspace).where(StudioWorkspace.user_id == current_user.id)
            ).all()
        ],
        "recent_activity": [
            {"id": a.id, "module": a.module, "action": a.action, "summary": a.summary, "created_at": a.created_at.isoformat()}
            for a in db.scalars(
                select(ActivityEvent)
                .where(ActivityEvent.user_id == current_user.id)
                .order_by(ActivityEvent.created_at.desc())
                .limit(200)
            ).all()
        ],
    }
