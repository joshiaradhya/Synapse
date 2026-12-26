from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.models.knowledge import KnowledgeEntry
from backend.app.models.learning import LearningLesson, LearningPath
from backend.app.models.planning import Goal
from backend.app.models.user import User
from backend.app.schemas.learning import (
    LearningLessonCreate,
    LearningLessonPatch,
    LearningLessonResponse,
    LearningPathCreate,
    LearningPathPatch,
    LearningPathResponse,
    LearningStatus,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity

router = APIRouter(prefix="/learning", tags=["Learning"])


def _ensure_goal(db: Session, goal_id: int | None, user_id: int) -> None:
    if goal_id is None:
        return
    goal = db.scalar(select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id))
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")


def _ensure_entry(db: Session, entry_id: int | None, user_id: int) -> None:
    if entry_id is None:
        return
    entry = db.scalar(
        select(KnowledgeEntry).where(
            KnowledgeEntry.id == entry_id, KnowledgeEntry.user_id == user_id
        )
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")


def _get_owned_path(db: Session, path_id: int, user_id: int) -> LearningPath:
    path = db.scalar(
        select(LearningPath)
        .options(selectinload(LearningPath.lessons))
        .where(LearningPath.id == path_id, LearningPath.user_id == user_id)
    )
    if path is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    return path


@router.get("/paths", response_model=list[LearningPathResponse])
def list_paths(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: LearningStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(LearningPath)
        .options(selectinload(LearningPath.lessons))
        .where(LearningPath.user_id == current_user.id)
    )
    if status_filter is not None:
        stmt = stmt.where(LearningPath.status == status_filter)
    stmt = stmt.order_by(LearningPath.updated_at.desc(), LearningPath.id.desc()).offset(skip).limit(limit)
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Could not retrieve learning paths")


@router.post("/paths", response_model=LearningPathResponse, status_code=status.HTTP_201_CREATED)
def create_path(
    payload: LearningPathCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_goal(db, payload.goal_id, current_user.id)
    path = LearningPath(
        user_id=current_user.id,
        title=payload.title.strip(),
        topic=payload.topic.strip() if payload.topic else None,
        description=payload.description,
        status=payload.status,
        goal_id=payload.goal_id,
    )
    try:
        db.add(path)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="created",
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"Created learning path '{path.title}'",
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not create learning path")
    return _get_owned_path(db, path.id, current_user.id)


@router.patch("/paths/{path_id}", response_model=LearningPathResponse)
def patch_path(
    path_id: int,
    payload: LearningPathPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    for non_null in ("title", "status"):
        if non_null in update_data and update_data[non_null] is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{non_null}' cannot be null")
    _ensure_goal(db, update_data.get("goal_id"), current_user.id)
    prev_status = path.status
    for k, v in update_data.items():
        if k == "title" and isinstance(v, str):
            path.title = v.strip()
        else:
            setattr(path, k, v)
    action = "completed" if path.status == "completed" and prev_status != "completed" else "updated"
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action=action,
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"{'Completed' if action == 'completed' else 'Updated'} learning path '{path.title}'",
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update learning path")
    return _get_owned_path(db, path.id, current_user.id)


@router.delete("/paths/{path_id}")
def delete_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="deleted",
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"Deleted learning path '{path.title}'",
        )
        db.delete(path)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete learning path")
    return {"message": "Learning path deleted successfully", "id": path_id}


@router.post("/paths/{path_id}/lessons", response_model=LearningLessonResponse, status_code=status.HTTP_201_CREATED)
def add_lesson(
    path_id: int,
    payload: LearningLessonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    _ensure_entry(db, payload.knowledge_entry_id, current_user.id)
    lesson = LearningLesson(
        user_id=current_user.id,
        path_id=path.id,
        title=payload.title.strip(),
        notes=payload.notes,
        position=payload.position,
        study_minutes=payload.study_minutes,
        knowledge_entry_id=payload.knowledge_entry_id,
    )
    try:
        db.add(lesson)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="created",
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"Added lesson '{lesson.title}'",
        )
        db.commit()
        db.refresh(lesson)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not add lesson")
    return lesson


@router.patch("/paths/{path_id}/lessons/{lesson_id}", response_model=LearningLessonResponse)
def patch_lesson(
    path_id: int,
    lesson_id: int,
    payload: LearningLessonPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_path(db, path_id, current_user.id)
    lesson = db.scalar(
        select(LearningLesson).where(
            LearningLesson.id == lesson_id,
            LearningLesson.path_id == path_id,
            LearningLesson.user_id == current_user.id,
        )
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    _ensure_entry(db, update_data.get("knowledge_entry_id"), current_user.id)
    was_done = lesson.is_completed
    for k, v in update_data.items():
        if k == "title" and isinstance(v, str):
            lesson.title = v.strip()
        elif v is None and k in ("title", "is_completed", "position", "study_minutes"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{k}' cannot be null")
        else:
            setattr(lesson, k, v)
    action = "completed" if lesson.is_completed and not was_done else "updated"
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action=action,
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"{'Completed' if action == 'completed' else 'Updated'} lesson '{lesson.title}'",
        )
        db.commit()
        db.refresh(lesson)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update lesson")
    return lesson


@router.delete("/paths/{path_id}/lessons/{lesson_id}")
def delete_lesson(
    path_id: int,
    lesson_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_path(db, path_id, current_user.id)
    lesson = db.scalar(
        select(LearningLesson).where(
            LearningLesson.id == lesson_id,
            LearningLesson.path_id == path_id,
            LearningLesson.user_id == current_user.id,
        )
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="deleted",
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"Deleted lesson '{lesson.title}'",
        )
        db.delete(lesson)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete lesson")
    return {"message": "Lesson deleted successfully", "id": lesson_id}
