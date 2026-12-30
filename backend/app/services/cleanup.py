"""Removes what has served its purpose. Runs every hour with the web server, and on each call of /api/cron/reminders."""
import logging
import time
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db import new_session
from ..models import EmailToken, IdempotencyKey, Upload, User, UserSession, utcnow
from . import storage

log = logging.getLogger("fitnova.cleanup")


def tidy(db: Session) -> int:
    """Demo accounts older than a day with their pictures, sign-ins and links that have ended, and old change keys."""
    now = utcnow()
    old = select(User.id).where(User.is_demo, User.created_at < now - timedelta(days=1))
    paths = list(db.scalars(select(Upload.path).where(Upload.user_id.in_(old))))
    gone = db.execute(delete(User).where(User.id.in_(old))).rowcount  # every related table cascades
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    db.execute(delete(EmailToken).where(EmailToken.expires_at < now - timedelta(days=1)))
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < now - timedelta(days=90)))
    db.commit()
    storage.remove_many(paths)
    return gone


def every_hour() -> None:
    while True:
        try:
            with new_session() as db:
                if gone := tidy(db):
                    log.info("removed %s old demo accounts", gone)
        except Exception:
            log.exception("clean-up failed; trying again in an hour")
        time.sleep(3600)
