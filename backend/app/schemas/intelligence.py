from decimal import Decimal

from app.schemas.base import CamelModel


class IntelligenceFinding(CamelModel):
    severity: str
    code: str
    message: str


class IntelligenceBrief(CamelModel):
    currency: str
    treasury_balance: Decimal
    period_income: Decimal
    period_expense: Decimal
    active_projects: int
    findings: list[IntelligenceFinding]
    read_only: bool = True
