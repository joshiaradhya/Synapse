from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.knowledge import KnowledgeCollection, KnowledgeEntry
from backend.app.models.user import User
from backend.app.schemas.knowledge import (
    KnowledgeCollectionCreate,
    KnowledgeCollectionPatch,
    KnowledgeCollectionResponse,
    KnowledgeEntryCreate,
    KnowledgeEntryPatch,
    KnowledgeEntryResponse,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _ensure_owned_collection(
    db: Session,
    collection_id: int,
    user_id: int,
) -> KnowledgeCollection:
    collection = db.scalar(
        select(KnowledgeCollection).where(
            KnowledgeCollection.id == collection_id,
            KnowledgeCollection.user_id == user_id,
        )
    )
    if collection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection not found",
        )
    return collection


# ---------------- COLLECTIONS ----------------

@router.get("/collections", response_model=list[KnowledgeCollectionResponse])
def list_collections(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(KnowledgeCollection)
        .where(KnowledgeCollection.user_id == current_user.id)
        .order_by(KnowledgeCollection.name.asc(), KnowledgeCollection.id.asc())
        .offset(skip)
        .limit(limit)
    )
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve collections",
        )


@router.post(
    "/collections",
    response_model=KnowledgeCollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_collection(
    payload: KnowledgeCollectionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    collection = KnowledgeCollection(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
    )
    try:
        db.add(collection)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="created",
            entity_type="collection",
            entity_id=collection.id,
            summary=f"Created collection '{collection.name}'",
        )
        db.commit()
        db.refresh(collection)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create collection",
        )
    return collection


@router.patch("/collections/{collection_id}", response_model=KnowledgeCollectionResponse)
def patch_collection(
    collection_id: int,
    payload: KnowledgeCollectionPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    collection = _ensure_owned_collection(db, collection_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )
    if "name" in update_data and update_data["name"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Collection name cannot be null",
        )

    if "name" in update_data:
        collection.name = update_data["name"].strip()
    if "description" in update_data:
        desc = update_data["description"]
        collection.description = desc.strip() if isinstance(desc, str) and desc.strip() else None

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="updated",
            entity_type="collection",
            entity_id=collection.id,
            summary=f"Updated collection '{collection.name}'",
        )
        db.commit()
        db.refresh(collection)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update collection",
        )
    return collection


@router.delete("/collections/{collection_id}")
def delete_collection(
    collection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    collection = _ensure_owned_collection(db, collection_id, current_user.id)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="deleted",
            entity_type="collection",
            entity_id=collection.id,
            summary=f"Deleted collection '{collection.name}'",
        )
        db.delete(collection)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete collection",
        )
    return {"message": "Collection deleted successfully", "id": collection_id}


# ---------------- ENTRIES ----------------

@router.get("/entries", response_model=list[KnowledgeEntryResponse])
def list_entries(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    collection_id: int | None = Query(default=None),
    topic: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(KnowledgeEntry).where(KnowledgeEntry.user_id == current_user.id)

    if collection_id is not None:
        stmt = stmt.where(KnowledgeEntry.collection_id == collection_id)
    if topic:
        stmt = stmt.where(KnowledgeEntry.topic == topic)
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                KnowledgeEntry.title.ilike(pattern, escape="\\"),
                KnowledgeEntry.content.ilike(pattern, escape="\\"),
                KnowledgeEntry.topic.ilike(pattern, escape="\\"),
            )
        )

    stmt = (
        stmt.order_by(KnowledgeEntry.updated_at.desc(), KnowledgeEntry.id.desc())
        .offset(skip)
        .limit(limit)
    )
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve knowledge entries",
        )


@router.get("/entries/{entry_id}", response_model=KnowledgeEntryResponse)
def get_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = db.scalar(
        select(KnowledgeEntry).where(
            KnowledgeEntry.id == entry_id,
            KnowledgeEntry.user_id == current_user.id,
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge entry not found",
        )
    return entry


@router.post(
    "/entries",
    response_model=KnowledgeEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_entry(
    payload: KnowledgeEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.collection_id is not None:
        _ensure_owned_collection(db, payload.collection_id, current_user.id)

    entry = KnowledgeEntry(
        user_id=current_user.id,
        collection_id=payload.collection_id,
        title=payload.title.strip(),
        topic=payload.topic.strip() if payload.topic and payload.topic.strip() else None,
        content=payload.content,
        source_url=payload.source_url,
        source_label=payload.source_label.strip()
        if payload.source_label and payload.source_label.strip()
        else None,
    )
    try:
        db.add(entry)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="created",
            entity_type="entry",
            entity_id=entry.id,
            summary=f"Created knowledge entry '{entry.title}'",
        )
        db.commit()
        db.refresh(entry)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create knowledge entry",
        )
    return entry


@router.patch("/entries/{entry_id}", response_model=KnowledgeEntryResponse)
def patch_entry(
    entry_id: int,
    payload: KnowledgeEntryPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = db.scalar(
        select(KnowledgeEntry).where(
            KnowledgeEntry.id == entry_id,
            KnowledgeEntry.user_id == current_user.id,
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge entry not found",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    for non_null_field in ("title", "content"):
        if non_null_field in update_data and update_data[non_null_field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{non_null_field}' cannot be null",
            )

    if "collection_id" in update_data and update_data["collection_id"] is not None:
        _ensure_owned_collection(db, update_data["collection_id"], current_user.id)

    for field, value in update_data.items():
        if field in ("title", "topic", "source_label") and isinstance(value, str):
            stripped = value.strip()
            setattr(entry, field, stripped if stripped else (value if field == "title" else None))
        else:
            setattr(entry, field, value)

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="updated",
            entity_type="entry",
            entity_id=entry.id,
            summary=f"Updated knowledge entry '{entry.title}'",
        )
        db.commit()
        db.refresh(entry)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update knowledge entry",
        )
    return entry


@router.delete("/entries/{entry_id}")
def delete_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = db.scalar(
        select(KnowledgeEntry).where(
            KnowledgeEntry.id == entry_id,
            KnowledgeEntry.user_id == current_user.id,
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge entry not found",
        )

    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="knowledge",
            action="deleted",
            entity_type="entry",
            entity_id=entry.id,
            summary=f"Deleted knowledge entry '{entry.title}'",
        )
        db.delete(entry)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete knowledge entry",
        )
    return {"message": "Knowledge entry deleted successfully", "id": entry_id}
