from fastapi import APIRouter, Depends, status, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import select

from backend.app.database import get_db
from backend.app.models.memory import Memory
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

@router.get("/", response_model=list[MemoryResponse])
def get_memories(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    category: str | None = None,
    db: Session = Depends(get_db)
):
    statement = select(Memory)

    if category:
        statement = statement.where(Memory.category == category)

    statement = (
        statement
        .order_by(Memory.id)
        .offset(skip)
        .limit(limit)
    )

    memories = db.scalars(statement).all()

    return memories

@router.post(
    "/",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_memory(
    memory: MemoryCreate,
    db: Session = Depends(get_db)
):
    new_memory = Memory(
        title=memory.title,
        content=memory.content,
        category=memory.category
    )

    try:
        db.add(new_memory)
        db.commit()
        db.refresh(new_memory)

    except Exception:
        db.rollback()
        raise

    return new_memory


@router.put("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: int,
    memory_data: MemoryUpdate,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")

    memory.title = memory_data.title
    memory.content = memory_data.content
    memory.category = memory_data.category

    db.commit()
    db.refresh(memory)

    return memory


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: int,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if not memory:
        raise HTTPException(
            status_code=404,
            detail="Memory not found"
        )

    try:
        db.delete(memory)

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Memory deleted successfully",
        "id": memory_id
    }

@router.patch("/{memory_id}", response_model=MemoryResponse)
def patch_memory(
    memory_id: int,
    memory_data: MemoryPatch,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if not memory:
        raise HTTPException(
            status_code=404,
            detail="Memory not found"
        )

    update_data = memory_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(memory, field, value)

    try:
        db.commit()
        db.refresh(memory)

    except Exception:
        db.rollback()
        raise

    return memory