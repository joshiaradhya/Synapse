from datetime import datetime

from pydantic import BaseModel


class NotificationResponse(BaseModel):
    id: int
    event_type: str
    event_version: int
    title: str
    summary: str
    target_path: str
    created_at: datetime
    read_at: datetime | None

    model_config = {"from_attributes": True}


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    unread_count: int


class NotificationReadAllResponse(BaseModel):
    updated_count: int
