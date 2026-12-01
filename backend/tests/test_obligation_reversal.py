"""Private, auditable corrections of external settlement evidence on PostgreSQL."""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import func, select

from app.core.business_time import business_today
from app.models.accounting import AccountingDocument
from app.models.ap import SupplierPayment
from app.models.audit import AuditLog
from app.models.obligation import ObligationSettlementReversal
from tests.helpers import create_company, create_user_with_role, login_admin, login_as


def test_reversal_reopens_quota_preserves_history_and_leaves_ledger_untouched(client, db_session):
    login_admin(client)
    company = create_company(client)
    today = business_today()
    due = today + timedelta(days=3)
    plan_input = {
        "companyId": company["id"], "title": "QA reversible obligation",
        "category": "GENERAL", "scope": "PERSONAL", "currencyCode": "HNL",
        "amount": "100.00", "recurrence": "ONCE",
        "firstDueDate": due.isoformat(), "dueDay": due.day,
    }
    created = client.post("/api/obligation-plans", json=plan_input)
    different_plan = client.post("/api/obligation-plans", json={**plan_input, "title": "QA separate obligation"})
    assert created.status_code == different_plan.status_code == 201
    plan_id = created.json()["id"]
    endpoint = f"/api/obligation-plans/{plan_id}/settlements"
    original = {
        "occurrenceDueDate": due.isoformat(), "paymentDate": today.isoformat(),
        "amount": "100.00", "reference": "QA-REVERSE-001",
    }
    settled = client.post(endpoint, json=original)
    assert settled.status_code == 201, settled.text
    settlement_id = settled.json()["id"]
    reverse = f"{endpoint}/{settlement_id}/reverse"
    reason = {"reason": "Registro duplicado en sistema externo"}
    balance_before = tuple(db_session.scalar(select(func.count()).select_from(model))
                           for model in (SupplierPayment, AccountingDocument))

    assert client.post(reverse, json={"reason": "   "}).status_code == 422
    other_id = different_plan.json()["id"]
    assert client.post(
        f"/api/obligation-plans/{other_id}/settlements/{settlement_id}/reverse", json=reason,
    ).status_code == 404
    create_user_with_role(db_session, email="different-reversal-owner@nexora.group", role_name="Administrator")
    login_as(client, email="different-reversal-owner@nexora.group")
    assert client.post(reverse, json=reason).status_code == 404
    assert client.get(endpoint).status_code == 404

    login_admin(client)
    reversed_payment = client.post(reverse, json=reason)
    assert reversed_payment.status_code == 200, reversed_payment.text
    assert reversed_payment.json()["reversedAt"]
    assert reversed_payment.json()["reversalReason"] == reason["reason"]
    assert reversed_payment.json()["accountingStatus"] == "UNPOSTED_MANUAL"
    assert client.post(reverse, json=reason).json() == reversed_payment.json()
    assert client.post(reverse, json={"reason": "Motivo distinto"}).status_code == 409
    assert client.get(endpoint).json() == [reversed_payment.json()]

    overview = client.get("/api/commitments/overview", params={"companyId": company["id"]})
    assert overview.status_code == 200, overview.text
    row = next(item for item in overview.json()["lines"] if item["planId"] == plan_id)
    assert Decimal(row["remaining"]) == Decimal("100.00")
    assert Decimal(row["paid"]) == 0
    assert client.post(endpoint, json=original).status_code == 409
    replacement = client.post(endpoint, json={**original, "reference": "QA-REVERSE-002"})
    assert replacement.status_code == 201, replacement.text

    logs = db_session.scalars(select(AuditLog).where(
        AuditLog.action == "obligation.settlement.reverse", AuditLog.entity_id == UUID(settlement_id),
    )).all()
    assert len(logs) == 1
    assert logs[0].after == {"planId": plan_id, "offLedger": True}
    assert tuple(db_session.scalar(select(func.count()).select_from(model))
                 for model in (SupplierPayment, AccountingDocument)) == balance_before


    migrations = Path(__file__).resolve().parents[1] / "alembic"
    config = Config()
    config.set_main_option("script_location", str(migrations))
    revision = ScriptDirectory.from_config(config).get_revision("2b8f01ace394")
    migration_context = MigrationContext.configure(db_session.connection())
    with Operations.context(migration_context), pytest.raises(RuntimeError, match="Cannot downgrade"):
        revision.module.downgrade()
    assert db_session.get(ObligationSettlementReversal, UUID(settlement_id)) is not None
