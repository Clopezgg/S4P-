from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.user import User
from app.schemas.base import CamelModel
from app.security.passwords import hash_password, verify_password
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


class ConfigurePinRequest(CamelModel):
    current_password: str = Field(min_length=1, max_length=255)
    pin: str = Field(pattern=r"^\d{6}$")


class AuthorizeRequest(CamelModel):
    pin: str = Field(pattern=r"^\d{6}$")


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
    user.root_pin_failed_attempts = 0
    user.root_pin_locked_until = None
    session.root_authorized_until = now + timedelta(minutes=_AUTH_MINUTES)
    root_security_service.record_event(
        db, user=user, session=session, action="ROOT_AUTHORIZE", success=True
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
