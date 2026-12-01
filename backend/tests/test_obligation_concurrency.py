"""Concurrent external payment requests serialize on a real PostgreSQL plan row."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier, Event, Lock
from uuid import UUID

import pytest
from sqlalchemy import event, select

from app.api.deps import get_db
from app.core.business_time import business_today
from app.main import app
from app.models.obligation import ObligationPlan
from tests.conftest import TestingSessionLocal, engine
from tests.helpers import create_company, login_admin


@pytest.mark.parametrize("second_reference, rejected_status", [
    ("QA-CONCURRENT-2", 422),
    ("  QA-CONCURRENT-1  ", 409),
])
def test_concurrent_payments_leave_one_off_ledger_receipt(
    client, monkeypatch, second_reference, rejected_status,
):
    login_admin(client)
    company = create_company(client)
    today = business_today()
    due = today + timedelta(days=5)
    created = client.post("/api/obligation-plans", json={
        "companyId": company["id"], "title": "QA concurrent obligation",
        "category": "GENERAL", "scope": "PERSONAL", "currencyCode": "HNL",
        "amount": "100.00", "recurrence": "ONCE", "dueDay": due.day,
        "firstDueDate": due.isoformat(),
    })
    assert created.status_code == 201, created.text
    plan_id = created.json()["id"]
    endpoint = f"/api/obligation-plans/{plan_id}/settlements"
    payload = {
        "occurrenceDueDate": due.isoformat(), "paymentDate": today.isoformat(),
        "amount": "60.00",
    }

    def separate_session():
        with TestingSessionLocal() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, separate_session)
    start = Barrier(2, timeout=10)
    both_attempted = Event()
    counter_lock = Lock()
    attempts = 0

    def track_lock(conn, cursor, statement, parameters, context, executemany):
        nonlocal attempts
        if "FROM obligation_plans" in statement and "FOR UPDATE" in statement:
            with counter_lock:
                attempts += 1
                if attempts == 2:
                    both_attempted.set()

    def send_payment(reference):
        start.wait()
        return client.post(endpoint, json={**payload, "reference": reference})

    with ThreadPoolExecutor(max_workers=2) as pool:
        with engine.begin() as gate:
            gate.execute(select(ObligationPlan.id).where(
                ObligationPlan.id == UUID(plan_id),
            ).with_for_update()).one()
            event.listen(engine, "before_cursor_execute", track_lock)
            try:
                first = pool.submit(send_payment, "QA-CONCURRENT-1")
                second = pool.submit(send_payment, second_reference)
                assert both_attempted.wait(timeout=10), "Both requests must reach the held PostgreSQL lock"
            finally:
                event.remove(engine, "before_cursor_execute", track_lock)
        responses = [first.result(timeout=10), second.result(timeout=10)]

    assert sorted(response.status_code for response in responses) == [201, rejected_status]
    receipts = client.get(endpoint)
    assert receipts.status_code == 200, receipts.text
    assert len(receipts.json()) == 1
    assert receipts.json()[0]["accountingStatus"] == "UNPOSTED_MANUAL"
    overview = client.get("/api/commitments/overview", params={"companyId": company["id"]})
    assert overview.status_code == 200, overview.text
    line = next(row for row in overview.json()["lines"] if row["planId"] == plan_id)
    assert Decimal(line["paid"]) == Decimal("60.00")
    assert Decimal(line["remaining"]) == Decimal("40.00")
