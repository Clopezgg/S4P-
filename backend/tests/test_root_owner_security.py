from types import SimpleNamespace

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


def test_root_owner_totp_is_encrypted_required_and_replay_protected(client, db_session, monkeypatch):
    from app.models.user import User
    from app.security import totp

    login_admin(client)
    configured = client.put(
        "/api/root-owner/pin",
        json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD, "pin": "123456"},
    )
    assert configured.status_code == 200
    begin = client.post(
        "/api/root-owner/mfa/begin", json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD}
    )
    assert begin.status_code == 200, begin.text
    secret = begin.json()["secret"]
    assert begin.json()["provisioningUri"].startswith("otpauth://totp/")
    user = db_session.query(User).filter_by(email="admin@nexora.group").one()
    assert user.root_totp_secret_encrypted and secret not in user.root_totp_secret_encrypted

    monkeypatch.setattr(totp, "_counter", lambda now=None: (1_800_000_000 if now is None else now) // 30)
    code = totp.code_for(secret, 1_800_000_000 // 30)
    confirmed = client.post("/api/root-owner/mfa/confirm", json={"code": code})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["mfaConfigured"] is True
    assert client.post("/api/root-owner/revoke").status_code == 200
    assert client.post("/api/root-owner/authorize", json={"pin": "123456"}).status_code == 401
    # The enrollment code cannot be replayed for authorization.
    replay = client.post("/api/root-owner/authorize", json={"pin": "123456", "totpCode": code})
    assert replay.status_code == 401
    monkeypatch.setattr(totp, "_counter", lambda now=None: (1_800_000_030 if now is None else now) // 30)
    next_code = totp.code_for(secret, 1_800_000_030 // 30)
    authorized = client.post(
        "/api/root-owner/authorize", json={"pin": "123456", "totpCode": next_code}
    )
    assert authorized.status_code == 200, authorized.text


def test_root_owner_passkey_challenges_are_session_bound_and_single_use(client, monkeypatch):
    from app.api.routes import root_owner

    login_admin(client)
    configured = client.put(
        "/api/root-owner/pin",
        json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD, "pin": "123456"},
    )
    assert configured.status_code == 200
    begin = client.post(
        "/api/root-owner/passkeys/registration/begin",
        json={"currentPassword": BOOTSTRAP_ADMIN_PASSWORD, "name": "iPhone"},
    )
    assert begin.status_code == 200, begin.text
    assert begin.json()["publicKey"]["challenge"]
    monkeypatch.setattr(
        root_owner,
        "verify_registration_response",
        lambda **_kwargs: SimpleNamespace(
            credential_id=b"credential-id", credential_public_key=b"public-key", sign_count=0
        ),
    )
    browser_credential = {
        "id": "Y3JlZGVudGlhbC1pZA",
        "rawId": "Y3JlZGVudGlhbC1pZA",
        "type": "public-key",
        "response": {
            "clientDataJSON": "eA",
            "attestationObject": "eA",
            "transports": ["internal"],
        },
    }
    finished = client.post(
        "/api/root-owner/passkeys/registration/finish",
        json={
            "challengeId": begin.json()["challengeId"],
            "credential": browser_credential,
            "name": "iPhone",
        },
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["passkeyCount"] == 1
    assert client.post("/api/root-owner/revoke").status_code == 200

    authentication = client.post(
        "/api/root-owner/passkeys/authentication/begin", json={"pin": "123456"}
    )
    assert authentication.status_code == 200, authentication.text
    monkeypatch.setattr(
        root_owner,
        "verify_authentication_response",
        lambda **_kwargs: SimpleNamespace(new_sign_count=1),
    )
    payload = {
        "challengeId": authentication.json()["challengeId"],
        "credential": browser_credential,
    }
    authorized = client.post("/api/root-owner/passkeys/authentication/finish", json=payload)
    assert authorized.status_code == 200, authorized.text
    assert authorized.json()["authorized"] is True
    replay = client.post("/api/root-owner/passkeys/authentication/finish", json=payload)
    assert replay.status_code == 401
