"""Dashboard, analytics, weekly reviews, challenges, vision board, uploads and plans."""
import csv
import hmac
import io
from datetime import date, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from ..config import get_settings
from ..deps import Db, Guarded, Me, Once
from ..errors import ApiError, not_found
from ..models import (
    AiUsage, Badge, Challenge, ChallengeCheckin, DailyCheckin, Enrolment, MealPlanItem, MealReminder, Notification, ReminderEvent,
    StepLog, Subscription, Suggestion, Upload, VisionBoard, VisionCard, WeeklyReview, WorkoutSession, utcnow,
)
from ..services import cleanup, payments, planner, plans, push, reviews, stats, storage
from ..services.nutrition import plan_meals
from ..services.plans import TIERS, tier_of
from .meals import plan_view
from .movement import session_view
from .recipes import card, favourites_of, recipe_of_the_day

router = APIRouter(prefix="/api", tags=["journey"])


# ------------------------------------------------------------------ dashboard
def challenge_view(e: Enrolment, today: date) -> dict:
    ticked = {c.day for c in e.checkins}
    day_no = (today - e.started_on).days + 1
    return {"id": e.id, "slug": e.challenge_slug, "title": e.challenge.title, "area": e.challenge.area, "days": e.challenge.days,
            "status": e.status, "started_on": e.started_on, "done": len(ticked), "today_done": today in ticked, "day_number": day_no,
            "task": e.challenge.tasks[(day_no - 1) % len(e.challenge.tasks)], "checked": sorted(ticked), "badge": e.challenge.badge,
            "remind_at": e.remind_at.strftime("%H:%M") if e.remind_at else None}


def enrolments(db, me, status: str | None = "active") -> list[Enrolment]:
    stmt = select(Enrolment).where(Enrolment.user_id == me.id)
    return list(db.scalars((stmt.where(Enrolment.status == status) if status else stmt).order_by(Enrolment.started_on.desc())))


@router.get("/dashboard")
def dashboard(me: Me, db: Db):
    p, today = me.profile, me.today
    planner.ensure_schedule(db, me.id, p, me.age, today)
    marks = favourites_of(db, me.id)
    meals = db.scalars(select(MealPlanItem).where(MealPlanItem.user_id == me.id, MealPlanItem.day == today)).all()
    sessions = db.scalars(select(WorkoutSession).where(WorkoutSession.user_id == me.id, WorkoutSession.day >= today,
                                                       WorkoutSession.day <= today + timedelta(days=7)).order_by(WorkoutSession.day)).all()
    learned = db.scalar(select(func.count()).select_from(AiUsage).where(AiUsage.user_id == me.id, AiUsage.day == today,
                                                                      AiUsage.feature.in_(["chat", "video"])))
    checkin = db.scalar(select(DailyCheckin).where(DailyCheckin.user_id == me.id, DailyCheckin.day == today))
    steps = db.scalar(select(func.max(StepLog.steps)).where(StepLog.user_id == me.id, StepLog.day == today))
    events = {e.slot: e.status for e in db.scalars(select(ReminderEvent).where(ReminderEvent.user_id == me.id, ReminderEvent.day == today))}
    pick, tier = recipe_of_the_day(db, me), tier_of(db, me.id)
    week = stats.summary(db, me.id, me.week_start, me.week_start + timedelta(days=6), today)
    last_week = me.week_start - timedelta(days=7)
    review_ready = (TIERS[tier]["weekly_review"] and bool(p.programme_start) and p.programme_start < me.week_start and not db.scalar(
        select(WeeklyReview.id).where(WeeklyReview.user_id == me.id, WeeklyReview.week_start == last_week)))
    return {
        "today": today, "hour": me.now.hour, "bloom": stats.bloom(db, me.id, today, p.water_goal_ml, bool(learned)),
        "workout": next((session_view(s, True) for s in sessions if s.day == today), None),
        "next_workout": next((session_view(s) for s in sessions if s.day > today and s.status == "planned"), None),
        "programme": planner.programme(p, today), "meals": [plan_view(m, me, marks) for m in meals],
        "reminders": [{"slot": r.slot, "at": r.at.strftime("%H:%M"), "enabled": r.enabled, "status": events.get(r.slot, "open")}
                      for r in db.scalars(select(MealReminder).where(MealReminder.user_id == me.id).order_by(MealReminder.at))],
        "water": {"total": week["days"][today.weekday()]["water_ml"], "goal": p.water_goal_ml, "glass": p.glass_ml},
        "steps": {"on": p.track_steps, "today": steps}, "week": week, "recipe": card(pick, me, marks) if pick else None,
        "checkin": {"energy": checkin.energy, "mood": checkin.mood} if checkin else None,
        "challenges": [challenge_view(e, today) for e in enrolments(db, me)], "tier": tier, "review_ready": review_ready,
        "unread": db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == me.id, Notification.read.is_(False)))}


