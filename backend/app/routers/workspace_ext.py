from datetime import datetime, timezone
import base64
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models.activity import ActivityEvent
from backend.app.models.automation_execution import AutomationExecution, AutomationExecutionAttempt
from backend.app.models.knowledge import KnowledgeCollection, KnowledgeEntry
from backend.app.models.learning import LearningPath
from backend.app.models.memory import Memory
from backend.app.models.planning import Goal, Task
from backend.app.models.profile import UserProfile
from backend.app.models.research import ResearchProject
from backend.app.models.studio import StudioWorkspace
from backend.app.models.user import User
from backend.app.models.workspace_ext import Automation, IntegrationPreference, UserSettings
from backend.app.schemas.workspace_ext import (
    AutomationCreate,
    AutomationPatch,
    AutomationResponse,
    AutomationExecutionAccepted,
    AutomationExecutionAttemptResponse,
    AutomationExecutionDetail,
    AutomationExecutionHistory,
    AutomationExecutionListItem,
    IntegrationCatalogItem,
    IntegrationPreferencePatch,
    UserSettingsPatch,
    UserSettingsResponse,
)
from backend.app.security import get_current_user
from backend.app.observability import log_event
from backend.app.services.activity import record_activity
from backend.app.services.notifications import create_notification_once
from backend.app.services.learning_signals import record_learning_signal
from backend.app.services.mcp_registry import RegistryUnavailable, discover_servers
from backend.app.services.automation_actions import (
    AutomationActionError,
    build_action_snapshot,
    execute_action_snapshot,
)
from backend.app.services.automation_execution import (
    ExecutionErrorCategory,
    ExecutionServiceError,
    create_retry_execution,
    get_or_create_automation_execution,
)
from backend.app.services.automation_workers import lock_ready_worker
from backend.app.services.automation_history import (
    InvalidExecutionHistoryQuery,
    decode_history_cursor,
    encode_history_cursor,
    normalize_history_filters,
    safe_action_snapshot,
    safe_error_fields,
    safe_result_summary,
)

execution_logger = logging.getLogger("synapse.execution")

# ---------------- INTEGRATIONS (Catalog + honest status; no fake connections) ----------------

INTEGRATION_CATALOG: tuple[dict, ...] = (
    {
        "provider_key": "google_workspace",
        "name": "Google Workspace",
        "category": "Productivity",
        "description": "Not connected. A future Google Workspace authorization could let Synapse read selected Calendar events and Drive file details; it would not read document contents by default.",
        "permissions": ["read_calendar", "read_drive_metadata"],
        "status": "coming_soon",
    },
    {
        "provider_key": "arxiv",
        "name": "arXiv",
        "category": "Research",
        "description": "Not connected. A future public-paper search could help add citation details to a Research project; no papers are fetched from this catalog today.",
        "permissions": ["read_public_papers"],
        "status": "not_connected",
    },
    {
        "provider_key": "github",
        "name": "GitHub",
        "category": "Developer",
        "description": "Not connected. A future read-only connection could show repository and issue references alongside Tasks and Studio boards.",
        "permissions": ["read_repositories", "read_issues"],
        "status": "coming_soon",
    },
    {
        "provider_key": "postgres_mcp",
        "name": "PostgreSQL MCP",
        "category": "MCP",
        "description": "Not connected. A future read-only bridge could query approved database structure; it does not currently connect to a database.",
        "permissions": ["read_only_schema"],
        "status": "coming_soon",
    },
    {
        "provider_key": "calendar_ics",
        "name": "Calendar (ICS)",
        "category": "Productivity",
        "description": "Not connected. A future calendar import could display events beside deadlines and study plans; no schedule is currently synchronized.",
        "permissions": ["read_events"],
        "status": "not_connected",
    },
)

VALID_PROVIDER_KEYS = {item["provider_key"] for item in INTEGRATION_CATALOG}

