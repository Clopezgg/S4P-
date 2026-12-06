from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from app.core.business_time import business_today
from app.models.user import User
from app.security.obligation_access import bind_private_scope
from tests.helpers import create_company, create_user_with_role, login_admin


def test_non_owner_database_role_only_sees_its_private_plan_and_receipts(client, db_session):
    login_admin(client)
    company = create_company(client)["id"]
    today = business_today()
    plan = client.post("/api/obligation-plans", json={
        "companyId": company, "title": "Plan privado QA", "category": "OTHER", "scope": "PERSONAL",
        "currencyCode": "HNL", "amount": "20.00", "recurrence": "ONCE",
        "firstDueDate": today.isoformat(), "dueDay": today.day,
    }).json()
    path = "/api/obligation-plans/" + plan["id"] + "/settlements"
    receipt = client.post(path, json={
        "occurrenceDueDate": today.isoformat(), "paymentDate": today.isoformat(),
        "amount": "2.00", "reference": "QA-RLS",
    }).json()
    assert client.post(path + "/" + receipt["id"] + "/reverse", json={"reason": "QA de aislamiento"}).status_code == 200
    other = create_user_with_role(db_session, email="other-rls@example.com", role_name="Administrator")
    owner_id = db_session.scalar(select(User.id).where(User.email == "admin@nexora.group"))
    other_id = other.id
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    migration = ScriptDirectory.from_config(cfg).get_revision("43ed97c6af10").module
    role = "s4p_qa_" + uuid4().hex
    tables = ("obligation_plans", "obligation_settlements", "obligation_settlement_reversals")
    # Role, ACLs and policies are transaction-local to this test's eventual rollback.
    with Operations.context(MigrationContext.configure(db_session.connection())):
        migration.upgrade()
    db_session.execute(text(f"CREATE ROLE {role} NOSUPERUSER NOBYPASSRLS"))
    db_session.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}"))
    db_session.execute(text(f"SET LOCAL ROLE {role}"))
    db_session.execute(text("SELECT set_config('s4p.user_id', '', true)"))
    def counts():
        return [db_session.scalar(text(f"SELECT count(*) FROM {t}")) for t in tables]
    assert counts() == [0, 0, 0]
    bind_private_scope(db_session, other_id)
    assert counts() == [0, 0, 0]
    bind_private_scope(db_session, owner_id)
    assert counts() == [1, 1, 1]
    db_session.execute(text("RESET ROLE"))
    db_session.rollback()
