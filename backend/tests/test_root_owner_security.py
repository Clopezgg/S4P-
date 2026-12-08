from tests.conftest import BOOTSTRAP_ADMIN_PASSWORD
from tests.helpers import create_company, login_admin


def test_root_owner_pin_is_password_reauthenticated_and_session_scoped(client):
    login_admin(client)
    company = create_company(client, name="ROOT Company")

    status = client.get("/api/root-owner/status")
    assert status.status_code == 200, status.text
    assert status.json()["pinConfigured"] is False
    assert status.json()["authorized"] is False

    denied = client.put(
        f"/api/system/modules/finanzas?companyId={company['id']}",
        json={"label": "Finanzas", "isVisible": True, "displayOrder": 10},
    )
    assert denied.status_code == 403

    wrong_password = client.put(
        "/api/root-owner/pin",
        json={"currentPassword": "incorrecta", "pin": "123456"},
    )
    assert wrong_password.status_code == 401

    configured = client.put(
        "/api/root-owner/pin",
        json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD, "pin": "123456"},
    )
    assert configured.status_code == 200, configured.text
    assert configured.json()["pinConfigured"] is True
    assert configured.json()["authorized"] is True

    saved = client.put(
        f"/api/system/modules/finanzas?companyId={company['id']}",
        json={"label": "Finanzas", "isVisible": False, "displayOrder": 10},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["isVisible"] is False

    revoked = client.post("/api/root-owner/revoke")
    assert revoked.status_code == 200
    assert revoked.json()["authorized"] is False

    unlocked = client.post("/api/root-owner/authorize", json={"pin": "123456"})
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["authorized"] is True


def test_root_owner_pin_requires_exactly_six_digits(client):
    login_admin(client)
    response = client.put(
        "/api/root-owner/pin",
        json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD, "pin": "12345A"},
    )
    assert response.status_code == 422
