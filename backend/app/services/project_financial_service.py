import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.accounting import (
    LEDGER_EFFECTIVE_STATUSES,
    AccountingDocument,
    JournalLine,
)
from app.models.ar import CustomerInvoice
from app.models.audit import AuditLog
from app.models.chart_of_accounts import Account, ChartOfAccount
from app.models.company import Company
from app.models.contract_payment import (
    ContractPaymentAllocation,
    ContractPaymentInstallment,
    ContractPaymentSchedule,
)
from app.models.crm import SalesContract
from app.models.supplier import SupplierContract
from app.repositories import (
    budget_repository,
    project_control_repository,
    project_repository,
)
from app.services import budget_service, commitment_service, forecast_service


@dataclass
class ProjectFinancialSummary:
    project_id: uuid.UUID
    currency_code: str
    contract_value: Decimal | None
    baseline_budget: Decimal | None
    current_budget: Decimal | None
    committed: Decimal
    # §9/§28/§29 — el costo contratado de EJECUCIÓN (SupplierContract del
    # proyecto) es un concepto distinto del compromiso por Órdenes de Compra
    # (`committed`, que sale del budget/PO). Nunca deben mezclarse ni renombrar
    # uno como el otro.
    po_committed: Decimal
    # ORDEN MAESTRA §20-§21 — compromiso ABIERTO (compromiso total relevado por
    # lo ya devengado). `committed` es el total canónico sin doble contar las
    # PO que desglosan un contrato.
    open_commitment: Decimal
    execution_contract_value: Decimal
    execution_contract_paid: Decimal
    execution_contract_balance: Decimal
    accrued: Decimal
    paid: Decimal
    available: Decimal | None
    # §26/§52 — cuando NO hay baseline de presupuesto: exposición sin
    # presupuesto (compromiso abierto + costo devengado). Con baseline es None.
    unbudgeted_exposure: Decimal | None
    invoiced: Decimal
    collected: Decimal
    receivables_outstanding: Decimal
    recognized_revenue: Decimal
    actual_cost: Decimal
    expected_profit: Decimal | None
    expected_margin_percent: Decimal | None
    actual_profit: Decimal | None
    actual_margin_percent: Decimal | None
    progress_percent: Decimal | None
    bac: Decimal | None
    pv: Decimal | None
    ev: Decimal | None
    ac: Decimal | None
    cpi: Decimal | None
    spi: Decimal | None
    etc: Decimal | None
    eac: Decimal | None
    vac: Decimal | None


def _posted_gl_total(
    db: Session,
    *,
    project_id: uuid.UUID,
    account_type: str,
) -> Decimal:
    amount = (
        JournalLine.credit_amount - JournalLine.debit_amount
        if account_type == "REVENUE"
        else JournalLine.debit_amount - JournalLine.credit_amount
    )
    stmt = (
        select(func.coalesce(func.sum(amount), 0))
        .join(
            AccountingDocument,
            JournalLine.accounting_document_id == AccountingDocument.id,
        )
        .join(Account, Account.id == JournalLine.account_id)
        .where(
            AccountingDocument.status.in_(LEDGER_EFFECTIVE_STATUSES),
            AccountingDocument.scope == "PROJECT",
            AccountingDocument.project_id == project_id,
            JournalLine.project_id == project_id,
            Account.account_type == account_type,
        )
    )
    return Decimal(db.execute(stmt).scalar_one())