# ------------------------------------------------------------------ analytics and reports
def allowed_range(db, me, start: date | None, end: date | None, days: int) -> tuple[date, date, bool]:
    end = min(end or me.today, me.today)
    start = start or end - timedelta(days=days - 1)
    if start > end:
        raise ApiError(422, "dates", "The start date must come before the end date.")
    oldest = me.today - timedelta(days=TIERS[tier_of(db, me.id)]["history_days"] - 1)
    return max(start, oldest), max(end, oldest), start < oldest


@router.get("/progress")
def progress(me: Me, db: Db, start: date | None = None, end: date | None = None, days: int = Query(30, ge=1, le=800)):
    start, end, trimmed = allowed_range(db, me, start, end, days)
    out = stats.summary(db, me.id, start, end, me.today)
    out["trimmed_to"] = TIERS[tier_of(db, me.id)]["history_days"] if trimmed else None
    out["track_steps"] = me.profile.track_steps
    out["water_goal"] = me.profile.water_goal_ml
    out["badges"] = [{"title": b.title, "earned_at": b.earned_at} for b in db.scalars(
        select(Badge).where(Badge.user_id == me.id).order_by(Badge.earned_at.desc()))]
    return out


@router.get("/progress/report.csv")
def report_csv(me: Me, db: Db, start: date | None = None, end: date | None = None, days: int = Query(30, ge=1, le=800)):
    plans.require(db, me.id, "reports")
    start, end, _ = allowed_range(db, me, start, end, days)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    keys = ["day", "workouts", "library", "workout_minutes", "sport_minutes", "water_ml", "steps", "meals", "energy", "challenges"]
    writer.writerow(keys)
    for row in stats.daily(db, me.id, start, end):
        writer.writerow(["" if row[k] is None else row[k] for k in keys])
    return Response("\ufeff" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="fitnova-{start}-to-{end}.csv"', "Cache-Control": "no-store"})


def review_view(r: WeeklyReview) -> dict:
    return {"id": r.id, "week_start": r.week_start, "report": r.report, "created_at": r.created_at, "suggestions": [
        {"id": s.id, "code": s.code, "title": s.title, "reason": s.reason, "params": s.change.get("params", {}), "status": s.status}
        for s in r.suggestions]}


@router.get("/reviews")
def list_reviews(me: Me, db: Db):
    plans.require(db, me.id, "weekly_review")
    last = me.week_start - timedelta(days=7)
    if me.profile.programme_start and me.profile.programme_start < me.week_start:
        reviews.create_review(db, me.id, me.profile, me.age, last, me.today)
        db.commit()
    rows = db.scalars(select(WeeklyReview).where(WeeklyReview.user_id == me.id).order_by(WeeklyReview.week_start.desc()).limit(12))
    return {"items": [review_view(r) for r in rows], "next_on": me.week_start + timedelta(days=7)}


class Decision(BaseModel):
    accept: bool


@router.post("/suggestions/{suggestion_id}")
def decide(suggestion_id: UUID, body: Decision, me: Me, db: Db):
    s = db.get(Suggestion, suggestion_id)
    review = db.get(WeeklyReview, s.review_id) if s else None
    if not review or review.user_id != me.id:
        raise not_found("That suggestion")
    if s.status != "open":
        raise ApiError(409, "already_decided", "You have already answered this suggestion.")
    s.status = "accepted" if body.accept else "rejected"
    if body.accept:
        next_week = me.week_start + timedelta(days=7)
        change = {k: v for k, v in s.change.items() if k in ("minutes", "days", "load_factor", "activities", "water_every_minutes")}
        for key, value in change.items():
            setattr(me.profile, key, value)
        db.flush()
        if set(change) - {"water_every_minutes"}:
            planner.generate_week(db, me.id, me.profile, me.age, next_week, not_before=me.today)
        if s.change.get("plan_meals"):
            taken = {(i.day, i.slot) for i in db.scalars(select(MealPlanItem).where(
                MealPlanItem.user_id == me.id, MealPlanItem.day >= next_week, MealPlanItem.day < next_week + timedelta(days=7)))}
            for n in range(7):
                day = next_week + timedelta(days=n)
                slots = [x for x in ("breakfast", "morning", "lunch", "evening", "dinner") if (day, x) not in taken]
                if slots:
                    plan_meals(db, me.id, me.profile, day, 1, slots=slots)
    db.commit()
    return {"status": s.status}


# ------------------------------------------------------------------ challenges
@router.get("/challenges")
def challenges(me: Me, db: Db):
    rows = db.scalars(select(Challenge).order_by(Challenge.premium, Challenge.days)).all()
    return {"premium": TIERS[tier_of(db, me.id)]["premium_challenges"], "mine": [challenge_view(e, me.today) for e in enrolments(db, me, None)],
            "badges": [{"title": b.title, "earned_at": b.earned_at} for b in db.scalars(select(Badge).where(Badge.user_id == me.id))],
            "all": [{"slug": c.slug, "title": c.title, "summary": c.summary, "days": c.days, "area": c.area, "badge": c.badge,
                     "premium": c.premium, "tasks": c.tasks} for c in rows]}


@router.post("/challenges/{slug}/join", status_code=201)
def join(slug: str, me: Me, db: Db):
    c = db.get(Challenge, slug)
    if not c:
        raise not_found("That challenge")
    if c.premium:
        plans.require(db, me.id, "premium_challenges")
    if any(e.challenge_slug == slug for e in enrolments(db, me)):
        raise ApiError(409, "already_joined", "You have already joined this challenge.")
    e = Enrolment(user_id=me.id, challenge=c, challenge_slug=slug, started_on=me.today)
    db.add(e)
    db.commit()
    return challenge_view(e, me.today)


def own_enrolment(db, me, enrolment_id: UUID) -> Enrolment:
    e = db.get(Enrolment, enrolment_id)
    if not e or e.user_id != me.id:
        raise not_found("That challenge")
    return e


class Tick(BaseModel):
    done: bool


@router.put("/enrolments/{enrolment_id}/today", dependencies=[Once])
def tick(enrolment_id: UUID, body: Tick, me: Me, db: Db):
    e = own_enrolment(db, me, enrolment_id)
    if e.status != "active":
        raise ApiError(409, "not_active", "This challenge is not active.")
    if body.done:
        db.execute(insert(ChallengeCheckin).values(enrolment_id=e.id, day=me.today).on_conflict_do_nothing())
    else:
        db.query(ChallengeCheckin).filter_by(enrolment_id=e.id, day=me.today).delete()
    db.flush()
    db.expire(e, ["checkins"])
    earned = None
    if len(e.checkins) >= e.challenge.days:
        e.status, earned = "completed", e.challenge.badge
        db.execute(insert(Badge).values(user_id=me.id, code=e.challenge_slug, title=earned).on_conflict_do_nothing())
        db.add(Notification(user_id=me.id, kind="challenge", title="You earned a badge", detail=earned, link="/app/challenges"))
    db.commit()
    return {**challenge_view(e, me.today), "earned": earned}


class EnrolmentPatch(BaseModel):
    remind_at: time | None = None
    leave: bool = False


@router.patch("/enrolments/{enrolment_id}")
def edit_enrolment(enrolment_id: UUID, body: EnrolmentPatch, me: Me, db: Db):
    e = own_enrolment(db, me, enrolment_id)
    if body.leave:
        e.status = "left"
    elif "remind_at" in body.model_fields_set:
        e.remind_at = body.remind_at
    db.commit()
    return challenge_view(e, me.today)


# ------------------------------------------------------------------ vision board
Category = Literal["fitness", "activity", "sport", "food", "habit", "travel", "wellness"]


class CardIn(BaseModel):
    kind: Literal["goal", "note", "image"]
    category: Category = "wellness"
    text: str = Field("", max_length=400)
    upload_id: UUID | None = None
    x: float = Field(5, ge=0, le=95)
    y: float = Field(5, ge=0, le=95)
    w: float = Field(26, ge=12, le=70)


class CardPatch(BaseModel):
    category: Category | None = None
    text: str | None = Field(None, max_length=400)
    x: float | None = Field(None, ge=0, le=95)
    y: float | None = Field(None, ge=0, le=95)
    w: float | None = Field(None, ge=12, le=70)
    z: int | None = Field(None, ge=0, le=10000)
    done: bool | None = None


class BoardPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=80)
    background: Literal["peach", "mint", "sky", "lilac", "mango", "pink"] | None = None


