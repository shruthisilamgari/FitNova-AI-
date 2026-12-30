"""Reminders that arrive while FitNova is closed, through Web Push.

Browsers only allow this with permission, a push subscription and VAPID keys on the server. `run_due` is called once a
minute, either by `python -m app.worker` or by a scheduled request to /api/cron/reminders.
"""
import json
import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import MealReminder, Profile, PushSubscription, ReminderEvent, utcnow

log = logging.getLogger("fitnova.push")
LATE = timedelta(minutes=20)  # a reminder found later than this is dropped; longer than the 15-minute schedule in vercel.json


def configured() -> bool:
    s = get_settings()
    return bool(s.vapid_public_key and s.vapid_private_key and s.vapid_subject)


def send(db: Session, user_id, payload: dict) -> int:
    from pywebpush import WebPushException, webpush
    s, sent = get_settings(), 0
    for sub in db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id)).all():
        try:
            webpush({"endpoint": sub.endpoint, "keys": sub.keys}, json.dumps(payload), vapid_private_key=s.vapid_private_key,
                    vapid_claims={"sub": s.vapid_subject}, ttl=600, timeout=10)
            sent += 1
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):
                db.execute(delete(PushSubscription).where(PushSubscription.id == sub.id))  # the browser unsubscribed
            else:
                log.warning("push failed: %s", getattr(exc.response, "status_code", "network"))
    return sent


def due_now(db: Session, now_utc: datetime) -> list[dict]:
    """Meal reminders whose local time has just arrived, or whose snooze has just ended."""
    from ..deps import local_now
    out = []
    rows = db.execute(select(MealReminder, Profile).join(Profile, Profile.user_id == MealReminder.user_id).where(
        MealReminder.enabled, Profile.notify_browser,
        select(PushSubscription.id).where(PushSubscription.user_id == Profile.user_id).exists())).all()
    for reminder, profile in rows:
        local = now_utc.astimezone(local_now(profile.timezone).tzinfo)
        event = db.scalar(select(ReminderEvent).where(
            ReminderEvent.user_id == reminder.user_id, ReminderEvent.kind == "meal", ReminderEvent.slot == reminder.slot,
            ReminderEvent.day == local.date()))
        if event and event.status == "snoozed":
            due = event.snooze_until
        elif event:
            continue
        else:
            due = local.replace(hour=reminder.at.hour, minute=reminder.at.minute, second=0, microsecond=0)
        if due and timedelta(0) <= now_utc - due < LATE:
            out.append({"user_id": reminder.user_id, "slot": reminder.slot, "day": local.date(), "language": profile.language})
    return out


def run_due(db: Session) -> int:
    from ..texts import meal_reminder
    if not configured():
        return 0
    sent = 0
    for item in due_now(db, utcnow()):
        stmt = insert(ReminderEvent).values(user_id=item["user_id"], kind="meal", slot=item["slot"], day=item["day"], status="sent")
        db.execute(stmt.on_conflict_do_update(index_elements=["user_id", "kind", "slot", "day"], set_={"status": "sent"}))
        db.commit()  # recorded first, so a crash cannot send the same reminder twice
        title, body = meal_reminder(item["slot"], item["language"])
        sent += send(db, item["user_id"], {"title": title, "body": body, "tag": f"meal-{item['slot']}", "url": "/app/reminders"})
        db.commit()
    return sent

