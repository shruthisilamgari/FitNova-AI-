from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.dialects.postgresql import insert

from .. import catalog, models
from ..config import get_settings
from ..db import Base
from ..deps import Db, Me, Once
from ..errors import ApiError, not_found
from ..models import CycleEntry, DailyCheckin, GuardianConsent, Notification, Profile, PushSubscription, utcnow
from ..security import decrypt_json, encrypt_json
from ..services import nutrition, payments, planner, push
from ..services.ai import providers
from ..services.plans import TIERS, tier_of, used_today

router = APIRouter(prefix="/api", tags=["profile"])
Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
HIDDEN = {"user_id", "updated_at", "onboarded_at"}


def profile_dict(p: Profile, minor: bool) -> dict:
    out = {c.key: getattr(p, c.key) for c in inspect(Profile).columns if c.key not in HIDDEN}
    if minor:
        out.pop("weight_kg")
    return out


@router.get("/meta")
def meta():
    s = get_settings()
    return {"catalogue": catalog.public_catalogue(), "ai": providers.status(), "payments": payments.mode(),
            "email": s.email_configured, "push_key": s.vapid_public_key if push.configured() else None,
            "tiers": {t: {k: v for k, v in f.items() if k != "rank"} for t, f in TIERS.items()}}


@router.get("/me")
def whoami(me: Me, db: Db):
    consent = db.get(GuardianConsent, me.id)
    tier = tier_of(db, me.id)
    return {"id": me.id, "email": None if me.user.is_demo else me.user.email, "is_demo": me.user.is_demo, "age": me.age, "age_group": me.group,
            "is_minor": me.is_minor, "date_of_birth": me.user.date_of_birth, "onboarded": bool(me.profile.onboarded_at),
            "guardian": {"name": consent.guardian_name, "email": consent.guardian_email, "status": consent.status} if consent else None,
            "tier": tier, "limits": {k: v for k, v in TIERS[tier].items() if k != "rank"},
            "used": {f: used_today(db, me.id, me.today, f) for f in ("chat", "photo", "video", "recipe")},
            "today": me.today, "week_start": me.week_start, "goals": catalog.goals_for(me.age),
            "profile": profile_dict(me.profile, me.is_minor)}


