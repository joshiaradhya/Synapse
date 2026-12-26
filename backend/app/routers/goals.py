from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.planning import Goal
from backend.app.models.user import User
from backend.app.schemas.planning import (
    GoalCreate,
    GoalPatch,
    GoalResponse,
    GoalStatus,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.get("/", response_model=list[GoalResponse])
def list_goals(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: GoalStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(Goal).where(Goal.user_id == current_user.id)
    if status_filter is not None:
        stmt = stmt.where(Goal.status == status_filter)
    stmt = stmt.order_by(Goal.target_date.asc().nulls_last(), Goal.id.desc()).offset(skip).limit(limit)

    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve goals",
        )


@router.get("/{goal_id}", response_model=GoalResponse)
def get_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = db.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == current_user.id)
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    return goal


@router.post("/", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = Goal(
        user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        status=payload.status,
        target_date=payload.target_date,
        progress=payload.progress,
    )
    try:
        db.add(goal)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="goals",
            action="created",
            entity_type="goal",
            entity_id=goal.id,
            summary=f"Created goal '{goal.title}'",
        )
        db.commit()
        db.refresh(goal)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create goal",
        )
    return goal


@router.patch("/{goal_id}", response_model=GoalResponse)
def patch_goal(
    goal_id: int,
    payload: GoalPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = db.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == current_user.id)
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    for non_null_field in ("title", "status", "progress"):
        if non_null_field in update_data and update_data[non_null_field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{non_null_field}' cannot be null",
            )

    previous_status = goal.status
    for field, value in update_data.items():
        if field == "title" and isinstance(value, str):
            goal.title = value.strip()
        elif field == "description" and isinstance(value, str):
            goal.description = value.strip() or None
        else:
            setattr(goal, field, value)

    action = (
        "completed"
        if goal.status == "completed" and previous_status != "completed"
        else "updated"
    )
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="goals",
            action=action,
            entity_type="goal",
            entity_id=goal.id,
            summary=(
                f"Completed goal '{goal.title}'"
                if action == "completed"
                else f"Updated goal '{goal.title}'"
            ),
        )
        db.commit()
        db.refresh(goal)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update goal",
        )
    return goal


@router.delete("/{goal_id}")
def delete_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = db.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == current_user.id)
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="goals",
            action="deleted",
            entity_type="goal",
            entity_id=goal.id,
            summary=f"Deleted goal '{goal.title}'",
        )
        db.delete(goal)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete goal",
        )
    return {"message": "Goal deleted successfully", "id": goal_id}
