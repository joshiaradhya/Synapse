from copy import deepcopy

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.studio import StudioWorkspace
from backend.app.models.user import User
from backend.app.schemas.studio import (
    CanvasDocument,
    StudioDocumentUpdate,
    StudioWorkspaceCreate,
    StudioWorkspaceDetail,
    StudioWorkspacePatch,
    StudioWorkspaceSummary,
    ensure_canvas_size_limit,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity

router = APIRouter(prefix="/studio", tags=["Studio"])


def _get_owned_workspace(db: Session, workspace_id: int, user_id: int) -> StudioWorkspace:
    workspace = db.scalar(
        select(StudioWorkspace).where(
            StudioWorkspace.id == workspace_id,
            StudioWorkspace.user_id == user_id,
        )
    )
    if workspace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    return workspace


def _serialize_canvas_or_422(doc: CanvasDocument) -> dict:
    try:
        return ensure_canvas_size_limit(doc)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )


@router.get("/workspaces", response_model=list[StudioWorkspaceSummary])
def list_workspaces(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(StudioWorkspace)
        .where(StudioWorkspace.user_id == current_user.id)
        .order_by(StudioWorkspace.updated_at.desc(), StudioWorkspace.id.desc())
        .offset(skip)
        .limit(limit)
    )
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve workspaces",
        )


@router.post(
    "/workspaces",
    response_model=StudioWorkspaceDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace(
    payload: StudioWorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    canvas_dict = (
        _serialize_canvas_or_422(payload.canvas_data)
        if payload.canvas_data is not None
        else CanvasDocument().model_dump(mode="json")
    )

    workspace = StudioWorkspace(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description and payload.description.strip() else None,
        template=payload.template,
        version=1,
        canvas_data=canvas_dict,
    )
    try:
        db.add(workspace)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="studio",
            action="created",
            entity_type="workspace",
            entity_id=workspace.id,
            summary=f"Created Studio workspace '{workspace.name}'",
        )
        db.commit()
        db.refresh(workspace)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create workspace",
        )
    return workspace


@router.get("/workspaces/{workspace_id}", response_model=StudioWorkspaceDetail)
def get_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _get_owned_workspace(db, workspace_id, current_user.id)


@router.patch("/workspaces/{workspace_id}", response_model=StudioWorkspaceSummary)
def patch_workspace(
    workspace_id: int,
    payload: StudioWorkspacePatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    workspace = _get_owned_workspace(db, workspace_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )
    if "name" in update_data and update_data["name"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Workspace name cannot be null",
        )

    if "name" in update_data:
        workspace.name = update_data["name"].strip()
    if "description" in update_data:
        desc = update_data["description"]
        workspace.description = desc.strip() if isinstance(desc, str) and desc.strip() else None

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="studio",
            action="updated",
            entity_type="workspace",
            entity_id=workspace.id,
            summary=f"Updated Studio workspace '{workspace.name}'",
        )
        db.commit()
        db.refresh(workspace)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update workspace",
        )
    return workspace


@router.post(
    "/workspaces/{workspace_id}/duplicate",
    response_model=StudioWorkspaceDetail,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    source = _get_owned_workspace(db, workspace_id, current_user.id)
    copy_name = f"{source.name} (Copy)"
    if len(copy_name) > 120:
        copy_name = f"{source.name[:113]} (Copy)"

    clone = StudioWorkspace(
        user_id=current_user.id,
        name=copy_name,
        description=source.description,
        template=source.template,
        version=1,
        canvas_data=deepcopy(source.canvas_data),
    )
    try:
        db.add(clone)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="studio",
            action="created",
            entity_type="workspace",
            entity_id=clone.id,
            summary=f"Duplicated Studio workspace '{source.name}'",
        )
        db.commit()
        db.refresh(clone)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not duplicate workspace",
        )
    return clone


@router.put("/workspaces/{workspace_id}/document", response_model=StudioWorkspaceDetail)
def save_workspace_document(
    workspace_id: int,
    payload: StudioDocumentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    workspace = _get_owned_workspace(db, workspace_id, current_user.id)

    if workspace.version != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Workspace has been modified elsewhere. Reload to avoid overwriting newer changes.",
                "current_version": workspace.version,
            },
        )

    workspace.canvas_data = _serialize_canvas_or_422(payload.canvas_data)
    workspace.version += 1

    try:
        db.commit()
        db.refresh(workspace)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save workspace document",
        )
    return workspace


@router.delete("/workspaces/{workspace_id}")
def delete_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    workspace = _get_owned_workspace(db, workspace_id, current_user.id)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="studio",
            action="deleted",
            entity_type="workspace",
            entity_id=workspace.id,
            summary=f"Deleted Studio workspace '{workspace.name}'",
        )
        db.delete(workspace)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete workspace",
        )
    return {"message": "Workspace deleted successfully", "id": workspace_id}