class ProfilePatch(BaseModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    gender: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    height_cm: float | None = Field(None, ge=80, le=250)
    weight_kg: float | None = Field(None, ge=20, le=350)
    language: Literal["en", "hi", "te", "fr", "es"] | None = None
    units: Literal["metric", "imperial"] | None = None
    theme: Literal["light", "dark", "system"] | None = None
    timezone: str | None = None
    environments: list[str] | None = Field(None, min_length=1)
    home_styles: list[str] | None = None
    goals: list[str] | None = None
    level: str | None = None
    days: list[Annotated[int, Field(ge=0, le=6)]] | None = Field(None, min_length=1, max_length=7)
    minutes: int | None = Field(None, ge=10, le=90)
    equipment: list[str] | None = None
    activities: list[str] | None = None
    intensity: str | None = None
    programme_months: Literal[3, 6] | None = None
    diet: str | None = None
    allergies: list[str] | None = None
    intolerances: list[str] | None = None
    dislikes: list[Word] | None = Field(None, max_length=30)
    cuisines: list[str] | None = None
    budget: str | None = None
    pantry: list[Word] | None = Field(None, max_length=60)
    max_cook_minutes: int | None = Field(None, ge=10, le=180)
    track_steps: bool | None = None
    water_goal_ml: int | None = Field(None, ge=250, le=6000)
    water_every_minutes: Literal[0, 60, 90, 120, 180] | None = None
    glass_ml: int | None = Field(None, ge=50, le=1500)
    notify_browser: bool | None = None
    notify_sound: bool | None = None
    notify_vibrate: bool | None = None
    ai_context: bool | None = None
    meal_gap_min: int | None = Field(None, ge=30, le=600)
    meal_gap_max: int | None = Field(None, ge=60, le=900)

    @field_validator("environments", "home_styles", "equipment", "activities", "allergies", "intolerances", "cuisines",
                     "level", "intensity", "diet", "budget")
    @classmethod
    def known(cls, value, info):
        names = {"environments": "PLACES", "home_styles": "HOME_STYLES", "equipment": "EQUIPMENT", "activities": "ACTIVITIES",
                 "allergies": "ALLERGENS", "intolerances": "INTOLERANCES", "cuisines": "CUISINES", "level": "LEVELS",
                 "intensity": "INTENSITIES", "diet": "DIETS", "budget": "BUDGETS"}
        allowed = getattr(catalog, names[info.field_name])
        for item in value if isinstance(value, list) else [value]:
            if item is not None and item not in allowed:
                raise ValueError(f"'{item}' is not one of the choices")
        return sorted(set(value)) if isinstance(value, list) else value

    @field_validator("timezone")
    @classmethod
    def real_zone(cls, value):
        if value is not None and value not in available_timezones():
            raise ValueError("unknown time zone")
        return value


NULLABLE = {"gender", "height_cm", "weight_kg", "water_goal_ml"}
RESHAPES_PLAN = {"environments", "home_styles", "goals", "level", "days", "minutes", "equipment", "activities", "intensity"}


def apply_patch(me, values: dict) -> None:
    values = {k: v for k, v in values.items() if v is not None or k in NULLABLE}
    if me.is_minor and values.get("weight_kg") is not None:
        raise ApiError(422, "weight_not_collected", "FitNova does not collect weight for anyone under 18.")
    if "goals" in values and not set(values["goals"]) <= set(catalog.goals_for(me.age)):
        raise ApiError(422, "goals", "Please choose from the goals for your age group.")
    low = values.get("meal_gap_min", me.profile.meal_gap_min)
    if low >= values.get("meal_gap_max", me.profile.meal_gap_max):
        raise ApiError(422, "meal_gap", "The longest gap must be greater than the shortest gap.")
    for key, value in values.items():
        setattr(me.profile, key, sorted(set(value)) if key == "days" else value)


@router.patch("/profile", dependencies=[Once])
def patch_profile(body: ProfilePatch, me: Me, db: Db, replan: bool = False):
    values = body.model_dump(exclude_unset=True)
    apply_patch(me, values)
    if replan and me.profile.onboarded_at and RESHAPES_PLAN & set(values):
        for start in (me.week_start, me.week_start + timedelta(days=7)):
            planner.generate_week(db, me.id, me.profile, me.age, start, not_before=me.today)
    db.commit()
    return profile_dict(me.profile, me.is_minor)


@router.post("/onboarding")
def finish_onboarding(body: ProfilePatch, me: Me, db: Db):
    apply_patch(me, body.model_dump(exclude_unset=True))
    p, first = me.profile, me.profile.onboarded_at is None
    p.onboarded_at = p.onboarded_at or utcnow()
    p.programme_start = p.programme_start or me.today
    if me.is_minor:
        p.intensity = "moderate" if p.intensity == "lively" else p.intensity
    db.flush()
    planner.ensure_schedule(db, me.id, p, me.age, me.today)
    if first:
        nutrition.plan_meals(db, me.id, p, me.today, 7 - me.today.weekday(), slots=list(catalog.SLOTS))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ daily check-in
class CheckIn(BaseModel):
    energy: int = Field(ge=1, le=5)
    mood: Literal["great", "good", "okay", "low", "stressed"]
    note: str = Field("", max_length=500)
    day: date | None = None


@router.put("/checkin", dependencies=[Once])
def check_in(body: CheckIn, me: Me, db: Db):
    day = checked_day(body.day, me.today)
    values = {"energy": body.energy, "mood": body.mood, "note": body.note}
    db.execute(insert(DailyCheckin).values(user_id=me.id, day=day, **values)
               .on_conflict_do_update(index_elements=["user_id", "day"], set_=values))
    db.commit()
    return {"day": day, **values}


def checked_day(day: date | None, today: date, back: int = 366) -> date:
    """Logs may be back-dated, for example from an offline queue, but never placed in the future."""
    day = day or today
    if day > today or day < today - timedelta(days=back):
        raise ApiError(422, "bad_day", "Please choose today or an earlier day.")
    return day


# ------------------------------------------------------------------ private cycle journal
class CycleIn(BaseModel):
    start: date
    end: date | None = None
    pattern: Literal["regular", "irregular", "unsure"] = "unsure"
    note: str = Field("", max_length=1000)


@router.get("/journal")
def journal(me: Me, db: Db, response: Response):
    response.headers["Cache-Control"] = "no-store"
    rows = db.scalars(select(CycleEntry).where(CycleEntry.user_id == me.id).order_by(CycleEntry.created_at.desc()))
    return [{"id": r.id, **(decrypt_json(r.payload) or {"unreadable": True})} for r in rows]


@router.post("/journal", status_code=201)
def add_journal(body: CycleIn, me: Me, db: Db):
    if body.end and body.end < body.start:
        raise ApiError(422, "dates", "The end date must be after the start date.")
    if body.start > me.today:
        raise ApiError(422, "dates", "Please choose today or an earlier day.")
    row = CycleEntry(user_id=me.id, payload=encrypt_json(body.model_dump(mode="json")))
    db.add(row)
    db.commit()
    return {"id": row.id, **body.model_dump(mode="json")}


@router.delete("/journal/{entry_id}")
def delete_journal(entry_id: UUID, me: Me, db: Db):
    if not db.execute(delete(CycleEntry).where(CycleEntry.id == entry_id, CycleEntry.user_id == me.id)).rowcount:
        raise not_found("That entry")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ notifications
@router.get("/notifications")
def notifications(me: Me, db: Db):
    rows = db.scalars(select(Notification).where(Notification.user_id == me.id).order_by(Notification.created_at.desc()).limit(40)).all()
    return {"unread": sum(not r.read for r in rows), "items": [
        {"id": r.id, "kind": r.kind, "title": r.title, "detail": r.detail, "link": r.link, "read": r.read,
         "created_at": r.created_at} for r in rows]}


@router.post("/notifications/read")
def read_notifications(me: Me, db: Db):
    db.execute(update(Notification).where(Notification.user_id == me.id).values(read=True))
    db.commit()
    return {"ok": True}


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushIn(BaseModel):
    endpoint: str = Field(max_length=1000, pattern=r"^https://")
    keys: PushKeys


@router.post("/push/subscribe")
def subscribe(body: PushIn, me: Me, db: Db):
    if not push.configured():
        raise ApiError(503, "push_not_configured", "Background reminders are not set up on this server yet.")
    keys = body.keys.model_dump()
    db.execute(insert(PushSubscription).values(user_id=me.id, endpoint=body.endpoint, keys=keys)
               .on_conflict_do_update(index_elements=["endpoint"], set_={"user_id": me.id, "keys": keys}))
    db.commit()
    return {"ok": True}


@router.post("/push/unsubscribe")
def unsubscribe(me: Me, db: Db):
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == me.id))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ data export
SECRET_COLUMNS = {"password_hash", "token_hash", "secrets", "state_hash", "payload", "path", "keys", "endpoint", "user_id"}
SKIP_TABLES = {"user_sessions", "email_tokens", "idempotency_keys", "push_subscriptions", "ai_usage"}


