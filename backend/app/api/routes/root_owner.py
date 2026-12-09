import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from webauthn import verify_authentication_response, verify_registration_response
from webauthn.helpers.exceptions import WebAuthnException

from app.api.deps import get_db
from app.models.root_passkey import RootPasskeyChallenge, RootPasskeyCredential
from app.models.user import User
from app.schemas.base import CamelModel
from app.security import passkeys
from app.security.passwords import hash_password, verify_password
from app.security.totp import (
    decrypt_secret,
    encrypt_secret,
    new_secret,
    provisioning_uri,
    verify_code,
)
from app.services import root_security_service
from app.services.permission_service import require_permission

router = APIRouter(prefix="/root-owner", tags=["root-owner"])
_AUTH_MINUTES = 10
_MAX_ATTEMPTS = 5
_LOCK_MINUTES = 15


class RootStatus(CamelModel):
    pin_configured: bool
    authorized: bool
    authorized_until: datetime | None
    locked_until: datetime | None
    mfa_configured: bool
    passkey_count: int


class ConfigurePinRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=255)
    pin: str = Field(pattern=r"^\d{6}$")


class AuthorizeRequest(CamelModel):
    pin: str = Field(pattern=r"^\d{6}$")
    totp_code: str | None = Field(default=None, pattern=r"^\d{6}$")


class MfaBeginRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=255)


class MfaBeginResponse(CamelModel):
    secret: str
    provisioning_uri: str


class MfaConfirmRequest(CamelModel):
    code: str = Field(pattern=r"^\d{6}$")


class MfaDisableRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=255)
    code: str = Field(pattern=r"^\d{6}$")


class PasskeyBeginRegistrationRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=100)


class PasskeyBeginAuthenticationRequest(CamelModel):
    pin: str = Field(pattern=r"^\d{6}$")


class PasskeyFinishRequest(CamelModel):
    challenge_id: uuid.UUID
    credential: dict[str, Any]
    name: str | None = Field(default=None, min_length=1, max_length=100)


class PasskeyOptionsResponse(CamelModel):
    challenge_id: uuid.UUID
    public_key: dict[str, Any]


