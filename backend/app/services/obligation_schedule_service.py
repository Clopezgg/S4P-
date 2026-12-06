"""Canonical monthly schedule and off-ledger balances, without bank/GL effects."""
import calendar
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.accounting import AccountingDocument
from app.models.obligation import (
    ObligationPlan,
    ObligationSettlement,
    ObligationSettlementReversal,
)


def due_in_month(year: int, month: int, day: int) -> date:
    if not 1 <= day <= 31:
        raise ValueError("El día de vencimiento debe estar entre 1 y 31")
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def occurrence_dates(plan: ObligationPlan, until: date) -> list[date]:
    first = plan.first_due_date
    if (first > until or plan.status == "CANCELLED"
            or (plan.last_due_date is not None and first > plan.last_due_date)):
        return []
    if plan.recurrence == "ONCE":
        return [first]
    dates = [first]
    year, month = first.year, first.month
    while (year, month) < (until.year, until.month):
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
        due = due_in_month(year, month, plan.due_day)
        if due > until or (plan.last_due_date and due > plan.last_due_date):
            break
        dates.append(due)
    return dates


def is_occurrence(plan: ObligationPlan, due: date) -> bool:
    if due < plan.first_due_date or (plan.last_due_date is not None and due > plan.last_due_date):
        return False
    if due == plan.first_due_date:
        return True
    return (plan.recurrence == "MONTHLY"
            and (due.year, due.month) != (plan.first_due_date.year, plan.first_due_date.month)
            and due == due_in_month(due.year, due.month, plan.due_day))


def sum_paid(db: Session, plan_id: UUID) -> dict[date, Decimal]:
    rows = db.execute(
        select(ObligationSettlement.occurrence_due_date, func.sum(ObligationSettlement.amount))
        .outerjoin(AccountingDocument, AccountingDocument.id == ObligationSettlement.accounting_document_id)
        .outerjoin(ObligationSettlementReversal, ObligationSettlementReversal.settlement_id == ObligationSettlement.id)
        .where(ObligationSettlement.plan_id == plan_id, ObligationSettlementReversal.settlement_id.is_(None),
               or_(ObligationSettlement.accounting_document_id.is_(None), AccountingDocument.status == "POSTED"))
        .group_by(ObligationSettlement.occurrence_due_date)
    )
    return dict(rows.all())


def pending_lines(db: Session, *, company_id: UUID, user_id: UUID,
                  today: date, horizon_days: int = 90) -> list[dict]:
    until = today + timedelta(days=horizon_days)
    plans = db.execute(select(ObligationPlan).where(
        ObligationPlan.company_id == company_id,
        ObligationPlan.owner_user_id == user_id,
        ObligationPlan.status == "ACTIVE",
    )).scalars().all()
    lines: list[dict] = []
    for plan in plans:
        paid = sum_paid(db, plan.id)
        for due in occurrence_dates(plan, until):
            applied = paid.get(due, Decimal("0"))
            remaining = max(plan.amount - applied, Decimal("0"))
            if remaining <= 0:
                continue
            status = (
                "OVERDUE" if due < today
                else "DUE" if due == today
                else "PARTIALLY_PAID" if applied > 0
                else "UPCOMING"
            )
            lines.append({
                "id": f"manual:{plan.id}:{due.isoformat()}",
                "source": "MANUAL",
                "title": plan.title,
                "payee": plan.payee,
                "category": plan.category,
                "scope": plan.scope,
                "currency_code": plan.currency_code,
                "due_date": due,
                "amount": plan.amount,
                "paid": applied,
                "remaining": remaining,
                "status": status,
                "detail_url": "/inicio/compromisos",
                "plan_id": plan.id,
                "accounting_status": "UNPOSTED_MANUAL",
            })
    return lines