@router.get("/export")
def export(me: Me, db: Db, response: Response):
    """Everything stored about the member, as one JSON file. Tables are found from the schema, so new ones are included."""
    def plain(row) -> dict:
        return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v if isinstance(v, (int, float, bool, list, dict, type(None))) else str(v))
                for k, v in row._mapping.items() if k not in SECRET_COLUMNS}

    out: dict = {"exported_at": utcnow().isoformat(), "account": {"email": me.user.email, "date_of_birth": me.user.date_of_birth.isoformat()}}
    for table in Base.metadata.sorted_tables:
        if "user_id" in table.c and table.name not in SKIP_TABLES:
            out[table.name] = [plain(r) for r in db.execute(select(table).where(table.c.user_id == me.id))]
    children = [(models.WorkoutItem, models.WorkoutSession, "session_id"), (models.VisionCard, models.VisionBoard, "board_id"),
                (models.Message, models.Conversation, "conversation_id"), (models.ChallengeCheckin, models.Enrolment, "enrolment_id"),
                (models.Suggestion, models.WeeklyReview, "review_id")]
    for child, parent, key in children:
        t = child.__table__
        out[t.name] = [plain(r) for r in db.execute(select(t).join(parent.__table__, t.c[key] == parent.id).where(parent.user_id == me.id))]
    own = models.Recipe.__table__
    out["own_recipes"] = [plain(r) for r in db.execute(select(own).where(own.c.owner_id == me.id))]
    out["cycle_entries"] = [decrypt_json(r.payload) for r in db.scalars(select(CycleEntry).where(CycleEntry.user_id == me.id))]
    response.headers["Content-Disposition"] = 'attachment; filename="fitnova-my-data.json"'
    response.headers["Cache-Control"] = "no-store"
    return out