def get_summary(db: Session, *, project_id: uuid.UUID) -> ProjectFinancialSummary:
    project = project_repository.get_by_id(db, project_id)
    if project is None:
        raise ValueError(f"Project {project_id} no existe")

    contract_stmt = select(func.coalesce(func.sum(SalesContract.amount), 0)).where(
        SalesContract.project_id == project_id,
        SalesContract.status.in_(("ACTIVE", "BILLED")),
    )
    contract_total = Decimal(db.execute(contract_stmt).scalar_one())
    contract_value = contract_total if contract_total > 0 else None

    invoice_stmt = select(
        func.coalesce(func.sum(CustomerInvoice.amount), 0),
        func.coalesce(func.sum(CustomerInvoice.amount_collected), 0),
    ).where(
        CustomerInvoice.project_id == project_id,
        CustomerInvoice.status.in_(("APPROVED", "PARTIALLY_COLLECTED", "COLLECTED")),
    )
    invoiced_raw, collected_raw = db.execute(invoice_stmt).one()
    invoiced = Decimal(invoiced_raw)
    collected = Decimal(collected_raw)

    baseline = budget_repository.get_baseline_budget(db, project_id)
    active_budget = budget_repository.get_active_budget(db, project_id)
    baseline_budget = (
        budget_repository.sum_authorized(db, baseline.id) if baseline is not None else None
    )
    current_budget = (
        budget_repository.sum_authorized(db, active_budget.id) if active_budget is not None else None
    )

    # Costo contratado de ejecución (§28): suma del valor de los SupplierContract
    # del proyecto que no están cancelados/terminados.
    execution_contract_value = Decimal(
        db.execute(
            select(func.coalesce(func.sum(SupplierContract.value), 0)).where(
                SupplierContract.project_id == project_id,
                SupplierContract.status.notin_(("CANCELLED", "TERMINATED", "REJECTED")),
            )
        ).scalar_one()
    )
    # Pagado contractual efectivo: asignaciones de pago no revertidas contra
    # cuotas de planes de este proyecto.
    execution_contract_paid = Decimal(
        db.execute(
            select(func.coalesce(func.sum(ContractPaymentAllocation.amount_applied), 0))
            .join(
                ContractPaymentInstallment,
                ContractPaymentInstallment.id == ContractPaymentAllocation.installment_id,
            )
            .join(
                ContractPaymentSchedule,
                ContractPaymentSchedule.id == ContractPaymentInstallment.schedule_id,
            )
            .where(
                ContractPaymentSchedule.project_id == project_id,
                ContractPaymentAllocation.reversed_at.is_(None),
            )
        ).scalar_one()
    )
    execution_contract_balance = execution_contract_value - execution_contract_paid

    budget_summary = budget_service.compute_summary(db, project_id=project_id)
    forecast = forecast_service.compute_forecast(db, project_id=project_id)
    latest_progress = project_control_repository.latest_progress(db, project_id)

    recognized_revenue = _posted_gl_total(db, project_id=project_id, account_type="REVENUE")
    actual_cost = _posted_gl_total(db, project_id=project_id, account_type="EXPENSE")

    expected_profit = None
    expected_margin_percent = None
    if contract_value is not None and current_budget is not None:
        expected_profit = contract_value - current_budget
        if contract_value > 0:
            expected_margin_percent = (expected_profit / contract_value) * Decimal("100")

    actual_profit = None
    actual_margin_percent = None
    if recognized_revenue > 0 or actual_cost > 0:
        actual_profit = recognized_revenue - actual_cost
        if recognized_revenue > 0:
            actual_margin_percent = (actual_profit / recognized_revenue) * Decimal("100")

    company = db.get(Company, project.company_id)
    currency_code = project.currency_code or (
        company.functional_currency_code if company is not None else None
    )
    if not currency_code:
        raise ValueError("El proyecto y su compañía no tienen moneda configurada")
    commitment = commitment_service.compute_breakdown(
        db, company_id=project.company_id, project_id=project_id
    )
    available = budget_summary.available if active_budget is not None else None
    unbudgeted_exposure = (
        None
        if active_budget is not None
        else commitment.open_commitment + max(actual_cost, budget_summary.accrued)
    )

    return ProjectFinancialSummary(
        project_id=project.id,
        currency_code=currency_code,
        contract_value=contract_value,
        baseline_budget=baseline_budget,
        current_budget=current_budget,
        committed=commitment.total_commitment,
        po_committed=commitment.standalone_po_commitment + commitment.po_under_contract,
        open_commitment=commitment.open_commitment,
        execution_contract_value=execution_contract_value,
        execution_contract_paid=execution_contract_paid,
        execution_contract_balance=execution_contract_balance,
        accrued=budget_summary.accrued,
        paid=budget_summary.paid,
        available=available,
        unbudgeted_exposure=unbudgeted_exposure,
        invoiced=invoiced,
        collected=collected,
        receivables_outstanding=invoiced - collected,
        recognized_revenue=recognized_revenue,
        actual_cost=actual_cost,
        expected_profit=expected_profit,
        expected_margin_percent=expected_margin_percent,
        actual_profit=actual_profit,
        actual_margin_percent=actual_margin_percent,
        progress_percent=latest_progress.actual_percent if latest_progress is not None else None,
        bac=forecast.bac if active_budget is not None else None,
        pv=forecast.pv,
        ev=forecast.ev,
        ac=forecast.ac,
        cpi=forecast.cpi,
        spi=forecast.spi,
        etc=forecast.etc,
        eac=forecast.eac,
        vac=forecast.vac,
    )