integrations_router = APIRouter(prefix="/integrations", tags=["Integrations"])


@integrations_router.get("/mcp/discover")
def discover_mcp_registry_servers(
    search: str | None = Query(default=None, min_length=3, max_length=120),
    cursor: str | None = Query(default=None, max_length=2048),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
):
    # Discovery is read-only and public upstream data is always marked unverified.
    try:
        page = discover_servers(search=search, cursor=cursor, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except RegistryUnavailable:
        raise HTTPException(status_code=503, detail="MCP registry discovery is temporarily unavailable") from None
    return {"items": page.items, "next_cursor": page.next_cursor}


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
            create_notification_once(
                db,
                user_id=current_user.id,
                event_key=f"automation-manual:{automation.id}:{automation.run_sequence}",
                event_type="automation.succeeded",
            )
            record_learning_signal(
                db,
                user_id=current_user.id,
                signal_type="automation_outcome",
                source_type="automation_manual_run",
                source_ref=f"{automation.id}:{automation.run_sequence}",
                signal_key="automation.manual.succeeded",
                outcome="positive",
            )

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
        else:
            log_event(execution_logger, logging.INFO, "execution_accepted",
                      execution_id=str(execution.id), automation_id=str(automation_id),
                      execution_status="queued", trigger_type=execution.trigger_type,
                      definition_version=execution.definition_version)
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


def _execution_list_item(execution: AutomationExecution) -> AutomationExecutionListItem:
    category, summary = safe_error_fields(execution.error_category)
    return AutomationExecutionListItem(
        execution_id=str(execution.id), automation_id=execution.automation_id,
        status=execution.status, trigger_type=execution.trigger_type,
        definition_version=execution.definition_version, run_sequence=execution.run_sequence,
        triggered_at=execution.triggered_at, created_at=execution.created_at,
        started_at=execution.started_at, finished_at=execution.finished_at,
        attempt_count=execution.attempt_count, max_attempts=execution.max_attempts,
        retry_of_execution_id=str(execution.retry_of_execution_id) if execution.retry_of_execution_id else None,
        error_category=category, error_summary=summary,
    )


def _owned_execution(db: Session, *, automation_id: int, execution_id: int, user_id: int) -> AutomationExecution | None:
    return db.scalar(
        select(AutomationExecution).where(
            AutomationExecution.id == execution_id,
            AutomationExecution.automation_id == automation_id,
            AutomationExecution.user_id == user_id,
        )
    )


@automations_router.get("/executions", response_model=AutomationExecutionHistory)
def list_automation_executions(
    automation_id: int | None = None,
    execution_status: list[str] | None = Query(default=None, alias="status"),
    created_from: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        statuses, start, before = normalize_history_filters(
            automation_id=automation_id, statuses=execution_status,
            created_from=created_from, created_before=created_before,
        )
        position = decode_history_cursor(
            cursor, automation_id=automation_id, statuses=statuses, start=start, before=before
        ) if cursor is not None else None
    except InvalidExecutionHistoryQuery:
        return _execution_error(422, "invalid_history_query", "The execution history query is invalid.")

    filters = [AutomationExecution.user_id == current_user.id]
    if automation_id is not None:
        filters.append(AutomationExecution.automation_id == automation_id)
    if statuses:
        filters.append(AutomationExecution.status.in_(statuses))
    if start is not None:
        filters.append(AutomationExecution.created_at >= start)
    if before is not None:
        filters.append(AutomationExecution.created_at < before)
    if position is not None:
        created_at, execution_id = position
        filters.append(or_(
            AutomationExecution.created_at < created_at,
            and_(AutomationExecution.created_at == created_at, AutomationExecution.id < execution_id),
        ))
    rows = db.scalars(
        select(AutomationExecution).where(*filters)
        .order_by(AutomationExecution.created_at.desc(), AutomationExecution.id.desc())
        .limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = None
    if has_more and page:
        last = page[-1]
        next_cursor = encode_history_cursor(
            last.created_at, last.id, automation_id=automation_id, statuses=statuses,
            start=start, before=before,
        )
    return AutomationExecutionHistory(
        items=[_execution_list_item(item) for item in page], next_cursor=next_cursor
    )


@automations_router.get(
    "/{automation_id}/executions/{execution_id}", response_model=AutomationExecutionDetail
)
def get_automation_execution(
    automation_id: int,
    execution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    execution = _owned_execution(
        db, automation_id=automation_id, execution_id=execution_id, user_id=current_user.id
    )
    if execution is None:
        return _execution_error(404, "execution_unavailable", "The execution is unavailable.")
    latest_attempt = db.scalar(
        select(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id)
        .order_by(AutomationExecutionAttempt.attempt_number.desc())
        .limit(1)
    )
    retry_child = db.scalar(
        select(AutomationExecution.id).where(
            AutomationExecution.retry_of_execution_id == execution.id,
            AutomationExecution.automation_id == automation_id,
            AutomationExecution.user_id == current_user.id,
        )
    )
    category, summary = safe_error_fields(execution.error_category)
    detail = _execution_list_item(execution).model_dump()
    detail.update(error_category=category, error_summary=summary)
    return AutomationExecutionDetail(
        **detail,
        available_at=execution.available_at,
        automation_name_snapshot=execution.automation_name_snapshot,
        action_snapshot=safe_action_snapshot(execution.action_snapshot),
        result_summary=safe_result_summary(
            execution.action_snapshot, latest_attempt.result_summary if latest_attempt else None
        ),
        retry_execution_id=str(retry_child) if retry_child is not None else None,
    )


@automations_router.get(
    "/{automation_id}/executions/{execution_id}/attempts",
    response_model=list[AutomationExecutionAttemptResponse],
)
def list_automation_execution_attempts(
    automation_id: int,
    execution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    execution = _owned_execution(
        db, automation_id=automation_id, execution_id=execution_id, user_id=current_user.id
    )
    if execution is None:
        return _execution_error(404, "execution_unavailable", "The execution is unavailable.")
    attempts = db.scalars(
        select(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id)
        .order_by(AutomationExecutionAttempt.attempt_number.asc())
        .limit(execution.max_attempts)
    ).all()
    response_items = []
    for attempt in attempts:
        category, summary = safe_error_fields(attempt.error_category)
        response_items.append(AutomationExecutionAttemptResponse(
            attempt_id=str(attempt.id), attempt_number=attempt.attempt_number,
            status=attempt.status, started_at=attempt.started_at, finished_at=attempt.finished_at,
            error_category=category, error_summary=summary,
            result_summary=safe_result_summary(execution.action_snapshot, attempt.result_summary),
        ))
    return response_items


@automations_router.post(
    "/{automation_id}/executions/{execution_id}/cancel",
    response_model=AutomationExecutionDetail,
)
def cancel_automation_execution(
    automation_id: int,
    execution_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Worker claim/execution lock order is Automation -> Execution -> Attempt.
    automation = db.scalar(
        select(Automation).where(
            Automation.id == automation_id, Automation.user_id == current_user.id
        ).with_for_update()
    )
    execution = db.scalar(
        select(AutomationExecution).where(
            AutomationExecution.id == execution_id,
            AutomationExecution.automation_id == automation_id,
            AutomationExecution.user_id == current_user.id,
        ).with_for_update()
    ) if automation is not None else None
    if automation is None or execution is None:
        db.rollback()
        return _execution_error(404, "execution_unavailable", "The execution is unavailable.")
    if execution.status not in {"queued", "retrying"}:
        db.rollback()
        return _execution_error(409, "execution_conflict", "Only queued or retrying executions can be cancelled.")
    latest_attempt = db.scalar(
        select(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id)
        .order_by(AutomationExecutionAttempt.attempt_number.desc())
        .limit(1).with_for_update()
    )
    del latest_attempt
    try:
        from backend.app.services.automation_execution import validate_transition
        validate_transition(execution.status, "cancelled")
    except ExecutionServiceError:
        db.rollback()
        return _execution_error(409, "execution_conflict", "The execution cannot be cancelled.")
    now = datetime.now(timezone.utc)
    payload = {
        "error_category": "cancelled",
        "error_summary": "The automation execution was cancelled.",
    }
    execution.status = "cancelled"
    execution.cancel_requested_at = now
    execution.finished_at = now
    execution.error_category = payload["error_category"]
    execution.error_summary = payload["error_summary"]
    if automation.run_sequence == execution.run_sequence:
        automation.last_status = "cancelled"
        automation.last_run_at = execution.started_at or execution.triggered_at
    create_notification_once(
        db,
        user_id=current_user.id,
        event_key=f"automation-execution:{execution.id}:cancelled",
        event_type="automation.cancelled",
    )
    db.commit()
    db.refresh(execution)
    log_event(execution_logger, logging.INFO, "execution_cancelled", execution_id=str(execution.id),
              automation_id=str(automation_id), execution_status="cancelled", error_category="cancelled")
    return get_automation_execution(automation_id, execution_id, db, current_user)


@automations_router.post(
    "/{automation_id}/executions/{execution_id}/retry",
    response_model=AutomationExecutionAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_automation_execution(
    automation_id: int,
    execution_id: int,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        normalized_key = str(UUID(idempotency_key or ""))
    except (ValueError, AttributeError):
        return _execution_error(422, "invalid_idempotency_key", "A valid UUID Idempotency-Key header is required.")
    source = _owned_execution(
        db, automation_id=automation_id, execution_id=execution_id, user_id=current_user.id
    )
    if source is None:
        return _execution_error(404, "execution_unavailable", "The execution is unavailable.")
    replay = db.scalar(select(AutomationExecution).where(
        AutomationExecution.user_id == current_user.id,
        AutomationExecution.automation_id == automation_id,
        AutomationExecution.idempotency_key == normalized_key,
    ))
    if replay is not None:
        if replay.retry_of_execution_id != source.id:
            return _execution_error(409, "idempotency_conflict", "The idempotency key is already used for another execution.")
        response.status_code = 200
        response.headers["Idempotency-Replayed"] = "true"
        response.headers["Location"] = f"/automations/{automation_id}/executions/{replay.id}"
        return _execution_response(replay)
    if source.status != "failed":
        return _execution_error(409, "execution_conflict", "Only failed executions can be retried.")
    existing_child = db.scalar(select(AutomationExecution.id).where(
        AutomationExecution.retry_of_execution_id == source.id,
        AutomationExecution.user_id == current_user.id,
        AutomationExecution.automation_id == automation_id,
    ))
    if existing_child is not None:
        return _execution_error(409, "execution_conflict", "A retry has already been created for this execution.")
    snapshot = safe_action_snapshot(source.action_snapshot)
    if snapshot is None:
        return _execution_error(409, "unsupported_action", "The original action is not available.")
    worker = lock_ready_worker(
        db, snapshot["action_type"], stale_seconds=settings.worker_readiness_stale_seconds
    )
    if worker is None:
        replay = db.scalar(select(AutomationExecution).where(
            AutomationExecution.user_id == current_user.id,
            AutomationExecution.automation_id == automation_id,
            AutomationExecution.idempotency_key == normalized_key,
        ))
        if replay is not None and replay.retry_of_execution_id == source.id:
            response.status_code = 200
            response.headers["Idempotency-Replayed"] = "true"
            response.headers["Location"] = f"/automations/{automation_id}/executions/{replay.id}"
            return _execution_response(replay)
        db.rollback()
        return _execution_error(503, "worker_unavailable", "Durable automation execution is temporarily unavailable.")
    if snapshot["action_type"] not in (worker.supported_actions or []):
        db.rollback()
        return _execution_error(503, "worker_unavailable", "Durable automation execution is temporarily unavailable.")
    try:
        execution, replayed = create_retry_execution(
            db, user_id=current_user.id, automation_id=automation_id,
            source_execution_id=execution_id, idempotency_key=normalized_key,
        )
        if not replayed and execution.action_snapshot.get("action_type") not in (worker.supported_actions or []):
            db.rollback()
            return _execution_error(503, "worker_unavailable", "Durable automation execution is temporarily unavailable.")
        db.commit()
        db.refresh(execution)
        response.status_code = 200 if replayed else 202
        response.headers["Location"] = f"/automations/{automation_id}/executions/{execution.id}"
        if replayed:
            response.headers["Idempotency-Replayed"] = "true"
        else:
            log_event(execution_logger, logging.INFO, "execution_retry_accepted",
                      execution_id=str(execution.id), automation_id=str(automation_id),
                      execution_status="queued", retry_of_execution_id=str(execution_id))
        return _execution_response(execution)
    except ExecutionServiceError as exc:
        db.rollback()
        status_code = 404 if exc.category == ExecutionErrorCategory.AUTOMATION_UNAVAILABLE else 409
        category = "execution_unavailable" if status_code == 404 else exc.category.value
        return _execution_error(status_code, category, str(exc))
    except SQLAlchemyError:
        db.rollback()
        return _execution_error(503, "service_unavailable", "The service is temporarily unavailable.")


@automations_router.delete("/{automation_id}")
def delete_automation(
    automation_id: int,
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
    # The restrictive execution FK is intentional: deleting an automation
    # with durable history would destroy the history relationship. Serialize
    # against enqueue/manual runs with the same automation-row lock.
    has_execution_history = db.scalar(
        select(AutomationExecution.id)
        .where(AutomationExecution.automation_id == automation.id)
        .limit(1)
    )
    if has_execution_history is not None:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This automation has execution history and cannot be deleted. Disable it to prevent future runs.",
        )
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
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This automation has execution history and cannot be deleted. Disable it to prevent future runs.",
        ) from None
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
            default_landing_page="home",
            density="comfortable",
            accent_color="violet",
            font_scale=100,
            reduced_motion=False,
            high_contrast=False,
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
        if v is None and k not in ("display_name", "privacy_note"):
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
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export the authenticated user's own workspace records (never password hashes)."""
    response.headers["Cache-Control"] = "private, no-store"
    profile = db.get(UserProfile, current_user.id)
    settings_row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": {"id": current_user.id, "email": current_user.email},
        "profile": {
            "display_name": settings_row.display_name if settings_row else None,
            "username": profile.username if profile else None,
            "bio": profile.bio if profile else None,
            "language_code": profile.language_code if profile else "en",
            "timezone": profile.timezone if profile else "UTC",
            "country_code": profile.country_code if profile else None,
            "date_format": profile.date_format if profile else "locale",
            "time_format": profile.time_format if profile else "24h",
            "avatar_media_type": profile.avatar_media_type if profile else None,
            "avatar_base64": base64.b64encode(profile.avatar_data).decode("ascii") if profile and profile.avatar_data else None,
        },
        "settings": {
            "appearance": settings_row.appearance if settings_row else "dark",
            "notify_tasks": settings_row.notify_tasks if settings_row else True,
            "notify_automations": settings_row.notify_automations if settings_row else True,
            "density": settings_row.density if settings_row else "comfortable",
            "accent_color": settings_row.accent_color if settings_row else "violet",
            "font_scale": settings_row.font_scale if settings_row else 100,
            "reduced_motion": settings_row.reduced_motion if settings_row else False,
            "high_contrast": settings_row.high_contrast if settings_row else False,
            "default_landing_page": settings_row.default_landing_page if settings_row else "home",
        },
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