def card_view(c: VisionCard) -> dict:
    return {k: getattr(c, k) for k in ("id", "kind", "category", "text", "upload_id", "x", "y", "w", "z", "done")}


def get_board(db, me) -> VisionBoard:
    plans.require(db, me.id, "vision")
    b = db.scalar(select(VisionBoard).where(VisionBoard.user_id == me.id).order_by(VisionBoard.updated_at.desc()))
    if not b:
        b = VisionBoard(user_id=me.id, title="My year ahead")
        db.add(b)
        db.commit()
    return b


def own_card(db, me, card_id: UUID) -> VisionCard:
    c = db.get(VisionCard, card_id)
    if not c or c.board_id != get_board(db, me).id:
        raise not_found("That card")
    return c


@router.get("/vision")
def vision(me: Me, db: Db):
    b = get_board(db, me)
    p = me.profile
    per_week = len(p.days)
    recent = stats.summary(db, me.id, me.today - timedelta(days=27), me.today, me.today)
    share = (recent["completion"] if recent["completion"] is not None else 70) / 100
    journey = [{"months": m, "sessions": round(per_week * m * 52 / 12 * share), "minutes": round(per_week * m * 52 / 12 * share * p.minutes),
                "recipes": m * 4, "new_skills": m} for m in (3, 6)]
    return {"id": b.id, "title": b.title, "background": b.background, "cards": [card_view(c) for c in b.cards], "journey": journey,
            "journey_basis": {"per_week": per_week, "minutes": p.minutes, "share": round(share * 100), "from_history": recent["completion"] is not None}}


