import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.schemas.intelligence import IntelligenceBrief, IntelligenceFinding
from app.services import dashboard_service


def financial_brief(db: Session, *, user_id: uuid.UUID, company_id: uuid.UUID) -> IntelligenceBrief:
    """Deterministic, permission-filtered read model; never posts or mutates ERP data."""
    summary = dashboard_service.get_summary(db, user_id=user_id, company_id=company_id)
    findings: list[IntelligenceFinding] = []
    if summary.overdue_payables:
        findings.append(IntelligenceFinding(severity="warning", code="OVERDUE_PAYABLES", message=f"Existen {summary.overdue_payables} cuentas por pagar vencidas por {summary.overdue_payables_amount} {summary.currency}."))
    if summary.receivables_outstanding > 0:
        findings.append(IntelligenceFinding(severity="info", code="RECEIVABLES", message=f"Las cuentas por cobrar pendientes suman {summary.receivables_outstanding} {summary.currency}."))
    net = summary.period_income - summary.period_expense
    findings.append(IntelligenceFinding(severity="info" if net >= 0 else "warning", code="PERIOD_NET", message=f"El resultado del período es {net} {summary.currency}; proviene exclusivamente de documentos contabilizados."))
    if summary.treasury_balance < Decimal("0"):
        findings.append(IntelligenceFinding(severity="critical", code="NEGATIVE_TREASURY", message="La tesorería consolidada registrada presenta saldo negativo."))
    return IntelligenceBrief(currency=summary.currency, treasury_balance=summary.treasury_balance, period_income=summary.period_income, period_expense=summary.period_expense, active_projects=summary.active_projects, findings=findings)
