
from fastapi import APIRouter, Depends, status, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import get_db
from backend.app.models.memory import Memory
from backend.app.models.user import User
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity
from backend.app.schemas.memory import (
    MemoryCreate,
    MemoryResponse,
    MemoryUpdate,
    MemoryPatch
)


router = APIRouter(
    prefix="/memory",
    tags=["Memory"]
)


# GET — Retrieve current user's memories
@router.get("/", response_model=list[MemoryResponse])
def get_memories(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    category: str | None = Query(default=None),
    is_archived: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    statement = select(Memory).where(
        Memory.user_id == current_user.id
    )

    if category:
        statement = statement.where(
            Memory.category == category
        )

    if is_archived is not None:
        statement = statement.where(
            Memory.is_archived == is_archived
        )

    statement = (
        statement
        .order_by(Memory.id)
        .offset(skip)
        .limit(limit)
    )

    try:
        memories = db.scalars(statement).all()
        return memories

    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve memories"
        )


# GET — Retrieve a single memory owned by current user
@router.get("/{memory_id}", response_model=MemoryResponse)
def get_memory(
    memory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        memory = db.scalar(
            select(Memory).where(
                Memory.id == memory_id,
                Memory.user_id == current_user.id
            )
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve memory"
        )

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )

    return memory


# POST — Create a memory
@router.post(
    "/",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_memory(
    memory: MemoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_memory = Memory(
        title=memory.title,
        content=memory.content,
        category=memory.category,
        user_id=current_user.id
    )

    try:
        db.add(new_memory)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="memory",
            action="created",
            entity_type="memory",
            entity_id=new_memory.id,
            summary=f"Created memory '{new_memory.title}'",
        )
        db.commit()
        db.refresh(new_memory)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create memory"
        )

    return new_memory


# PUT — Completely update a memory
@router.put("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: int,
    memory_data: MemoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    memory = db.scalar(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.user_id == current_user.id
        )
    )

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )

    memory.title = memory_data.title
    memory.content = memory_data.content
    memory.category = memory_data.category

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="memory",
            action="updated",
            entity_type="memory",
            entity_id=memory.id,
            summary=f"Updated memory '{memory.title}'",
        )
        db.commit()
        db.refresh(memory)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update memory"
        )

    return memory


# DELETE — Delete a memory
@router.delete("/{memory_id}")
def delete_memory(
    memory_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    memory = db.scalar(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.user_id == current_user.id
        )
    )

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="memory",
            action="deleted",
            entity_type="memory",
            entity_id=memory.id,
            summary=f"Deleted memory '{memory.title}'",
        )
        db.delete(memory)
        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete memory"
        )

    return {
        "message": "Memory deleted successfully",
        "id": memory_id
    }


# PATCH — Partially update a memory
@router.patch("/{memory_id}", response_model=MemoryResponse)
def patch_memory(
    memory_id: int,
    memory_data: MemoryPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    memory = db.scalar(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.user_id == current_user.id
        )
    )

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )

    update_data = memory_data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update"
        )

    if any(value is None for value in update_data.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Memory fields cannot be null"
        )

    was_archived = memory.is_archived
    for field, value in update_data.items():
        setattr(memory, field, value)

    if "is_archived" in update_data and memory.is_archived != was_archived:
        action = "archived" if memory.is_archived else "restored"
        summary = (
            f"Archived memory '{memory.title}'"
            if memory.is_archived
            else f"Restored memory '{memory.title}'"
        )
    else:
        action = "updated"
        summary = f"Updated memory '{memory.title}'"

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="memory",
            action=action,
            entity_type="memory",
            entity_id=memory.id,
            summary=summary,
        )
        db.commit()
        db.refresh(memory)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not partially update memory"
        )

    return memory
