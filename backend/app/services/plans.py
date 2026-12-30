"""What each subscription tier includes. The server enforces this; the pricing page reads it."""
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import AiUsage, Subscription

GB = 1_000_000_000
TIERS = {
    "basic": {"rank": 0, "chat": 15, "photo": 0, "video": 0, "recipe": 1, "translate": 5, "history_days": 30,
              "weekly_review": False, "video_watch": False, "form": False, "vision": False, "reports": False,
              "premium_challenges": False, "storage_bytes": 2 * GB, "file_bytes": 15_000_000},
    "advanced": {"rank": 1, "chat": 80, "photo": 15, "video": 10, "recipe": 15, "translate": 40, "history_days": 183,
                 "weekly_review": True, "video_watch": False, "form": False, "vision": False, "reports": False,
                 "premium_challenges": False, "storage_bytes": 10 * GB, "file_bytes": 25_000_000},
    "premium": {"rank": 2, "chat": 300, "photo": 40, "video": 25, "recipe": 40, "translate": 150, "history_days": 3650,
                "weekly_review": True, "video_watch": True, "form": True, "vision": True, "reports": True,
                "premium_challenges": True, "storage_bytes": 50 * GB, "file_bytes": 40_000_000},
}
NEEDS = {"photo": "advanced", "video": "advanced", "weekly_review": "advanced", "video_watch": "premium",
         "form": "premium", "vision": "premium", "reports": "premium", "premium_challenges": "premium"}


def tier_of(db: Session, user_id: UUID) -> str:
    return db.scalar(select(Subscription.tier).where(Subscription.user_id == user_id)) or "basic"


def require(db: Session, user_id: UUID, feature: str) -> dict:
    limits = TIERS[tier_of(db, user_id)]
    if not limits[feature]:
        need = NEEDS.get(feature, "advanced")
        raise ApiError(402, "plan_required", f"This is part of the {need.title()} plan.", plan=need, feature=feature)
    return limits


def used_today(db: Session, user_id: UUID, day: date, feature: str) -> int:
    return db.scalar(select(AiUsage.count).where(
        AiUsage.user_id == user_id, AiUsage.day == day, AiUsage.feature == feature)) or 0


def spend(db: Session, user_id: UUID, day: date, feature: str) -> None:
    """Count one AI use, or refuse when today's allowance is gone. Commits on its own."""
    allowed = require(db, user_id, feature)[feature]
    row = insert(AiUsage).values(user_id=user_id, day=day, feature=feature, count=1)
    row = row.on_conflict_do_update(index_elements=["user_id", "day", "feature"],
                                    set_={"count": AiUsage.count + 1}, where=AiUsage.count < allowed)
    if not db.scalar(row.returning(AiUsage.count)):
        db.rollback()
        raise ApiError(429, "daily_limit", "You have used today's {n} requests for this feature. It resets at midnight.", params={"n": allowed},
                       feature=feature, limit=allowed)
    db.commit()


def refund(db: Session, user_id: UUID, day: date, feature: str) -> None:
    """A provider failure should not cost the member one of today's requests."""
    db.query(AiUsage).filter_by(user_id=user_id, day=day, feature=feature).filter(AiUsage.count > 0).update(
        {"count": AiUsage.count - 1})
    db.commit()
