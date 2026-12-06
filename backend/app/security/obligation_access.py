"""Bind private records to the authenticated principal for each DB transaction."""

from uuid import UUID

from fastapi import Depends
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db

_SCOPE = text("SELECT set_config('s4p.user_id', :actor, true)")


@event.listens_for(Session, "after_begin")
def restore_private_scope(session, transaction, connection):
    actor = session.info.get("s4p_private_actor")
    if actor and not transaction.nested:
        connection.execute(_SCOPE, {"actor": actor})


def bind_private_scope(db: Session, user_id: UUID) -> None:
    actor = str(user_id)
    if db.info.get("s4p_private_actor") != actor:
        # Authentication may already have checked a connection out of the pool.
        if db.in_transaction():
            db.connection().execute(_SCOPE, {"actor": actor})
        db.info["s4p_private_actor"] = actor


def private_user(current=Depends(get_current_user), db: Session = Depends(get_db)):
    bind_private_scope(db, current[0].id)
    return current