@router.patch("/vision")
def edit_board(body: BoardPatch, me: Me, db: Db):
    b = get_board(db, me)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(b, k, v)
    db.commit()
    return {"title": b.title, "background": b.background}


@router.post("/vision/cards", status_code=201)
def add_card(body: CardIn, me: Me, db: Db):
    b = get_board(db, me)
    if len(b.cards) >= 60:
        raise ApiError(422, "board_full", "This board is full. Remove a card to add another.")
    if body.kind == "image":
        up = db.get(Upload, body.upload_id) if body.upload_id else None
        if not up or up.user_id != me.id:
            raise not_found("That picture")
    elif not body.text.strip():
        raise ApiError(422, "empty_card", "Please write something on the card.")
    c = VisionCard(board_id=b.id, z=max((x.z for x in b.cards), default=0) + 1, **body.model_dump())
    db.add(c)
    b.updated_at = utcnow()
    db.commit()
    return card_view(c)


@router.patch("/vision/cards/{card_id}", dependencies=[Once])
def edit_card(card_id: UUID, body: CardPatch, me: Me, db: Db):
    c = own_card(db, me, card_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(c, k, v)
    db.commit()
    return card_view(c)


@router.delete("/vision/cards/{card_id}")
def delete_card(card_id: UUID, me: Me, db: Db):
    db.delete(own_card(db, me, card_id))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ uploads
def upload_view(u: Upload) -> dict:
    return {"id": u.id, "purpose": u.purpose, "name": u.original_name, "bytes": u.stored_bytes, "received": u.received_bytes,
            "width": u.width, "height": u.height, "created_at": u.created_at, "url": f"/api/uploads/{u.id}/file"}


@router.get("/uploads")
def uploads(me: Me, db: Db):
    rows = db.scalars(select(Upload).where(Upload.user_id == me.id).order_by(Upload.created_at.desc()).limit(200))
    return {"usage": storage.usage(db, me.id, me.today), "items": [upload_view(u) for u in rows]}


@router.post("/uploads", status_code=201)
def upload(me: Guarded, db: Db, file: Annotated[UploadFile, File()], purpose: Annotated[Literal["meal", "vision"], Form()],
           consent: Annotated[bool, Form()] = False):
    if not consent:
        raise ApiError(422, "consent_required", "Please agree to how this picture will be stored before uploading it.")
    row = storage.save_image(db, me.id, me.today, file, purpose)
    db.commit()
    return upload_view(row)


def own_upload(db, me, upload_id: UUID) -> Upload:
    row = db.get(Upload, upload_id)
    if not row or row.user_id != me.id:
        raise not_found("That picture")
    return row


@router.get("/uploads/{upload_id}/file")
def upload_file(upload_id: UUID, me: Me, db: Db):
    row = own_upload(db, me, upload_id)
    try:
        data = storage.read(row)
    except FileNotFoundError:
        raise not_found("That picture")
    return Response(data, media_type=row.mime, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.delete("/uploads/{upload_id}")
def delete_upload(upload_id: UUID, me: Me, db: Db):
    row = own_upload(db, me, upload_id)
    path = row.path
    db.delete(row)
    db.commit()
    storage.remove_many([path])
    return {"ok": True}


# ------------------------------------------------------------------ subscription
@router.get("/subscription")
def subscription(me: Me, db: Db):
    s = db.get(Subscription, me.id)
    return {"tier": s.tier, "mode": s.mode, "started_at": s.started_at, "payments": payments.mode(), "usage": storage.usage(db, me.id, me.today)}


class Choose(BaseModel):
    tier: Literal["basic", "advanced", "premium"]


@router.post("/subscription")
def choose(body: Choose, me: Me, db: Db):
    """Test mode switches the plan and says that no payment was taken. With Stripe, only the signed webhook upgrades it."""
    s = db.get(Subscription, me.id)
    if payments.mode() == "test" or me.user.is_demo:
        s.tier, s.mode, s.started_at = body.tier, "free" if body.tier == "basic" else "test", utcnow()
        db.commit()
        return {"tier": s.tier, "mode": s.mode}
    if me.is_minor:
        raise ApiError(403, "adult_needed", "A parent or guardian needs to manage paid plans.")
    if body.tier == "basic":
        if s.external_id:
            payments.cancel(s.external_id)
        s.tier, s.mode, s.external_id = "basic", "free", None
        db.commit()
        return {"tier": s.tier, "mode": s.mode}
    return {"checkout_url": payments.checkout(me.user, body.tier)}


@router.post("/webhooks/stripe", include_in_schema=False)
async def stripe_webhook(request: Request, db: Db):
    event = payments.verified_event(await request.body(), request.headers.get("stripe-signature", ""))
    obj = event["data"]["object"]
    if event["type"] == "checkout.session.completed" and obj.get("payment_status") in ("paid", "no_payment_required"):
        s, tier = db.get(Subscription, UUID(obj["client_reference_id"])), obj["metadata"]["tier"]
        if s and tier in TIERS:
            s.tier, s.mode, s.external_id, s.started_at = tier, "live", obj.get("subscription"), utcnow()
    elif event["type"] == "customer.subscription.deleted":
        s = db.scalar(select(Subscription).where(Subscription.external_id == obj["id"]))
        if s:
            s.tier, s.mode, s.external_id = "basic", "free", None
    db.commit()
    return {"ok": True}


@router.post("/cron/reminders", include_in_schema=False)
def cron(request: Request, db: Db):
    secret = get_settings().cron_secret
    if not secret or not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {secret}"):
        raise ApiError(403, "forbidden", "Not allowed.")
    cleanup.tidy(db)
    return {"sent": push.run_due(db)}

