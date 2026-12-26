from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.activity import ActivityEvent
from backend.app.models.user import User
from backend.app.schemas.activity import (
    ActivityAction,
    ActivityEventResponse,
    ActivityModule,
)
from backend.app.security import get_current_user

router = APIRouter(prefix="/activity", tags=["Activity"])


# Append-only read interface — no write/delete endpoints exposed by design.
@router.get("/", response_model=list[ActivityEventResponse])
def list_activity_events(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    module: ActivityModule | None = Query(default=None),
    action: ActivityAction | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(ActivityEvent).where(ActivityEvent.user_id == current_user.id)
    if module is not None:
        stmt = stmt.where(ActivityEvent.module == module)
    if action is not None:
        stmt = stmt.where(ActivityEvent.action == action)

    stmt = (
        stmt.order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc())
        .offset(skip)
        .limit(limit)
    )
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve activity events",
        )
