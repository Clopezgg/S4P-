"""Private agenda API. State changes never touch accounting or treasury."""

import calendar
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.business_time import business_today
from app.models.personal_task import PersonalTask
from app.models.project import Project
from app.models.real_estate import RealEstateProperty
from app.models.supplier import Supplier
from app.models.vehicle import VehicleProfile
from app.schemas.base import CamelModel
from app.security.obligation_access import private_user
from app.services.permission_service import assert_company_access

router = APIRouter(prefix="/personal-tasks", tags=["personal-tasks"])


class TaskCreate(CamelModel):
    company_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200)
    context: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=4000)
    scope: Literal["PERSONAL", "BUSINESS", "THIRD_PARTY"] = "PERSONAL"
    priority: Literal["LOW", "NORMAL", "HIGH"] = "NORMAL"
    due_date: date | None = None
    recurrence: Literal["NONE", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"] = "NONE"
    linked_entity_type: Literal["PROJECT", "PROPERTY", "VEHICLE", "CONTRACTOR"] | None = None
    linked_entity_id: uuid.UUID | None = None

    @field_validator("linked_entity_id")
    @classmethod
    def link_pair(cls, value, info):
        if (value is None) != (info.data.get("linked_entity_type") is None):
            raise ValueError("linkedEntityType y linkedEntityId deben enviarse juntos")
        return value

    @field_validator("title", "context", "category", "notes", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class TaskResponse(TaskCreate):
    id: uuid.UUID
    status: str
    completed_date: date | None
    days_until_due: int | None
    generated_from_task_id: uuid.UUID | None


class TaskTransition(CamelModel):
    status: Literal["OPEN", "DONE", "ARCHIVED"]


def _response(task: PersonalTask) -> TaskResponse:
    return TaskResponse(
        id=task.id, company_id=task.company_id, title=task.title, context=task.context,
        category=task.category, notes=task.notes,
        scope=task.scope, priority=task.priority, due_date=task.due_date,
        recurrence=task.recurrence,
        linked_entity_type=task.linked_entity_type, linked_entity_id=task.linked_entity_id,
        status=task.status, completed_date=task.completed_date,
        days_until_due=(task.due_date - business_today()).days if task.due_date else None,
        generated_from_task_id=task.generated_from_task_id,
    )


def _assert_link(db: Session, payload: TaskCreate) -> None:
    if not payload.linked_entity_id:
        return
    models = {"PROJECT": Project, "PROPERTY": RealEstateProperty, "VEHICLE": VehicleProfile, "CONTRACTOR": Supplier}
    linked = db.get(models[payload.linked_entity_type], payload.linked_entity_id)
    if linked is None or linked.company_id != payload.company_id:
        raise HTTPException(422, "El expediente vinculado no pertenece a la compañía activa")


def _next_due(value: date, recurrence: str) -> date:
    if recurrence == "DAILY":
        return date.fromordinal(value.toordinal() + 1)
    if recurrence == "WEEKLY":
        return date.fromordinal(value.toordinal() + 7)
    if recurrence == "MONTHLY":
        year = value.year + (1 if value.month == 12 else 0)
        month = 1 if value.month == 12 else value.month + 1
        return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))
    year = value.year + 1
    return date(year, value.month, min(value.day, calendar.monthrange(year, value.month)[1]))


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    company_id: uuid.UUID = Query(alias="companyId"),
    status: Literal["OPEN", "DONE", "ARCHIVED"] | None = None,
    priority: Literal["LOW", "NORMAL", "HIGH"] | None = None,
    search: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db), current=Depends(private_user),
):
    user, _roles = current
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=company_id)
    stmt = select(PersonalTask).where(
        PersonalTask.owner_user_id == user.id, PersonalTask.company_id == company_id,
    )
    if status:
        stmt = stmt.where(PersonalTask.status == status)
    if priority:
        stmt = stmt.where(PersonalTask.priority == priority)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(PersonalTask.title.ilike(pattern), PersonalTask.context.ilike(pattern), PersonalTask.notes.ilike(pattern)))
    rows = db.scalars(stmt.order_by(PersonalTask.due_date.asc().nullslast(), PersonalTask.created_at.desc())).all()
    return [_response(row) for row in rows]


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db), current=Depends(private_user)):
    user, _roles = current
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=payload.company_id)
    _assert_link(db, payload)
    row = PersonalTask(**payload.model_dump(), owner_user_id=user.id, status="OPEN")
    db.add(row)
    db.flush()
    result = _response(row)
    db.commit()
    return result


@router.put("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: uuid.UUID, payload: TaskCreate,
    db: Session = Depends(get_db), current=Depends(private_user),
):
    user, _roles = current
    row = db.scalar(select(PersonalTask).where(
        PersonalTask.id == task_id, PersonalTask.owner_user_id == user.id,
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Pendiente no encontrado")
    assert_company_access(db, user_id=user.id, resource="core.company", action="read", company_id=row.company_id)
    if row.status == "ARCHIVED":
        raise HTTPException(409, "Un pendiente archivado no se puede editar")
    if payload.company_id != row.company_id:
        raise HTTPException(422, "No se puede mover el pendiente a otra compañía")
    _assert_link(db, payload)
    for field, value in payload.model_dump().items():
        setattr(row, field, value)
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
            if row.recurrence != "NONE" and row.due_date is not None:
                successor = db.scalar(select(PersonalTask).where(PersonalTask.generated_from_task_id == row.id))
                if successor is None:
                    successor = PersonalTask(
                        owner_user_id=row.owner_user_id, company_id=row.company_id,
                        title=row.title, context=row.context, category=row.category, notes=row.notes,
                        linked_entity_type=row.linked_entity_type, linked_entity_id=row.linked_entity_id,
                        scope=row.scope, priority=row.priority, due_date=_next_due(row.due_date, row.recurrence),
                        recurrence=row.recurrence, status="OPEN", generated_from_task_id=row.id,
                    )
                    db.add(successor)
        elif payload.status == "OPEN":
            row.completed_date = None
    result = _response(row)
    db.commit()
    return result
