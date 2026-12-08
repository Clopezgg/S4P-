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
from app.models.project import Project
from app.models.real_estate import RealEstateProperty
from app.models.vehicle import VehicleProfile
from app.models.supplier import Supplier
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
    linked_entity_type: Literal["PROJECT", "PROPERTY", "VEHICLE", "CONTRACTOR"] | None = None
    linked_entity_id: uuid.UUID | None = None

    @field_validator("linked_entity_id")
    @classmethod
    def link_pair(cls, value, info):
        if (value is None) != (info.data.get("linked_entity_type") is None):
            raise ValueError("linkedEntityType y linkedEntityId deben enviarse juntos")
        return value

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
        linked_entity_type=task.linked_entity_type, linked_entity_id=task.linked_entity_id,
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
    if payload.linked_entity_id:
        models = {"PROJECT": Project, "PROPERTY": RealEstateProperty, "VEHICLE": VehicleProfile, "CONTRACTOR": Supplier}
        linked = db.get(models[payload.linked_entity_type], payload.linked_entity_id)
        if linked is None or linked.company_id != payload.company_id:
            raise HTTPException(422, "El expediente vinculado no pertenece a la compañía activa")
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
