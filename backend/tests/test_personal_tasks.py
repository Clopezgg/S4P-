from sqlalchemy import func, select

from app.models.accounting import AccountingDocument
from tests.helpers import create_company, create_user_with_role, login_admin, login_as


def test_personal_task_lifecycle_is_private_and_does_not_post_money(client, db_session):
    login_admin(client)
    company = create_company(client)
    before = db_session.scalar(select(func.count()).select_from(AccountingDocument))
    response = client.post("/api/personal-tasks", json={
        "companyId": company["id"], "title": "  Revisar mantenimiento QA  ",
        "context": "Vehículo de prueba", "priority": "HIGH", "scope": "PERSONAL",
    })
    assert response.status_code == 201, response.text
    task = response.json()
    assert task["title"] == "Revisar mantenimiento QA"
    assert task["status"] == "OPEN"
    assert task["dueDate"] is None
    path = f"/api/personal-tasks/{task['id']}/status"
    done = client.patch(path, json={"status": "DONE"})
    assert done.status_code == 200, done.text
    assert done.json()["completedDate"] is not None
    reopened = client.patch(path, json={"status": "OPEN"})
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["completedDate"] is None
    assert client.patch(path, json={"status": "ARCHIVED"}).status_code == 200
    assert client.patch(path, json={"status": "OPEN"}).status_code == 409
    assert db_session.scalar(select(func.count()).select_from(AccountingDocument)) == before

    create_user_with_role(db_session, email="agenda-private-qa@example.com", role_name="Administrator")
    db_session.commit()
    login_as(client, email="agenda-private-qa@example.com")
    result = client.get("/api/personal-tasks", params={"companyId": company["id"]})
    assert result.status_code == 200, result.text
    assert result.json() == []
    assert client.patch(path, json={"status": "DONE"}).status_code == 404


def test_personal_task_edit_search_and_recurrence_are_persistent(client, db_session):
    login_admin(client)
    company = create_company(client)
    created = client.post("/api/personal-tasks", json={
        "companyId": company["id"], "title": "Servicio Tacoma", "category": "Vehículos",
        "notes": "Revisar llantas", "priority": "HIGH", "scope": "PERSONAL",
        "dueDate": "2026-12-31", "recurrence": "MONTHLY",
    })
    assert created.status_code == 201, created.text
    task = created.json()
    updated = client.put(f"/api/personal-tasks/{task['id']}", json={
        "companyId": company["id"], "title": "Servicio preventivo Tacoma", "category": "Vehículos",
        "notes": "Llantas y kilometraje", "priority": "HIGH", "scope": "PERSONAL",
        "dueDate": "2026-12-31", "recurrence": "MONTHLY",
    })
    assert updated.status_code == 200, updated.text
    found = client.get("/api/personal-tasks", params={"companyId": company["id"], "search": "kilometraje"})
    assert [row["id"] for row in found.json()] == [task["id"]]
    done = client.patch(f"/api/personal-tasks/{task['id']}/status", json={"status": "DONE"})
    assert done.status_code == 200, done.text
    rows = client.get("/api/personal-tasks", params={"companyId": company["id"], "status": "OPEN"}).json()
    assert len(rows) == 1
    assert rows[0]["dueDate"] == "2027-01-31"
    assert rows[0]["generatedFromTaskId"] == task["id"]
    # Idempotent transition: a repeated DONE request cannot generate a second successor.
    client.patch(f"/api/personal-tasks/{task['id']}/status", json={"status": "DONE"})
    assert len(client.get("/api/personal-tasks", params={"companyId": company["id"], "status": "OPEN"}).json()) == 1
