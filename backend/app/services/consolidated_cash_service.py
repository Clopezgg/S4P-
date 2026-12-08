"""Read-only, net cash movements by authoritative project destination.

Only full treasury AND journal project scopes may see this company-wide view.
A partial scope must not produce misleading cash nets for internal transfers.
Economic dates control the window; formal reversals reduce the original flow.
No accrual, obligation or contract allocation is counted as another payment.
"""
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.models.accounting import (
    LEDGER_EFFECTIVE_STATUSES,
    AccountingDocument,
    JournalLine,
)
from app.models.project import Project
from app.models.treasury import TreasuryAccount
from app.schemas.dashboard import CashDestinationResponse, TreasuryPeriodResponse
from app.services import permission_service

ZERO = Decimal("0.00")


def period_summary(
    db: Session, *, user_id: uuid.UUID, company_id: uuid.UUID,
    currency: str, date_from: date, date_to: date,
) -> TreasuryPeriodResponse | None:
    for resource in ("treasury.account", "accounting.journal_entry"):
        if not permission_service.user_has_permission(db, user_id=user_id, resource=resource, action="read"):
            return None
        if (
            not permission_service.user_has_any_company_scope(db, user_id=user_id, resource=resource, action="read")
            and company_id not in permission_service.list_user_company_ids(db, user_id=user_id)
        ):
            return None
        if permission_service.accessible_project_ids(db, user_id=user_id, resource=resource, action="read") is not None:
            return None

    original = aliased(AccountingDocument)
    net_amount = func.sum(JournalLine.debit_amount - JournalLine.credit_amount)
    # Net every cash line in a document before classifying; internal transfers
    # therefore vanish even when debit and credit affect different accounts.
    stmt = (
        select(AccountingDocument.id, AccountingDocument.project_id, original.id, net_amount)
        .join(JournalLine, JournalLine.accounting_document_id == AccountingDocument.id)
        .join(TreasuryAccount, TreasuryAccount.gl_account_id == JournalLine.account_id)
        .outerjoin(original, original.reversed_document_id == AccountingDocument.id)
        .where(
            AccountingDocument.company_id == company_id,
            TreasuryAccount.company_id == company_id,
            TreasuryAccount.currency_code == currency,
            AccountingDocument.currency_code == currency,
            AccountingDocument.status.in_(LEDGER_EFFECTIVE_STATUSES),
            AccountingDocument.effective_date >= date_from,
            AccountingDocument.effective_date <= date_to,
        )
        .group_by(AccountingDocument.id, AccountingDocument.project_id, original.id)
        .having(net_amount != 0)
    )
    movements = db.execute(stmt).all()
    dimensions: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if movements:
        for doc_id, project_id in db.execute(
            select(JournalLine.accounting_document_id, JournalLine.project_id)
            .where(JournalLine.accounting_document_id.in_([row[0] for row in movements]),
                   JournalLine.project_id.is_not(None))
            .distinct()
        ):
            dimensions[doc_id].add(project_id)
    names: dict[uuid.UUID, str] = {}
    if permission_service.user_has_permission(db, user_id=user_id, resource="project", action="read"):
        if (
            permission_service.user_has_any_company_scope(db, user_id=user_id, resource="project", action="read")
            or company_id in permission_service.list_user_company_ids(db, user_id=user_id)
        ):
            names_stmt = select(Project.id, Project.name).where(Project.company_id == company_id)
            allowed = permission_service.accessible_project_ids(db, user_id=user_id, resource="project", action="read")
            if allowed is not None:
                names_stmt = names_stmt.where(Project.id.in_(allowed))
            names = dict(db.execute(names_stmt).all())

    inflows, outflows = ZERO, ZERO
    destinations: dict[tuple[uuid.UUID | None, str], Decimal] = defaultdict(Decimal)
    for doc_id, header_project, reversed_id, raw_net in movements:
        net = Decimal(raw_net)
        # A positive reversal of an outgoing payment reduces outflows; it
        # must not be advertised as new income (and vice versa).
        is_outflow = net > ZERO if reversed_id is not None else net < ZERO
        if not is_outflow:
            inflows += net
            continue
        amount = -net
        outflows += amount
        ids = set(dimensions[doc_id])
        if header_project is not None:
            ids.add(header_project)
        if len(ids) > 1:
            key = (None, "Varios destinos · distribución pendiente")
        elif not ids:
            key = (None, "Sin proyecto asignado")
        else:
            project_id = next(iter(ids))
            key = (project_id, names[project_id]) if project_id in names else (None, "Destino restringido")
        destinations[key] += amount

    return TreasuryPeriodResponse(
        date_from=date_from, date_to=date_to, currency=currency, inflows=inflows, outflows=outflows,
        destinations=[
            CashDestinationResponse(project_id=key[0], label=key[1], outflow=amount)
            for key, amount in sorted(destinations.items(), key=lambda item: (-abs(item[1]), item[0][1]))
            if amount != ZERO
        ],
    )
