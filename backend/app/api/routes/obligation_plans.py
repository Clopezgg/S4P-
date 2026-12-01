"""Owner-private recurring obligations. External settlements are NOT ledger postings."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.deps_correlation import get_correlation_id
from app.core.business_time import business_today
from app.models.currency import Currency
from app.models.obligation import (
    ObligationPlan,
    ObligationSettlement,
    ObligationSettlementReversal,
)
from app.schemas.base import CamelModel
from app.services import audit_service
from app.services import obligation_schedule_service as schedule
from app.services.permission_service import assert_company_access

router = APIRouter(prefix="/obligation-plans", tags=["obligation-plans"])


class PlanCreate(CamelModel):
    company_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200)
    payee: str | None = Field(default=None, max_length=200)
    category: str
    scope: str
    currency_code: str = Field(min_length=3, max_length=3)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    recurrence: str
    first_due_date: date
    due_day: int = Field(ge=1, le=31)
    last_due_date: date | None = None

    @field_validator("category")
    @classmethod
    def category_valid(cls, value: str) -> str:
        if value not in ("LAND", "CONTRACTOR", "MATERIAL", "VEHICLE", "GENERAL", "OTHER"):
            raise ValueError("Categoría inválida")
        return value

    @field_validator("scope")
    @classmethod
    def scope_valid(cls, value: str) -> str:
        if value not in ("PERSONAL", "BUSINESS", "THIRD_PARTY"):
            raise ValueError("Ámbito inválido")
        return value

    @field_validator("recurrence")
    @classmethod
    def recurrence_valid(cls, value: str) -> str:
        if value not in ("ONCE", "MONTHLY"):
            raise ValueError("Periodicidad inválida")
        return value

    @field_validator("currency_code")
    @classmethod
    def currency_upper(cls, value: str) -> str:
        return value.upper()


class PlanResponse(CamelModel):
    id: uuid.UUID
    title: str
    payee: str | None
    category: str
    scope: str
    currency_code: str
    amount: Decimal
    recurrence: str
    first_due_date: date
    due_day: int
    last_due_date: date | None
    status: str


class SettlementCreate(CamelModel):
    occurrence_due_date: date
    payment_date: date
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    reference: str = Field(min_length=3, max_length=160)


class SettlementReversalCreate(CamelModel):
    reason: str = Field(min_length=3, max_length=200)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class SettlementResponse(CamelModel):
    id: uuid.UUID
    plan_id: uuid.UUID
    occurrence_due_date: date
    payment_date: date
    amount: Decimal
    reference: str
    accounting_status: str = "UNPOSTED_MANUAL"
    reversed_at: datetime | None = None
    reversal_reason: str | None = None


def _settlement_response(
    settlement: ObligationSettlement, reversal: ObligationSettlementReversal | None = None,
) -> SettlementResponse:
    response = SettlementResponse.model_validate(settlement, from_attributes=True)
    if reversal is not None:
        response.reversed_at = reversal.created_at
        response.reversal_reason = reversal.reason
    return response


def _owner(db: Session, plan_id: uuid.UUID, user_id: uuid.UUID) -> ObligationPlan:
    plan = db.get(ObligationPlan, plan_id)
    if plan is None or plan.owner_user_id != user_id:
        raise HTTPException(404, "Compromiso no encontrado")
    return plan


@router.get("", response_model=list[PlanResponse])
def list_plans(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db), current=Depends(get_current_user),
):
    user, _ = current
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read", company_id=company_id
    )
    plans = db.execute(select(ObligationPlan).where(
        ObligationPlan.company_id == company_id,
        ObligationPlan.owner_user_id == user.id,
    ).order_by(ObligationPlan.created_at.desc())).scalars().all()
    return [PlanResponse.model_validate(plan, from_attributes=True) for plan in plans]


@router.post("", response_model=PlanResponse, status_code=201)
def create_plan(
    payload: PlanCreate, db: Session = Depends(get_db),
    current=Depends(get_current_user),
    correlation_id: str = Depends(get_correlation_id),
):
    user, _ = current
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read",
        company_id=payload.company_id
    )
    if db.get(Currency, payload.currency_code) is None:
        raise HTTPException(422, "Moneda no configurada")
    if payload.last_due_date is not None and payload.last_due_date < payload.first_due_date:
        raise HTTPException(422, "La última cuota no puede ser anterior a la primera")
    if payload.recurrence == "ONCE" and payload.due_day != payload.first_due_date.day:
        raise HTTPException(422, "El día de pago debe coincidir con la fecha de la cuota única")
    if payload.recurrence == "MONTHLY":
        expected_first = schedule.due_in_month(
            payload.first_due_date.year, payload.first_due_date.month, payload.due_day
        )
        if expected_first != payload.first_due_date:
            raise HTTPException(422, "La primera fecha no corresponde al día de pago")
    plan = ObligationPlan(**payload.model_dump(), owner_user_id=user.id, status="ACTIVE")
    db.add(plan)
    db.flush()
    audit_service.record(
        db, actor_user_id=user.id, action="obligation.plan.create",
        entity_type="obligation.plan", entity_id=plan.id,
        company_id=plan.company_id, project_id=None, before=None,
        after={"title": plan.title, "scope": plan.scope, "amount": str(plan.amount),
               "recurrence": plan.recurrence}, correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(plan)
    return PlanResponse.model_validate(plan, from_attributes=True)


@router.get("/{plan_id}/settlements", response_model=list[SettlementResponse])
def list_settlements(
    plan_id: uuid.UUID, db: Session = Depends(get_db),
    current=Depends(get_current_user),
):
    user, _ = current
    plan = _owner(db, plan_id, user.id)
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read", company_id=plan.company_id
    )
    rows = db.execute(
        select(ObligationSettlement, ObligationSettlementReversal)
        .outerjoin(ObligationSettlementReversal,
                   ObligationSettlementReversal.settlement_id == ObligationSettlement.id)
        .where(ObligationSettlement.plan_id == plan.id)
        .order_by(ObligationSettlement.payment_date.desc(), ObligationSettlement.id)
    ).all()
    return [_settlement_response(settlement, reversal) for settlement, reversal in rows]


@router.post("/{plan_id}/settlements", response_model=SettlementResponse, status_code=201)
def record_external_settlement(
    plan_id: uuid.UUID, payload: SettlementCreate,
    db: Session = Depends(get_db), current=Depends(get_current_user),
    correlation_id: str = Depends(get_correlation_id),
):
    user, _ = current
    # Lock the plan row to serialize all payments for a particular installment.
    plan = db.execute(select(ObligationPlan).where(
        ObligationPlan.id == plan_id,
        ObligationPlan.owner_user_id == user.id,
    ).with_for_update()).scalar_one_or_none()
    if plan is None:
        raise HTTPException(404, "Compromiso no encontrado")
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read",
        company_id=plan.company_id
    )
    if plan.status != "ACTIVE":
        raise HTTPException(409, "El compromiso no está activo")
    if payload.payment_date > business_today():
        raise HTTPException(422, "No se puede registrar como realizado un pago con fecha futura")
    if payload.occurrence_due_date not in schedule.occurrence_dates(
        plan, payload.occurrence_due_date
    ):
        raise HTTPException(422, "No existe esa cuota en el calendario del compromiso")
    reference = payload.reference.strip()
    if len(reference) < 3:
        raise HTTPException(422, "Introduce una referencia válida")
    if db.execute(select(ObligationSettlement.id).where(
        ObligationSettlement.plan_id == plan.id,
        ObligationSettlement.reference == reference,
    )).first():
        raise HTTPException(409, "Ya existe un pago de seguimiento con esa referencia")
    prior = db.execute(select(func.coalesce(func.sum(ObligationSettlement.amount), 0)).where(
        ObligationSettlement.plan_id == plan.id,
        ObligationSettlement.occurrence_due_date == payload.occurrence_due_date,
        ~select(ObligationSettlementReversal.settlement_id).where(
            ObligationSettlementReversal.settlement_id == ObligationSettlement.id
        ).exists(),
    )).scalar_one()
    if payload.amount > plan.amount - Decimal(prior):
        raise HTTPException(422, "El importe supera el saldo de la cuota")
    row = ObligationSettlement(
        plan_id=plan.id, occurrence_due_date=payload.occurrence_due_date,
        payment_date=payload.payment_date, amount=payload.amount,
        reference=reference, created_by_user_id=user.id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Referencia de pago duplicada") from error
    audit_service.record(
        db, actor_user_id=user.id, action="obligation.settlement.record",
        entity_type="obligation.settlement", entity_id=row.id,
        company_id=plan.company_id, project_id=None, before=None,
        after={"planId": str(plan.id), "amount": str(row.amount),
               "occurrence": row.occurrence_due_date.isoformat(),
               "offLedger": True}, correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(row)
    return SettlementResponse.model_validate(row, from_attributes=True)


@router.post("/{plan_id}/settlements/{settlement_id}/reverse", response_model=SettlementResponse)
def reverse_external_settlement(
    plan_id: uuid.UUID, settlement_id: uuid.UUID, payload: SettlementReversalCreate,
    db: Session = Depends(get_db), current=Depends(get_current_user),
    correlation_id: str = Depends(get_correlation_id),
):
    user, _ = current
    # Serialize with settlement insertion and status changes for this plan.
    plan = db.execute(select(ObligationPlan).where(
        ObligationPlan.id == plan_id, ObligationPlan.owner_user_id == user.id,
    ).with_for_update()).scalar_one_or_none()
    if plan is None:
        raise HTTPException(404, "Compromiso no encontrado")
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read", company_id=plan.company_id,
    )
    settlement = db.get(ObligationSettlement, settlement_id)
    if settlement is None or settlement.plan_id != plan.id:
        raise HTTPException(404, "Pago de seguimiento no encontrado")
    existing = db.get(ObligationSettlementReversal, settlement.id)
    if existing:
        if existing.reason != payload.reason:
            raise HTTPException(409, "Este pago ya fue revertido")
        return _settlement_response(settlement, existing)

    reversal = ObligationSettlementReversal(
        settlement_id=settlement.id, reversed_by_user_id=user.id, reason=payload.reason,
    )
    db.add(reversal)
    audit_service.record(
        db, actor_user_id=user.id, action="obligation.settlement.reverse",
        entity_type="obligation.settlement", entity_id=settlement.id,
        company_id=plan.company_id, project_id=None, before=None,
        after={"planId": str(plan.id), "offLedger": True},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(reversal)
    return _settlement_response(settlement, reversal)


@router.patch("/{plan_id}/status", response_model=PlanResponse)
def change_plan_status(
    plan_id: uuid.UUID, status: str = Query(pattern="^(ACTIVE|PAUSED|CANCELLED)$"),
    db: Session = Depends(get_db), current=Depends(get_current_user),
    correlation_id: str = Depends(get_correlation_id),
):
    user, _ = current
    # Serialize status transitions with settlement writes on the same plan row.
    # Without this lock a concurrent settlement could pass the ACTIVE check
    # while another transaction is cancelling or pausing the plan.
    plan = db.execute(select(ObligationPlan).where(
        ObligationPlan.id == plan_id,
        ObligationPlan.owner_user_id == user.id,
    ).with_for_update()).scalar_one_or_none()
    if plan is None:
        raise HTTPException(404, "Compromiso no encontrado")
    assert_company_access(
        db, user_id=user.id, resource="core.company", action="read", company_id=plan.company_id
    )
    if plan.status == "CANCELLED":
        raise HTTPException(409, "Un compromiso cancelado no se puede reactivar")
    old = plan.status
    plan.status = status
    audit_service.record(
        db, actor_user_id=user.id, action="obligation.plan.status",
        entity_type="obligation.plan", entity_id=plan.id,
        company_id=plan.company_id, project_id=None,
        before={"status": old}, after={"status": plan.status},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(plan)
    return plan
