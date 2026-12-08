"""Private agenda API. State changes never touch accounting or treasury."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.business_time import business_today
from app.models.personal_task import PersonalTask
from app.schemas.base import CamelModel
from app.security.obligation_access import private_user
from app.services.permission_service import assert_company_access

router = APIRouter(prefix="/personal-tasks", tags=["personal-tasks"])


class TaskCreate(CamelModel):
    company_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200)
    context: str | None = Field(default=None, max_length=200)
    scope: Literal["PERSONAL", "BUSINESS", "THIRD_PARTY"] = "PERSONAL"
    priority: Literal["LOW", "NORMAL", "HIGH"] = "NORMAL"
    due_date: date | None = None

    @field_validator("title", "context", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class TaskResponse(TaskCreate):
    id: uuid.UUID
    status: str
    completed_date: date | None
    days_until_due: int | None


class TaskTransition(CamelModel):
    status: Literal["OPEN", "DONE", "ARCHIVED"]


def _response(task: PersonalTask) -> TaskResponse:
    return TaskResponse(
        id=task.id, company_id=task.company_id, title=task.title, context=task.context,
        scope=task.scope, priority=task.priority, due_date=task.due_date,
        status=task.status, completed_date=task.completed_date,
        days_until_due=(task.due_date - business_today()).days if task.due_date else None,
    )


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db), current=Depends(private_user),
):
    user, _roles = current
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=company_id)
    rows = db.scalars(select(PersonalTask).where(
        PersonalTask.owner_user_id == user.id, PersonalTask.company_id == company_id,
    ).order_by(PersonalTask.created_at.desc())).all()
    return [_response(row) for row in rows]


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db), current=Depends(private_user)):
    user, _roles = current
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=payload.company_id)
    row = PersonalTask(**payload.model_dump(), owner_user_id=user.id, status="OPEN")
    db.add(row)
    db.flush()
    result = _response(row)
    db.commit()
    return result


@router.patch("/{task_id}/status", response_model=TaskResponse)
def transition_task(
    task_id: uuid.UUID, payload: TaskTransition,
    db: Session = Depends(get_db), current=Depends(private_user),
):
    user, _roles = current
    row = db.scalar(select(PersonalTask).where(
        PersonalTask.id == task_id, PersonalTask.owner_user_id == user.id,
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Pendiente no encontrado")
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=row.company_id)
    if row.status == "ARCHIVED" and payload.status != "ARCHIVED":
        raise HTTPException(409, "Un pendiente archivado no se puede reabrir")
    if row.status != payload.status:
        row.status = payload.status
        if payload.status == "DONE":
            row.completed_date = business_today()
        elif payload.status == "OPEN":
            row.completed_date = None
    result = _response(row)
    db.commit()
    return result