def work_agreement(db: Session, project) -> dict | None:
    row = db.scalar(select(AuditLog).where(
        AuditLog.company_id == project.company_id,
        AuditLog.entity_type == "project", AuditLog.entity_id == project.id,
        AuditLog.action == "project.work_agreement.set",
    ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(1))
    return row.after if row else None


def work_settlement(db: Session, project, currency: str, paid: Decimal) -> dict | None:
    """Technical state and financial settlement are separate; unknown is never zero."""
    from app.models.project import Project
    from app.services.project_close_blockers import check_close_blockers
    if not project.parent_project_id:
        return None
    if db.scalar(select(Project.id).where(Project.parent_project_id == project.id).limit(1)):
        return None
    contracts = list(db.scalars(select(SupplierContract).where(
        SupplierContract.company_id == project.company_id,
        SupplierContract.project_id == project.id,
        SupplierContract.status.in_(("ACTIVE", "COMPLETED")),
    )))
    agreed = None
    basis = "UNCONFIRMED"
    paid = Decimal(paid or 0)
    if contracts:
        basis = "CONTRACT"
        if all(contract.currency_code == currency for contract in contracts):
            agreed = sum((contract.value for contract in contracts), Decimal("0"))
            contract_ids = [contract.id for contract in contracts]
            schedules = list(db.scalars(select(ContractPaymentSchedule).where(
                ContractPaymentSchedule.supplier_contract_id.in_(contract_ids),
                ContractPaymentSchedule.status != "CANCELLED",
            )))
            if len(schedules) == len(contracts):
                paid = Decimal(db.scalar(select(func.coalesce(func.sum(ContractPaymentAllocation.amount_applied), 0))
                    .join(ContractPaymentInstallment, ContractPaymentInstallment.id == ContractPaymentAllocation.installment_id)
                    .where(ContractPaymentInstallment.schedule_id.in_([row.id for row in schedules]),
                           ContractPaymentAllocation.reversed_at.is_(None))) or 0)
            else:
                agreed = None
    else:
        agreement = work_agreement(db, project)
        if agreement and agreement.get("currencyCode") == currency:
            agreed = Decimal(agreement["agreedAmount"])
            basis = "CONFIRMED_WORK_TOTAL"
    balance = agreed - paid if agreed is not None else None
    state = "UNCONFIRMED" if balance is None else "PENDING" if balance > 0 else "OVERPAID" if balance < 0 else "PAID"
    if state == "PAID" and project.status in ("COMPLETED", "CLOSED"):
        blockers = check_close_blockers(db, project_id=project.id, target_status="CLOSED")
        if not blockers.is_blocked:
            state = "SETTLED"
    return {"agreed_amount": agreed, "paid_amount": paid, "balance": balance,
            "basis": basis, "state": state, "operational_status": project.status}


def get_spending(db: Session, *, project_id: uuid.UUID,
                 allowed_project_ids: list[uuid.UUID] | None, include_remittances: bool,
                 offset: int = 0, limit: int = 25,
                 date_from: date | None = None, date_to: date | None = None,
                 work_project_id: uuid.UUID | None = None,
                 expense_status: str | None = None,
                 search: str | None = None) -> dict:
    """Selected work and its explicitly linked jobs. Never company-wide cash."""
    from app.models.project import Project
    from app.models.treasury import Remittance, TreasuryAccount

    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("Proyecto no encontrado")
    company = db.get(Company, project.company_id)
    projects_query = select(Project).where(
        Project.company_id == project.company_id,
        (Project.id == project_id) | (Project.parent_project_id == project_id),
    )
    if allowed_project_ids is not None:
        projects_query = projects_query.where(Project.id.in_(allowed_project_ids))
    projects = list(db.scalars(projects_query.order_by(Project.created_at)))
    ids = [p.id for p in projects]
    history = select(AuditLog.entity_id.label('document_id'), AuditLog.after['paymentDetails'].label('details')).where(
        AuditLog.company_id == project.company_id,
        AuditLog.entity_type == 'accounting_document',
        AuditLog.action == 'treasury.payment_details.complete',
    ).distinct(AuditLog.entity_id).order_by(AuditLog.entity_id, AuditLog.created_at.desc(), AuditLog.id.desc()).subquery()
    costs = (
        select(AccountingDocument.id.label("id"), AccountingDocument.project_id.label("project_id"),
               AccountingDocument.document_number.label("document_number"),
               AccountingDocument.document_type_code.label("document_type_code"),
               AccountingDocument.effective_date.label("effective_date"),
               AccountingDocument.description.label("description"), AccountingDocument.status.label("status"),
               func.sum(JournalLine.debit_amount - JournalLine.credit_amount).label("amount"),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['beneficiaryName'].astext, history.c.details['beneficiaryName'].astext)).label('beneficiary_name'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['paymentMethod'].astext, history.c.details['paymentMethod'].astext)).label('payment_method'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['reference'].astext, history.c.details['reference'].astext)).label('payment_reference'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['operationType'].astext, history.c.details['operationType'].astext)).label('operation_type'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['supportType'].astext, history.c.details['supportType'].astext)).label('support_type'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['supportNumber'].astext, history.c.details['supportNumber'].astext)).label('support_number'),
               func.max(func.coalesce(JournalLine.extra_dimensions['s4pPayment']['activity'].astext, history.c.details['activity'].astext)).label('beneficiary_activity'))
        .join(JournalLine, JournalLine.accounting_document_id == AccountingDocument.id)
        .outerjoin(history, history.c.document_id == AccountingDocument.id)
        .join(Account, Account.id == JournalLine.account_id)
        .join(ChartOfAccount, ChartOfAccount.id == Account.chart_of_account_id)
        .where(AccountingDocument.company_id == project.company_id,
               AccountingDocument.project_id.in_(ids), AccountingDocument.scope == "PROJECT",
               JournalLine.project_id == AccountingDocument.project_id,
               AccountingDocument.status.in_(LEDGER_EFFECTIVE_STATUSES),
               ChartOfAccount.company_id == project.company_id, Account.account_type == "EXPENSE")
        .group_by(AccountingDocument.id).subquery()
    )
    total, count = db.execute(select(func.coalesce(func.sum(costs.c.amount), 0), func.count()).select_from(costs)).one()
    per_project = dict(db.execute(select(costs.c.project_id, func.sum(costs.c.amount)).group_by(costs.c.project_id)).all())
    conditions = []
    if date_from is not None:
        conditions.append(costs.c.effective_date >= date_from)
    if date_to is not None:
        conditions.append(costs.c.effective_date <= date_to)
    if work_project_id is not None:
        # Outside this company's accessible work scope must never reveal records.
        conditions.append(costs.c.project_id == work_project_id if work_project_id in ids else False)
    if expense_status is not None:
        conditions.append(costs.c.status == expense_status)
    if search:
        needle = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(
            costs.c.description.ilike(f"%{needle}%", escape="\\")
            | costs.c.document_number.ilike(f"%{needle}%", escape="\\")
            | costs.c.beneficiary_name.ilike(f"%{needle}%", escape="\\")
            | costs.c.payment_reference.ilike(f"%{needle}%", escape="\\")
        )
    filtered_total, filtered_count = db.execute(
        select(func.coalesce(func.sum(costs.c.amount), 0), func.count())
        .select_from(costs).where(*conditions)
    ).one()
    expenses = list(db.execute(
        select(costs).where(*conditions)
        .order_by(costs.c.effective_date.desc(), costs.c.id).offset(offset).limit(limit)
    ).mappings())
    currency = project.currency_code or company.functional_currency_code
    # Cash movement is independent of expense recognition. Count each still
    # effective outgoing payment once, excluding internal transfers and reversals.
    cash_gl = select(TreasuryAccount.gl_account_id).where(
        TreasuryAccount.company_id == project.company_id,
        TreasuryAccount.currency_code == currency,
    )
    cash_net = func.sum(JournalLine.credit_amount - JournalLine.debit_amount)
    paid_docs = (
        select(AccountingDocument.id.label("id"), AccountingDocument.project_id.label("project_id"),
               AccountingDocument.document_number.label("document_number"),
               AccountingDocument.document_type_code.label("document_type_code"),
               AccountingDocument.effective_date.label("effective_date"),
               AccountingDocument.description.label("description"), cash_net.label("amount"))
        .join(JournalLine, JournalLine.accounting_document_id == AccountingDocument.id)
        .where(AccountingDocument.company_id == project.company_id,
               AccountingDocument.project_id.in_(ids),
               AccountingDocument.currency_code == currency,
               AccountingDocument.status == "POSTED",
               AccountingDocument.document_type_code != "ANU",
               JournalLine.account_id.in_(cash_gl))
        .group_by(AccountingDocument.id).having(cash_net > 0).subquery()
    )
    total_paid, payment_count = db.execute(select(
        func.coalesce(func.sum(paid_docs.c.amount), 0), func.count()
    ).select_from(paid_docs)).one()
    paid_by_project = dict(db.execute(select(
        paid_docs.c.project_id, func.sum(paid_docs.c.amount)
    ).group_by(paid_docs.c.project_id)).all())
    payments = list(db.execute(select(paid_docs).order_by(
        paid_docs.c.effective_date.desc(), paid_docs.c.id
    ).limit(100)).mappings())
    remittances = None
    if include_remittances:
        remittances = db.scalar(select(func.coalesce(func.sum(Remittance.original_amount), 0))
                               .join(AccountingDocument, AccountingDocument.id == Remittance.accounting_document_id)
                               .where(Remittance.company_id == project.company_id,
                                      Remittance.attributed_project_id.in_(ids),
                                      Remittance.currency_code == currency,
                                      AccountingDocument.status == "POSTED"))
    return {"project_id": project_id, "currency_code": currency,
            "total_expenses": total, "total_paid": total_paid, "total_remittances": remittances,
            "payment_count": payment_count, "payments": payments,
            "settlement": work_settlement(db, project, currency, total_paid),
            "scope_limited": allowed_project_ids is not None,
            "expense_count": count, "filtered_expense_count": filtered_count,
            "filtered_total_expenses": filtered_total, "expenses": expenses,
            "projects": [{"id": p.id, "name": p.name, "parent_project_id": p.parent_project_id,
                          "total_expenses": per_project.get(p.id, Decimal("0")),
                          "total_paid": paid_by_project.get(p.id, Decimal("0"))} for p in projects]}
