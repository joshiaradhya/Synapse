
from fastapi import APIRouter, Depends, status, HTTPException, Query
from typing import Literal
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import get_db
from backend.app.config import settings
from backend.app.models.memory import Memory, MemoryConsolidation, MemoryConsolidationSource
from backend.app.models.user import User
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity
from backend.app.schemas.memory import (
    MemoryCreate,
    MemoryContextRequest,
    MemoryResponse,
    MemoryUpdate,
    MemoryPatch,
    MemoryConsolidationPreviewRequest,
    MemoryConsolidationCreate,
)
from backend.app.services.memory_retrieval import active_retrieval_strategy, assemble_context, retrieve_memories
from backend.app.services.memory_consolidation import analyze_memories
from backend.app.services.memory_retrieval import baseline_weights_for_mode
from backend.app.services.ai_providers import ProviderUnavailable, configured_embedding_provider
from backend.app.services.ai_gateway import metered_embedding_provider


router = APIRouter(
    prefix="/memory",
    tags=["Memory"]
)


@router.get("/retrieve")
def retrieve_relevant_memories(
    q: str = Query(min_length=2, max_length=4000),
    limit: int = Query(default=8, ge=1, le=20),
    mode: Literal["lexical", "semantic", "hybrid"] | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        strategy_id, active_weights, active_mode = active_retrieval_strategy(db, user_id=current_user.id)
        effective_mode = mode or active_mode
        weights = active_weights if effective_mode == active_mode and active_weights is not None else baseline_weights_for_mode(effective_mode)
        matches, latency_ms = retrieve_memories(
            db,
            user_id=current_user.id,
            query=q,
            limit=limit,
            weights=weights,
            mode=effective_mode,
            embedding_provider=metered_embedding_provider(
                db, current_user.id,
                configured_embedding_provider(settings.ollama_urls, settings.ollama_embedding_model),
                settings.ollama_embedding_model,
            ),
        )
    except ProviderUnavailable:
        raise HTTPException(status_code=503, detail="Configured semantic retrieval is unavailable") from None
    except (SQLAlchemyError, ValueError):
        raise HTTPException(status_code=503, detail="Memory retrieval is temporarily unavailable") from None
    return {
        "items": [{
            "memory": item.memory,
            "score": round(item.score, 4),
            "semantic_score": item.semantic_score,
            "matched_terms": list(item.matched_terms),
            "source_type": item.memory.source_type,
            "trust": "untrusted_context_not_instructions",
        } for item in matches],
        "retrieval": {"method": effective_mode, "strategy_version_id": strategy_id,
                      "candidate_limit": 100 if effective_mode != "lexical" else 500,
                      "latency_ms": round(latency_ms, 3)},
    }


@router.post("/context")
def assemble_memory_context(
    payload: MemoryContextRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        strategy_id, active_weights, active_mode = active_retrieval_strategy(db, user_id=current_user.id)
        effective_mode = payload.retrieval_mode or active_mode
        weights = active_weights if effective_mode == active_mode and active_weights is not None else baseline_weights_for_mode(effective_mode)
        matches, latency_ms = retrieve_memories(
            db,
            user_id=current_user.id,
            query=payload.request,
            limit=payload.limit,
            weights=weights,
            mode=effective_mode,
            embedding_provider=metered_embedding_provider(
                db, current_user.id,
                configured_embedding_provider(settings.ollama_urls, settings.ollama_embedding_model),
                settings.ollama_embedding_model,
            ),
        )
        result = assemble_context(
            request=payload.request,
            results=matches,
            context_budget_chars=payload.context_budget_chars,
        )
    except ProviderUnavailable:
        raise HTTPException(status_code=503, detail="Configured semantic retrieval is unavailable") from None
    except (SQLAlchemyError, ValueError):
        raise HTTPException(status_code=503, detail="Memory context is temporarily unavailable") from None
    result["retrieval"] = {"method": effective_mode, "strategy_version_id": strategy_id, "latency_ms": round(latency_ms, 3)}
    return result


@router.post("/consolidations/preview")
def preview_memory_consolidation(
    payload: MemoryConsolidationPreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = db.scalars(select(Memory).where(
        Memory.user_id == current_user.id,
        Memory.id.in_(payload.memory_ids),
    ).order_by(Memory.id)).all()
    if len(rows) != len(payload.memory_ids):
        raise HTTPException(status_code=404, detail="One or more memories were not found")
    return analyze_memories(rows)


@router.get("/consolidations")
def list_memory_consolidations(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = db.scalars(select(MemoryConsolidation).where(
        MemoryConsolidation.user_id == current_user.id,
    ).options(selectinload(MemoryConsolidation.source_links)).order_by(
        MemoryConsolidation.created_at.desc(), MemoryConsolidation.id.desc()).limit(limit)).all()
    return [{"id": row.id, "target_memory_id": row.target_memory_id,
             "source_memory_ids": sorted(link.memory_id for link in row.source_links),
             "created_at": row.created_at} for row in rows]


@router.post("/{target_memory_id}/consolidate")
def consolidate_memories(
    target_memory_id: int,
    payload: MemoryConsolidationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if target_memory_id in payload.source_memory_ids:
        raise HTTPException(status_code=422, detail="The target memory cannot also be a source")
    requested_ids = sorted([target_memory_id, *payload.source_memory_ids])
    try:
        rows = db.scalars(select(Memory).where(
            Memory.user_id == current_user.id,
            Memory.id.in_(requested_ids),
        ).order_by(Memory.id).with_for_update()).all()
        if len(rows) != len(requested_ids):
            raise HTTPException(status_code=404, detail="One or more memories were not found")
        by_id = {row.id: row for row in rows}
        target = by_id[target_memory_id]
        if target.is_archived:
            raise HTTPException(status_code=409, detail="An archived memory cannot be a consolidation target")
        source_ids = sorted(payload.source_memory_ids)
        db.flush()
        lineage = MemoryConsolidation(
            user_id=current_user.id,
            target_memory_id=target_memory_id,
        )
        db.add(lineage)
        db.flush()
        db.add_all(MemoryConsolidationSource(
            user_id=current_user.id, consolidation_id=lineage.id, memory_id=source_id,
        ) for source_id in source_ids)
        target.title = payload.title.strip()
        target.content = payload.content.strip()
        target.memory_kind = payload.memory_kind
        target.confidence = payload.confidence
        target.importance = payload.importance
        target.source_type = "user_correction"
        target.source_ref = f"memory_consolidation:{lineage.id}"
        for source_id in source_ids:
            by_id[source_id].is_archived = True
        record_activity(
            db, user_id=current_user.id, module="memory", action="consolidated",
            entity_type="memory", entity_id=target_memory_id,
            summary=f"Consolidated {len(source_ids) + 1} memories after user review",
        )
        db.commit()
        db.refresh(target)
        return {"memory": target, "consolidation_id": lineage.id, "archived_source_ids": source_ids}
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Memories could not be consolidated") from None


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
        user_id=current_user.id,
        memory_kind=memory.memory_kind,
        importance=memory.importance,
        source_type="explicit",
        confidence=1.0,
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
