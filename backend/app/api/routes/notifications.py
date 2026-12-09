import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.domain.errors import NotAuthorizedError
from app.models.notification import NotificationPreference
from app.repositories import notification_repository
from app.schemas.notification import (
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
)

"""Notifications API (Track G / Platform, NXR-REQ-0092). A `Notification`
pertenece a `recipient_user_id`, no a una compañía -- por eso, a diferencia
de las demás rutas de este codebase, NO llama a `assert_company_access`;
la propiedad se verifica directo contra el usuario autenticado
(`current`), mismo patrón que un recurso "propio" del usuario."""

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _preference_response(row: NotificationPreference | None) -> NotificationPreferenceResponse:
    return NotificationPreferenceResponse(
        in_app_enabled=True if row is None else row.in_app_enabled,
        task_reminders_enabled=True if row is None else row.task_reminders_enabled,
        obligation_reminders_enabled=True if row is None else row.obligation_reminders_enabled,
        reminder_days=7 if row is None else row.reminder_days,
    )


@router.get("/preferences", response_model=NotificationPreferenceResponse)
def get_notification_preferences(
    db: Session = Depends(get_db), current=Depends(get_current_user),
) -> NotificationPreferenceResponse:
    user, _roles = current
    return _preference_response(db.get(NotificationPreference, user.id))


@router.put("/preferences", response_model=NotificationPreferenceResponse)
def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    db: Session = Depends(get_db), current=Depends(get_current_user),
) -> NotificationPreferenceResponse:
    user, _roles = current
    values = payload.model_dump()
    statement = insert(NotificationPreference).values(user_id=user.id, **values).on_conflict_do_update(
        index_elements=[NotificationPreference.user_id], set_={**values, "updated_at": func.now()}
    ).returning(NotificationPreference)
    row = db.execute(statement).scalar_one()
    db.commit()
    return _preference_response(row)


@router.get("", response_model=list[NotificationResponse])
def list_my_notifications(
    unread_only: bool = Query(default=False, alias="unreadOnly"),
    db: Session = Depends(get_db),
    current=Depends(get_current_user),
) -> list[NotificationResponse]:
    user, _roles = current
    preferences = db.get(NotificationPreference, user.id)
    if preferences is not None and not preferences.in_app_enabled:
        return []
    rows = notification_repository.list_for_user(db, user_id=user.id, unread_only=unread_only)
    return [NotificationResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    current=Depends(get_current_user),
) -> NotificationResponse:
    user, _roles = current
    row = notification_repository.get(db, notification_id=notification_id)
    if row.recipient_user_id != user.id:
        raise NotAuthorizedError("No puede marcar como leída una notificación de otro usuario")
    updated = notification_repository.mark_read(db, notification_id=notification_id)
    db.commit()
    return NotificationResponse.model_validate(updated, from_attributes=True)