class PasskeyItem(CamelModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None


def _status(db: Session, request: Request, user: User) -> RootStatus:
    session = root_security_service.current_session(db, request)
    now = datetime.now(timezone.utc)
    return RootStatus(
        pin_configured=user.root_pin_hash is not None,
        authorized=bool(
            session.root_authorized_until and session.root_authorized_until > now
        ),
        authorized_until=session.root_authorized_until,
        locked_until=user.root_pin_locked_until,
        mfa_configured=user.root_totp_enabled,
        passkey_count=db.scalar(
            select(func.count(RootPasskeyCredential.id)).where(
                RootPasskeyCredential.user_id == user.id
            )
        ) or 0,
    )


@router.get("/status", response_model=RootStatus)
def root_status(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    return _status(db, request, user)


@router.put("/pin", response_model=RootStatus)
def configure_pin(
    payload: ConfigurePinRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.current_session(db, request)
    if not verify_password(payload.current_password, user.password_hash):
        root_security_service.record_event(
            db,
            user=user,
            session=session,
            action="ROOT_PIN_CONFIGURE",
            success=False,
            detail="Contraseña de reautenticación inválida",
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Contraseña inválida")
    user.root_pin_hash = hash_password(payload.pin)
    user.root_pin_failed_attempts = 0
    user.root_pin_locked_until = None
    session.root_authorized_until = datetime.now(timezone.utc) + timedelta(minutes=_AUTH_MINUTES)
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_PIN_CONFIGURE", success=True
    )
    db.commit()
    return _status(db, request, user)


@router.post("/authorize", response_model=RootStatus)
def authorize_root(
    payload: AuthorizeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.current_session(db, request)
    now = datetime.now(timezone.utc)
    if user.root_pin_locked_until and user.root_pin_locked_until > now:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="PIN bloqueado temporalmente")
    if not user.root_pin_hash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="PIN ROOT OWNER no configurado")
    if not verify_password(payload.pin, user.root_pin_hash):
        user.root_pin_failed_attempts += 1
        if user.root_pin_failed_attempts >= _MAX_ATTEMPTS:
            user.root_pin_locked_until = now + timedelta(minutes=_LOCK_MINUTES)
        root_security_service.record_event(
            db, user=user, session=session, action="ROOT_AUTHORIZE", success=False
        )
        db.commit()
        code = status.HTTP_423_LOCKED if user.root_pin_locked_until else status.HTTP_401_UNAUTHORIZED
        raise HTTPException(status_code=code, detail="PIN inválido")
    if user.root_totp_enabled:
        if not user.root_totp_secret_encrypted or not payload.totp_code:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA requerido")
        counter = verify_code(
            decrypt_secret(user.root_totp_secret_encrypted),
            payload.totp_code,
            last_counter=user.root_totp_last_counter,
        )
        if counter is None:
            root_security_service.record_event(
                db, user=user, session=session, action="ROOT_MFA_AUTHORIZE", success=False
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA inválido o reutilizado")
        user.root_totp_last_counter = counter
    user.root_pin_failed_attempts = 0
    user.root_pin_locked_until = None
    session.root_authorized_until = now + timedelta(minutes=_AUTH_MINUTES)
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_AUTHORIZE", success=True
    )
    db.commit()
    return _status(db, request, user)


@router.post("/mfa/begin", response_model=MfaBeginResponse)
def begin_mfa(
    payload: MfaBeginRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> MfaBeginResponse:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    if not verify_password(payload.current_password, user.password_hash):
        root_security_service.record_event(db, user=user, session=session, action="ROOT_MFA_BEGIN", success=False)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Contraseña inválida")
    secret = new_secret()
    user.root_totp_secret_encrypted = encrypt_secret(secret)
    user.root_totp_enabled = False
    user.root_totp_last_counter = None
    root_security_service.record_event(db, user=user, session=session, action="ROOT_MFA_BEGIN", success=True)
    db.commit()
    return MfaBeginResponse(secret=secret, provisioning_uri=provisioning_uri(secret=secret, account=user.email))


@router.post("/mfa/confirm", response_model=RootStatus)
def confirm_mfa(
    payload: MfaConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    if not user.root_totp_secret_encrypted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No existe una configuración MFA pendiente")
    counter = verify_code(decrypt_secret(user.root_totp_secret_encrypted), payload.code)
    if counter is None:
        root_security_service.record_event(db, user=user, session=session, action="ROOT_MFA_CONFIRM", success=False)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA inválido")
    user.root_totp_enabled = True
    user.root_totp_last_counter = counter
    root_security_service.record_event(db, user=user, session=session, action="ROOT_MFA_CONFIRM", success=True)
    db.commit()
    return _status(db, request, user)


@router.delete("/mfa", response_model=RootStatus)
def disable_mfa(
    payload: MfaDisableRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Contraseña inválida")
    if not user.root_totp_enabled or not user.root_totp_secret_encrypted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA no está configurado")
    counter = verify_code(
        decrypt_secret(user.root_totp_secret_encrypted), payload.code, last_counter=user.root_totp_last_counter
    )
    if counter is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA inválido o reutilizado")
    user.root_totp_enabled = False
    user.root_totp_secret_encrypted = None
    user.root_totp_last_counter = None
    session.root_authorized_until = None
    root_security_service.record_event(db, user=user, session=session, action="ROOT_MFA_DISABLE", success=True)
    db.commit()
    return _status(db, request, user)


def _new_passkey_challenge(
    db: Session, *, user: User, session, purpose: str, challenge: bytes
) -> RootPasskeyChallenge:
    row = RootPasskeyChallenge(
        user_id=user.id,
        session_id=session.id,
        purpose=purpose,
        challenge=passkeys.encode(challenge),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    db.add(row)
    db.flush()
    return row


def _consume_passkey_challenge(
    db: Session, *, challenge_id: uuid.UUID, user: User, session, purpose: str
) -> RootPasskeyChallenge:
    row = db.scalar(
        select(RootPasskeyChallenge)
        .where(RootPasskeyChallenge.id == challenge_id)
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if (
        row is None
        or row.user_id != user.id
        or row.session_id != session.id
        or row.purpose != purpose
        or row.consumed_at is not None
        or row.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Desafío passkey inválido, vencido o ya utilizado",
        )
    row.consumed_at = now
    return row


@router.get("/passkeys", response_model=list[PasskeyItem])
def list_passkeys(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> list[PasskeyItem]:
    root_security_service.assert_root_authorized(db, request=request, user=user)
    rows = db.scalars(
        select(RootPasskeyCredential)
        .where(RootPasskeyCredential.user_id == user.id)
        .order_by(RootPasskeyCredential.created_at)
    ).all()
    return [PasskeyItem.model_validate(row, from_attributes=True) for row in rows]


@router.post("/passkeys/registration/begin", response_model=PasskeyOptionsResponse)
def begin_passkey_registration(
    payload: PasskeyBeginRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> PasskeyOptionsResponse:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    if not verify_password(payload.current_password, user.password_hash):
        root_security_service.record_event(
            db, user=user, session=session, action="ROOT_PASSKEY_REGISTER_BEGIN", success=False
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Contraseña inválida")
    credentials = db.scalars(
        select(RootPasskeyCredential).where(RootPasskeyCredential.user_id == user.id)
    ).all()
    options = passkeys.registration_options(
        user_id=user.id.bytes,
        email=user.email,
        display_name=user.full_name,
        excluded=[passkeys.decode(item.credential_id) for item in credentials],
    )
    challenge = _new_passkey_challenge(
        db, user=user, session=session, purpose="REGISTER", challenge=options.challenge
    )
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_PASSKEY_REGISTER_BEGIN", success=True
    )
    db.commit()
    return PasskeyOptionsResponse(
        challenge_id=challenge.id, public_key=passkeys.options_json(options)
    )


@router.post("/passkeys/registration/finish", response_model=RootStatus)
def finish_passkey_registration(
    payload: PasskeyFinishRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    challenge = _consume_passkey_challenge(
        db,
        challenge_id=payload.challenge_id,
        user=user,
        session=session,
        purpose="REGISTER",
    )
    rp_id, origin = passkeys.relying_party()
    try:
        verified = verify_registration_response(
            credential=payload.credential,
            expected_challenge=passkeys.decode(challenge.challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=True,
        )
        credential_id = passkeys.encode(verified.credential_id)
        if db.scalar(
            select(RootPasskeyCredential.id).where(
                RootPasskeyCredential.credential_id == credential_id
            )
        ):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Passkey ya registrada")
        transports = payload.credential.get("response", {}).get("transports") or []
        db.add(
            RootPasskeyCredential(
                user_id=user.id,
                name=payload.name or "Passkey",
                credential_id=credential_id,
                public_key=verified.credential_public_key,
                sign_count=verified.sign_count,
                transports=",".join(str(item) for item in transports) or None,
            )
        )
    except WebAuthnException as exc:
        root_security_service.record_event(
            db,
            user=user,
            session=session,
            action="ROOT_PASSKEY_REGISTER_FINISH",
            success=False,
            detail=str(exc)[:500],
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Registro passkey inválido") from exc
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_PASSKEY_REGISTER_FINISH", success=True
    )
    db.commit()
    return _status(db, request, user)


@router.post("/passkeys/authentication/begin", response_model=PasskeyOptionsResponse)
def begin_passkey_authentication(
    payload: PasskeyBeginAuthenticationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> PasskeyOptionsResponse:
    session = root_security_service.current_session(db, request)
    now = datetime.now(timezone.utc)
    if user.root_pin_locked_until and user.root_pin_locked_until > now:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="PIN bloqueado temporalmente")
    if not user.root_pin_hash or not verify_password(payload.pin, user.root_pin_hash):
        user.root_pin_failed_attempts += 1
        if user.root_pin_failed_attempts >= _MAX_ATTEMPTS:
            user.root_pin_locked_until = now + timedelta(minutes=_LOCK_MINUTES)
        root_security_service.record_event(
            db, user=user, session=session, action="ROOT_PASSKEY_AUTH_BEGIN", success=False
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="PIN inválido")
    credentials = db.scalars(
        select(RootPasskeyCredential).where(RootPasskeyCredential.user_id == user.id)
    ).all()
    if not credentials:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No hay passkeys registradas")
    options = passkeys.authentication_options(
        allowed=[passkeys.decode(item.credential_id) for item in credentials]
    )
    challenge = _new_passkey_challenge(
        db, user=user, session=session, purpose="AUTHENTICATE", challenge=options.challenge
    )
    db.commit()
    return PasskeyOptionsResponse(
        challenge_id=challenge.id, public_key=passkeys.options_json(options)
    )


@router.post("/passkeys/authentication/finish", response_model=RootStatus)
def finish_passkey_authentication(
    payload: PasskeyFinishRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.current_session(db, request)
    challenge = _consume_passkey_challenge(
        db,
        challenge_id=payload.challenge_id,
        user=user,
        session=session,
        purpose="AUTHENTICATE",
    )
    raw_id = payload.credential.get("rawId") or payload.credential.get("id")
    credential = db.scalar(
        select(RootPasskeyCredential)
        .where(
            RootPasskeyCredential.user_id == user.id,
            RootPasskeyCredential.credential_id == raw_id,
        )
        .with_for_update()
    )
    if credential is None:
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Passkey desconocida")
    rp_id, origin = passkeys.relying_party()
    try:
        verified = verify_authentication_response(
            credential=payload.credential,
            expected_challenge=passkeys.decode(challenge.challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=credential.public_key,
            credential_current_sign_count=credential.sign_count,
            require_user_verification=True,
        )
    except WebAuthnException as exc:
        root_security_service.record_event(
            db,
            user=user,
            session=session,
            action="ROOT_PASSKEY_AUTH_FINISH",
            success=False,
            detail=str(exc)[:500],
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Passkey inválida") from exc
    credential.sign_count = verified.new_sign_count
    credential.last_used_at = datetime.now(timezone.utc)
    user.root_pin_failed_attempts = 0
    user.root_pin_locked_until = None
    session.root_authorized_until = datetime.now(timezone.utc) + timedelta(minutes=_AUTH_MINUTES)
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_PASSKEY_AUTH_FINISH", success=True
    )
    db.commit()
    return _status(db, request, user)


@router.delete("/passkeys/{credential_id}", response_model=RootStatus)
def delete_passkey(
    credential_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.assert_root_authorized(db, request=request, user=user)
    credential = db.scalar(
        select(RootPasskeyCredential).where(
            RootPasskeyCredential.id == credential_id,
            RootPasskeyCredential.user_id == user.id,
        )
    )
    if credential is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passkey no encontrada")
    db.delete(credential)
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_PASSKEY_DELETE", success=True
    )
    db.commit()
    return _status(db, request, user)


@router.post("/revoke", response_model=RootStatus)
def revoke_root(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.root_owner", "manage")),
) -> RootStatus:
    session = root_security_service.current_session(db, request)
    session.root_authorized_until = None
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_REVOKE", success=True
    )
    db.commit()
    return _status(db, request, user)
