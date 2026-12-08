from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.root_security import RootSecurityEvent
from app.models.session import Session as SessionModel
from app.models.user import User
from app.repositories import session_repository
from app.security.tokens import hash_token


def current_session(db: Session, request: Request) -> SessionModel:
    raw_token = request.cookies.get(get_settings().session_cookie_name)
    session = session_repository.get_valid_session(
        db,
        token_hash=hash_token(raw_token or ""),
        now=datetime.now(timezone.utc),
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesión inválida")
    return session


def record_event(
    db: Session,
    *,
    user: User,
    session: SessionModel | None,
    action: str,
    success: bool,
    detail: str | None = None,
) -> None:
    db.add(
        RootSecurityEvent(
            user_id=user.id,
            session_id=session.id if session else None,
            action=action,
            success=success,
            detail=detail,
        )
    )


def assert_root_authorized(db: Session, *, request: Request, user: User) -> SessionModel:
    session = current_session(db, request)
    now = datetime.now(timezone.utc)
    if session.user_id != user.id or not session.root_authorized_until or session.root_authorized_until <= now:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La operación requiere reautorización ROOT OWNER vigente",
        )
    return session
