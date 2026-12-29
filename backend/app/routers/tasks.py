from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.planning import Goal, Task
from backend.app.models.user import User
from backend.app.schemas.planning import (
    TaskCreate,
    TaskPatch,
    TaskPriority,
    TaskResponse,
    TaskStatus,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity
from backend.app.services.notifications import create_notification_once
from backend.app.services.learning_signals import record_learning_signal

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _ensure_owned_goal(db: Session, goal_id: int, user_id: int) -> Goal:
    goal = db.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    return goal


@router.get("/", response_model=list[TaskResponse])
def list_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    goal_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(Task).where(Task.user_id == current_user.id)
    if status_filter is not None:
        stmt = stmt.where(Task.status == status_filter)
    if priority is not None:
        stmt = stmt.where(Task.priority == priority)
    if goal_id is not None:
        stmt = stmt.where(Task.goal_id == goal_id)

    stmt = stmt.order_by(Task.due_date.asc().nulls_last(), Task.id.desc()).offset(skip).limit(limit)

    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve tasks",
        )


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.goal_id is not None:
        _ensure_owned_goal(db, payload.goal_id, current_user.id)

    task = Task(
        user_id=current_user.id,
        goal_id=payload.goal_id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
    )
    try:
        db.add(task)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="tasks",
            action="created",
            entity_type="task",
            entity_id=task.id,
            summary=f"Created task '{task.title}'",
        )
        db.commit()
        db.refresh(task)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create task",
        )
    return task


@router.patch("/{task_id}", response_model=TaskResponse)
def patch_task(
    task_id: int,
    payload: TaskPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id).with_for_update()
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    for non_null_field in ("title", "status", "priority"):
        if non_null_field in update_data and update_data[non_null_field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{non_null_field}' cannot be null",
            )

    if "goal_id" in update_data and update_data["goal_id"] is not None:
        _ensure_owned_goal(db, update_data["goal_id"], current_user.id)

    previous_status = task.status
    for field, value in update_data.items():
        if field == "title" and isinstance(value, str):
            task.title = value.strip()
        elif field == "description" and isinstance(value, str):
            task.description = value.strip() or None
        else:
            setattr(task, field, value)

    action = (
        "completed"
        if task.status == "done" and previous_status != "done"
        else "updated"
    )
    try:
        activity = record_activity(
            db,
            user_id=current_user.id,
            module="tasks",
            action=action,
            entity_type="task",
            entity_id=task.id,
            summary=(
                f"Completed task '{task.title}'"
                if action == "completed"
                else f"Updated task '{task.title}'"
            ),
        )
        db.flush()
        if action == "completed":
            create_notification_once(
                db,
                user_id=current_user.id,
                event_key=f"activity:{activity.id}",
                event_type="task.completed",
            )
            record_learning_signal(
                db,
                user_id=current_user.id,
                signal_type="task_outcome",
                source_type="task",
                source_ref=str(activity.id),
                signal_key="task.completed",
                outcome="positive",
            )
        db.commit()
        db.refresh(task)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update task",
        )
    return task


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="tasks",
            action="deleted",
            entity_type="task",
            entity_id=task.id,
            summary=f"Deleted task '{task.title}'",
        )
        db.delete(task)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete task",
        )
    return {"message": "Task deleted successfully", "id": task_id}
