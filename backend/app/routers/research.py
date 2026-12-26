from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.models.knowledge import KnowledgeCollection
from backend.app.models.memory import Memory
from backend.app.models.research import ResearchProject, ResearchSource
from backend.app.models.user import User
from backend.app.schemas.research import (
    ResearchProjectCreate,
    ResearchProjectDetail,
    ResearchProjectPatch,
    ResearchProjectSummary,
    ResearchSourceCreate,
    ResearchSourceResponse,
    ResearchStatus,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity

router = APIRouter(prefix="/research", tags=["Research"])


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _ensure_owned_links(
    db: Session,
    user_id: int,
    collection_id: int | None,
    memory_id: int | None,
) -> None:
    if collection_id is not None:
        col = db.scalar(
            select(KnowledgeCollection).where(
                KnowledgeCollection.id == collection_id,
                KnowledgeCollection.user_id == user_id,
            )
        )
        if col is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge collection not found",
            )
    if memory_id is not None:
        mem = db.scalar(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
        )
        if mem is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Memory not found",
            )


def _get_owned_project(db: Session, project_id: int, user_id: int, *, with_sources: bool = False) -> ResearchProject:
    stmt = select(ResearchProject).where(
        ResearchProject.id == project_id,
        ResearchProject.user_id == user_id,
    )
    if with_sources:
        stmt = stmt.options(selectinload(ResearchProject.sources))
    project = db.scalar(stmt)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research project not found",
        )
    return project


@router.get("/projects", response_model=list[ResearchProjectSummary])
def list_projects(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: ResearchStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(ResearchProject).where(ResearchProject.user_id == current_user.id)
    if status_filter is not None:
        stmt = stmt.where(ResearchProject.status == status_filter)
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                ResearchProject.title.ilike(pattern, escape="\\"),
                ResearchProject.question.ilike(pattern, escape="\\"),
                ResearchProject.notes.ilike(pattern, escape="\\"),
            )
        )
    stmt = stmt.order_by(ResearchProject.updated_at.desc(), ResearchProject.id.desc()).offset(skip).limit(limit)
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Could not retrieve research projects")


@router.get("/projects/{project_id}", response_model=ResearchProjectDetail)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _get_owned_project(db, project_id, current_user.id, with_sources=True)


@router.post("/projects", response_model=ResearchProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ResearchProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_owned_links(db, current_user.id, payload.knowledge_collection_id, payload.memory_id)
    project = ResearchProject(
        user_id=current_user.id,
        title=payload.title.strip(),
        question=payload.question.strip() if payload.question else None,
        notes=payload.notes,
        status=payload.status,
        progress=payload.progress,
        knowledge_collection_id=payload.knowledge_collection_id,
        memory_id=payload.memory_id,
    )
    try:
        db.add(project)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="research",
            action="created",
            entity_type="research_project",
            entity_id=project.id,
            summary=f"Created research project '{project.title}'",
        )
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not create research project")
    return _get_owned_project(db, project.id, current_user.id, with_sources=True)


@router.patch("/projects/{project_id}", response_model=ResearchProjectSummary)
def patch_project(
    project_id: int,
    payload: ResearchProjectPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _get_owned_project(db, project_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    for non_null in ("title", "status", "progress"):
        if non_null in update_data and update_data[non_null] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{non_null}' cannot be null",
            )

    _ensure_owned_links(
        db,
        current_user.id,
        update_data.get("knowledge_collection_id"),
        update_data.get("memory_id"),
    )

    prev_status = project.status
    for k, v in update_data.items():
        if k == "title" and isinstance(v, str):
            project.title = v.strip()
        elif k == "question" and isinstance(v, str):
            project.question = v.strip() or None
        else:
            setattr(project, k, v)

    action = "completed" if project.status == "completed" and prev_status != "completed" else "updated"
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="research",
            action=action,
            entity_type="research_project",
            entity_id=project.id,
            summary=f"{'Completed' if action == 'completed' else 'Updated'} research project '{project.title}'",
        )
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update research project")
    return project


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _get_owned_project(db, project_id, current_user.id)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="research",
            action="deleted",
            entity_type="research_project",
            entity_id=project.id,
            summary=f"Deleted research project '{project.title}'",
        )
        db.delete(project)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete research project")
    return {"message": "Research project deleted successfully", "id": project_id}


@router.post(
    "/projects/{project_id}/sources",
    response_model=ResearchSourceResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_source(
    project_id: int,
    payload: ResearchSourceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _get_owned_project(db, project_id, current_user.id)
    source = ResearchSource(
        user_id=current_user.id,
        project_id=project.id,
        title=payload.title.strip(),
        url=payload.url,
        author=payload.author.strip() if payload.author else None,
        source_type=payload.source_type,
        notes=payload.notes,
    )
    try:
        db.add(source)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="research",
            action="created",
            entity_type="research_source",
            entity_id=source.id,
            summary=f"Added source '{source.title}'",
        )
        db.commit()
        db.refresh(source)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not add source")
    return source


@router.delete("/projects/{project_id}/sources/{source_id}")
def delete_source(
    project_id: int,
    source_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_project(db, project_id, current_user.id)
    source = db.scalar(
        select(ResearchSource).where(
            ResearchSource.id == source_id,
            ResearchSource.project_id == project_id,
            ResearchSource.user_id == current_user.id,
        )
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="research",
            action="deleted",
            entity_type="research_source",
            entity_id=source.id,
            summary=f"Removed source '{source.title}'",
        )
        db.delete(source)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete source")
    return {"message": "Source deleted successfully", "id": source_id}
