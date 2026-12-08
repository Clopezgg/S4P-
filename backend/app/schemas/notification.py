import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.base import CamelModel


class NotificationResponse(CamelModel):
    id: uuid.UUID
    recipient_user_id: uuid.UUID
    type: str
    title: str
    body: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationPreferenceUpdate(CamelModel):
    in_app_enabled: bool = True
    task_reminders_enabled: bool = True
    obligation_reminders_enabled: bool = True
    reminder_days: int = Field(default=7, ge=0, le=90)


class NotificationPreferenceResponse(NotificationPreferenceUpdate):
    pass
