from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import get_db, new_session
from .errors import AlreadyApplied, ApiError
from .models import GuardianConsent, IdempotencyKey, Profile, RateHit, User, UserSession, utcnow
from .security import token_hash
from .services.ages import ADULT_AGE, age_on, group_for

COOKIE = "fitnova_session"
Db = Annotated[Session, Depends(get_db)]


@dataclass
class Member:
    """The signed-in person plus the facts almost every endpoint needs."""
    user: User
    profile: Profile
    now: datetime  # in the member's own timezone
    session_id: object

    @property
    def id(self):
        return self.user.id

    @property
    def today(self) -> date:
        return self.now.date()

    @property
    def week_start(self) -> date:
        return self.today - timedelta(days=self.today.weekday())

    @property
    def age(self) -> int:
        return age_on(self.user.date_of_birth, self.today)

    @property
    def group(self) -> str:
        return group_for(self.age) or "adults"

    @property
    def is_minor(self) -> bool:
        return self.age < ADULT_AGE


def local_now(tz: str) -> datetime:
    try:
        return datetime.now(ZoneInfo(tz))
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now(ZoneInfo("UTC"))


def get_member(request: Request, db: Db) -> Member:
    token = request.cookies.get(COOKIE)
    row = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash(token))) if token else None
    if not row or row.expires_at < utcnow():
        raise ApiError(401, "signed_out", "Please sign in to continue.")
    if request.headers.get("x-fitnova-member", str(row.user_id)) != str(row.user_id):
        # Another member signed in on this device after this change was written. It must not land in their account.
        raise ApiError(401, "other_member", "Please sign in to continue.")
    user = db.get(User, row.user_id)
    if utcnow() - row.last_seen_at > timedelta(hours=1):
        row.last_seen_at = utcnow()
        db.commit()
    return Member(user, user.profile, local_now(user.profile.timezone), row.id)


Me = Annotated[Member, Depends(get_member)]


def get_guarded(me: Me, db: Db) -> Member:
    """For features that send a member's words or pictures elsewhere, or use the camera:
    anyone under 18 needs a confirmed guardian first."""
    if me.is_minor:
        consent = db.get(GuardianConsent, me.id)
        if not consent or consent.status != "granted":
            raise ApiError(403, "guardian_needed", "A parent or guardian needs to approve this feature first.")
    return me


Guarded = Annotated[Member, Depends(get_guarded)]


def apply_once(me: Me, db: Db, idempotency_key: Annotated[str | None, Header(max_length=64)] = None,
               x_fitnova_at: Annotated[datetime | None, Header()] = None) -> None:
    """Applies a queued change once, on the day it was made. Only logging endpoints use this, never ones with a daily allowance."""
    if not idempotency_key:
        return
    if x_fitnova_at and x_fitnova_at.tzinfo and timedelta(0) < utcnow() - x_fitnova_at < timedelta(days=31):
        me.now = x_fitnova_at.astimezone(me.now.tzinfo)
    inserted = db.execute(insert(IdempotencyKey).values(user_id=me.id, key=idempotency_key)
                          .on_conflict_do_nothing().returning(IdempotencyKey.key)).first()
    if not inserted:
        db.rollback()
        raise AlreadyApplied


Once = Depends(apply_once)


def rate_limit(bucket: str, limit: int, seconds: int) -> None:
    """Fixed-window limiter kept in PostgreSQL, so it holds across workers and servers."""
    now = int(utcnow().timestamp())
    window = now - now % seconds
    with new_session() as db:
        hits = db.scalar(insert(RateHit).values(bucket=bucket[:120], window=window, hits=1)
                         .on_conflict_do_update(index_elements=["bucket", "window"], set_={"hits": RateHit.hits + 1})
                         .returning(RateHit.hits))
        if hits == 1:
            db.query(RateHit).filter(RateHit.window < now - 86400).delete()
        db.commit()
    if hits > limit:
        raise ApiError(429, "slow_down", "Too many attempts. Please wait a moment and try again.",
                       retry_after=window + seconds - now)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
