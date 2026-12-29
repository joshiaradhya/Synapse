from datetime import datetime, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.profile import UserProfile
from backend.app.models.user import User
from backend.app.models.workspace_ext import UserSettings
from backend.app.routers.auth import get_current_user
from backend.app.schemas.profile import UserProfilePatch, UserProfileResponse

router = APIRouter(prefix="/profile", tags=["Profile"])
MAX_AVATAR_BYTES = 2 * 1024 * 1024
_AVATAR_SIGNATURES = {
    "image/png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
    "image/webp": lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
}


def _profile_response(user: User, profile: UserProfile | None, settings_row: UserSettings | None) -> UserProfileResponse:
    return UserProfileResponse(
        email=user.email,
        display_name=settings_row.display_name if settings_row else None,
        username=profile.username if profile else None,
        bio=profile.bio if profile else None,
        language_code=profile.language_code if profile else "en",
        timezone=profile.timezone if profile else "UTC",
        country_code=profile.country_code if profile else None,
        date_format=profile.date_format if profile else "locale",
        time_format=profile.time_format if profile else "24h",
        account_created_at=user.created_at,
        account_status="active",
        google_connected=bool(user.google_sub),
        avatar_url="/api/profile/avatar" if profile and profile.avatar_data else None,
        avatar_updated_at=profile.avatar_updated_at if profile else None,
        updated_at=profile.updated_at if profile else None,
    )


@router.get("/", response_model=UserProfileResponse)
def get_profile(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile = db.get(UserProfile, current_user.id)
    settings_row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    return _profile_response(current_user, profile, settings_row)


@router.patch("/", response_model=UserProfileResponse)
def patch_profile(
    payload: UserProfilePatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.get(UserProfile, current_user.id)
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
    settings_row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    data = payload.model_dump(exclude_unset=True)
    display_name = data.pop("display_name", None)
    has_display_name = "display_name" in payload.model_fields_set
    date_format = data.pop("date_format", None)
    time_format = data.pop("time_format", None)
    if any(key in payload.model_fields_set and data.get(key) is None for key in ("language_code", "timezone")):
        raise HTTPException(status_code=422, detail="Language and time zone cannot be empty.")
    if ("date_format" in payload.model_fields_set and date_format is None) or ("time_format" in payload.model_fields_set and time_format is None):
        raise HTTPException(status_code=422, detail="Date and time formats cannot be empty.")
    if date_format is not None:
        profile.date_format = date_format
    if time_format is not None:
        profile.time_format = time_format
    if data:
        for key, value in data.items():
            if value is None and key in {"username", "bio", "country_code"}:
                setattr(profile, key, None)
            elif value is not None:
                setattr(profile, key, value.strip() if isinstance(value, str) else value)
    if has_display_name:
        if settings_row is None:
            settings_row = UserSettings(user_id=current_user.id)
            db.add(settings_row)
        if has_display_name:
            settings_row.display_name = display_name.strip() or None if display_name else None
    try:
        db.commit()
        db.refresh(current_user)
        db.refresh(profile)
        if settings_row is not None:
            db.refresh(settings_row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="The profile conflicts with an existing username or a simultaneous update. Refresh and try again.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save profile.") from exc
    return _profile_response(current_user, profile, settings_row)


@router.put("/avatar", response_model=UserProfileResponse)
async def upload_avatar(
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await image.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=413, detail="Profile images must be 2 MB or smaller.")
    media_type = next((kind for kind, check in _AVATAR_SIGNATURES.items() if check(data)), None)
    if media_type is None:
        raise HTTPException(status_code=415, detail="Use a PNG, JPEG, or WebP image.")
    profile = db.get(UserProfile, current_user.id)
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
    profile.avatar_data = data
    profile.avatar_media_type = media_type
    profile.avatar_updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(profile)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save profile image.") from exc
    settings_row = db.scalar(select(UserSettings).where(UserSettings.user_id == current_user.id))
    return _profile_response(current_user, profile, settings_row)


@router.get("/avatar")
def get_avatar(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile = db.get(UserProfile, current_user.id)
    if profile is None or profile.avatar_data is None or profile.avatar_media_type is None:
        raise HTTPException(status_code=404, detail="Profile image not found.")
    return StreamingResponse(
        BytesIO(profile.avatar_data), media_type=profile.avatar_media_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/avatar", status_code=status.HTTP_204_NO_CONTENT)
def delete_avatar(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile = db.get(UserProfile, current_user.id)
    if profile is not None:
        profile.avatar_data = None
        profile.avatar_media_type = None
        profile.avatar_updated_at = None
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(status_code=500, detail="Could not remove profile image.") from exc
    return None
