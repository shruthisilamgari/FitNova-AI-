from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from ..catalog import AREAS, EQUIPMENT, MUSCLES, SPORTS
from ..config import get_settings
from ..deps import Db, Guarded, Me, Once
from ..errors import ApiError, not_found
from ..models import ActivityLog, Exercise, ExerciseDone, ExerciseMark, FormCheck, StepLog, WorkoutItem, WorkoutSession, utcnow
from ..services import devices, planner, plans, videos, words
from .profile import checked_day

router = APIRouter(prefix="/api", tags=["movement"])


def ex_card(e: Exercise) -> dict:
    sets, minutes = planner.suggested(e)
    return {"slug": e.slug, "name": e.name, "kind": e.kind, "summary": e.summary, "muscles": e.muscles, "equipment": e.equipment,
            "places": e.places, "level": e.level, "measure": e.measure, "dose": e.dose, "form_rule": e.form_rule,
            "areas": e.areas, "sets": sets, "minutes": minutes, "video": videos.find(e.slug, e.areas)}


def ex_detail(e: Exercise) -> dict:
    out = {**ex_card(e), "start": e.start, "steps": e.steps, "inhale": e.inhale, "exhale": e.exhale, "cues": e.cues,
           "mistakes": e.mistakes, "benefits": e.benefits, "easier": e.easier, "harder": e.harder, "safety": e.safety, "min_age": e.min_age}
    if not out["video"] and not get_settings().is_production:  # tells whoever builds the app where the missing file goes
        out["video_file"] = f"frontend/videos/{videos.standard_name(e.slug, e.areas)}"
    return out


class Marks:
    """What the member did with each exercise: favourites, and the days it was completed in the library or in a plan."""

    def __init__(self, db, me):
        self.today = me.today
        self.favourites = set(db.scalars(select(ExerciseMark.exercise_slug).where(ExerciseMark.user_id == me.id, ExerciseMark.favourite)))
        library = select(ExerciseDone.exercise_slug.label("slug"), ExerciseDone.day.label("day")).where(ExerciseDone.user_id == me.id)
        plan = select(WorkoutItem.exercise_slug, WorkoutSession.day).join(WorkoutSession, WorkoutItem.session_id == WorkoutSession.id).where(
            WorkoutSession.user_id == me.id, WorkoutItem.done)
        both = library.union(plan).subquery()
        self.done = {slug: (days, last) for slug, days, last in db.execute(
            select(both.c.slug, func.count(), func.max(both.c.day)).group_by(both.c.slug))}

    def card(self, e: Exercise) -> dict:
        days, last = self.done.get(e.slug, (0, None))
        return {**ex_card(e), "favourite": e.slug in self.favourites, "done_days": days, "last_done": last, "done_today": last == self.today}


# Words people type that are not in the exercises themselves.
ALSO = {"arm": ("biceps", "triceps"), "arms": ("biceps", "triceps"), "ab": ("core", "obliques"), "abs": ("core", "obliques"),
        "belly": ("core",), "stomach": ("core",), "bum": ("glutes",), "butt": ("glutes",), "quads": ("thighs",), "quadriceps": ("thighs",),
        "lats": ("upper back",), "grip": ("forearms",)}


@router.get("/exercises")
def exercises(me: Me, db: Db, q: str = Query("", max_length=60), area: str = "", muscle: str = "", equipment: str = "", kind: str = "", place: str = "",
              level: int = Query(0, ge=0, le=3), favourite: bool = False, completed: bool = False, video: bool = False):
    stmt = select(Exercise).where(Exercise.min_age <= me.age)
    if area:
        stmt = stmt.where(Exercise.areas.contains([area]))
    if muscle:
        stmt = stmt.where(Exercise.muscles.contains([muscle]))
    if equipment:
        stmt = stmt.where(func.cardinality(Exercise.equipment) == 0 if equipment == "none" else Exercise.equipment.contains([equipment]))
    if kind:
        stmt = stmt.where(Exercise.kind == kind)
    if place:
        stmt = stmt.where(Exercise.places.contains([place]))
    if level:
        stmt = stmt.where(Exercise.level == level)
    for word in q.split():
        same = words.english(word, me.profile.language)
        muscles = [s.lower() for s in same] + [m for s in (word, *same) for m in ALSO.get(s.lower(), ())]
        stmt = stmt.where(or_(Exercise.name.icontains(word, autoescape=True), Exercise.summary.icontains(word, autoescape=True),
                              Exercise.name.in_(same), Exercise.summary.in_(same), Exercise.muscles.overlap(muscles),
                              func.array_to_string(Exercise.muscles, " ").icontains(word, autoescape=True)))
    marks = Marks(db, me)
    rows = [marks.card(e) for e in db.scalars(stmt.order_by(Exercise.level, Exercise.name))]
    rows = [r for r in rows if (r["favourite"] or not favourite) and (r["done_days"] or not completed) and (r["video"] or not video)]
    order = list(AREAS)  # category by category; inside one, the exercises that belong to it come before those that also train it
    return sorted(rows, key=lambda r: r["areas"][0] != area if area else order.index(r["areas"][0]))


@router.get("/exercises/library")
def exercise_library(me: Me, db: Db):
    """What the library page needs besides the exercises: how many there are of each kind, and what the member saved or opened."""
    rows, marks = db.scalars(select(Exercise).where(Exercise.min_age <= me.age)).all(), Marks(db, me)
    own = {e.slug: e for e in rows}

    def count(names, key):
        return [{"id": n, "count": c} for n in names if (c := sum(n in key(e) for e in rows))]

    recent = db.scalars(select(ExerciseMark.exercise_slug).where(ExerciseMark.user_id == me.id, ExerciseMark.viewed_at.isnot(None))
                        .order_by(ExerciseMark.viewed_at.desc()).limit(12))
    return {"total": len(rows), "areas": count(AREAS, lambda e: e.areas), "muscles": count(MUSCLES, lambda e: e.muscles),
            "equipment": [{"id": "none", "count": sum(not e.equipment for e in rows)}, *count(EQUIPMENT, lambda e: e.equipment)],
            "recent": [marks.card(own[s]) for s in recent if s in own], "favourites": len(marks.favourites & own.keys()),
            "completed": len(marks.done.keys() & own.keys()), "videos": sum(bool(videos.find(e.slug, e.areas)) for e in rows)}


def find_exercise(db, me, slug: str) -> Exercise:
    e = db.get(Exercise, slug)
    if not e or e.min_age > me.age:
        raise not_found("That exercise")
    return e


@router.get("/exercises/{slug}")
def exercise(slug: str, me: Me, db: Db):
    e = find_exercise(db, me, slug)
    db.execute(insert(ExerciseMark).values(user_id=me.id, exercise_slug=slug, viewed_at=utcnow())
               .on_conflict_do_update(index_elements=["user_id", "exercise_slug"], set_={"viewed_at": utcnow()}))
    db.commit()
    similar = db.scalars(select(Exercise).where(Exercise.slug != slug, Exercise.min_age <= me.age, or_(
        Exercise.areas.overlap(e.areas[:1]), Exercise.pattern == e.pattern)).order_by(
        ~Exercise.areas.overlap(e.areas[:1]), Exercise.pattern != e.pattern, func.random()).limit(4)).all()
    marks = Marks(db, me)
    in_library = db.get(ExerciseDone, (me.id, me.today, slug)) is not None
    card = marks.card(e)
    return {**card, **ex_detail(e), "done_in_plan": card["done_today"] and not in_library, "similar": [marks.card(s) for s in similar]}


class Favourite(BaseModel):
    on: bool


@router.put("/exercises/{slug}/favourite", dependencies=[Once])
def exercise_favourite(slug: str, body: Favourite, me: Me, db: Db):
    find_exercise(db, me, slug)
    db.execute(insert(ExerciseMark).values(user_id=me.id, exercise_slug=slug, favourite=body.on)
               .on_conflict_do_update(index_elements=["user_id", "exercise_slug"], set_={"favourite": body.on}))
    db.commit()
    return {"favourite": body.on}


class Completed(BaseModel):
    on: bool
    day: date | None = None


@router.put("/exercises/{slug}/completed", dependencies=[Once])
def exercise_completed(slug: str, body: Completed, me: Me, db: Db):
    """One tick per exercise and day. The day may be in the past, because a tick made offline arrives later."""
    e, day = find_exercise(db, me, slug), checked_day(body.day, me.today)
    if body.on:
        db.execute(insert(ExerciseDone).values(user_id=me.id, exercise_slug=slug, day=day, minutes=planner.suggested(e)[1]).on_conflict_do_nothing())
    else:
        db.execute(delete(ExerciseDone).where(ExerciseDone.user_id == me.id, ExerciseDone.exercise_slug == slug, ExerciseDone.day == day))
    db.commit()
    card = Marks(db, me).card(e)
    return {k: card[k] for k in ("done_today", "done_days", "last_done")}


# ------------------------------------------------------------------ plan
def session_view(s: WorkoutSession, full: bool = False) -> dict:
    out = {"id": s.id, "day": s.day, "title": s.title, "focus": s.focus, "place": s.place, "week": s.week, "minutes": s.minutes,
           "status": s.status, "effort": s.effort, "minutes_done": s.minutes_done, "note": s.note,
           "count": len(s.items), "done_count": sum(i.done for i in s.items)}
    if full:
        out["items"] = [{"id": i.id, "part": i.part, "sets": i.sets, "amount": i.amount, "done": i.done, "exercise": ex_card(i.exercise)}
                        for i in s.items]
    return out


def own_session(db, me, session_id: UUID) -> WorkoutSession:
    row = db.get(WorkoutSession, session_id)
    if not row or row.user_id != me.id:
        raise not_found("That workout")
    return row


def own_item(db, me, item_id: UUID) -> tuple[WorkoutSession, WorkoutItem]:
    item = db.get(WorkoutItem, item_id)
    if not item:
        raise not_found("That exercise")
    return own_session(db, me, item.session_id), item


@router.get("/workouts")
def workouts(me: Me, db: Db, start: date | None = None, days: int = Query(7, ge=1, le=62)):
    planner.ensure_schedule(db, me.id, me.profile, me.age, me.today)
    start = start or me.week_start
    rows = db.scalars(select(WorkoutSession).where(WorkoutSession.user_id == me.id, WorkoutSession.day >= start,
                                                   WorkoutSession.day < start + timedelta(days=days)).order_by(WorkoutSession.day))
    return {"start": start, "programme": planner.programme(me.profile, me.today), "sessions": [session_view(s) for s in rows]}


class Regenerate(BaseModel):
    start: date


@router.post("/workouts/generate")
def regenerate(body: Regenerate, me: Me, db: Db):
    """Draw a different week. Finished and skipped sessions stay."""
    monday = body.start - timedelta(days=body.start.weekday())
    if monday not in (me.week_start, me.week_start + timedelta(days=7)):
        raise ApiError(422, "bad_week", "You can rebuild this week or next week. Later weeks are planned from your progress.")
    planner.generate_week(db, me.id, me.profile, me.age, monday, not_before=me.today, salt=int(utcnow().timestamp()))
    db.commit()
    return workouts(me, db, monday, 7)


@router.get("/workouts/{session_id}")
def workout(session_id: UUID, me: Me, db: Db):
    return session_view(own_session(db, me, session_id), full=True)


class SessionPatch(BaseModel):
    status: Literal["planned", "done", "skipped"] | None = None
    effort: int | None = Field(None, ge=1, le=5)
    minutes_done: int | None = Field(None, ge=1, le=600)
    note: str | None = Field(None, max_length=500)
    day: date | None = None


@router.patch("/workouts/{session_id}", dependencies=[Once])
def edit_workout(session_id: UUID, body: SessionPatch, me: Me, db: Db):
    s = own_session(db, me, session_id)
    if body.day:
        if body.day < me.today or body.day > me.today + timedelta(days=30):
            raise ApiError(422, "bad_day", "Please choose a day within the next month.")
        s.day = body.day
    if body.status:
        if body.status == "done" and s.day > me.today:
            raise ApiError(422, "future_workout", "You can finish this workout on its day, or move it to today first.")
        s.status = body.status
        s.completed_at = utcnow() if body.status == "done" else None
    for key in ("effort", "minutes_done", "note"):
        if getattr(body, key) is not None:
            setattr(s, key, getattr(body, key))
    db.commit()
    return session_view(s, full=True)


class ItemPatch(BaseModel):
    done: bool | None = None
    sets: int | None = Field(None, ge=1, le=8)
    amount: int | None = Field(None, ge=1, le=600)


@router.patch("/workout-items/{item_id}", dependencies=[Once])
def edit_item(item_id: UUID, body: ItemPatch, me: Me, db: Db):
    s, item = own_item(db, me, item_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(item, key, value)
    s.minutes = planner.minutes_of(s.items)
    db.commit()
    return session_view(s, full=True)


@router.get("/workout-items/{item_id}/options")
def item_options(item_id: UUID, me: Me, db: Db):
    s, item = own_item(db, me, item_id)
    return [ex_card(e) for e in planner.alternatives(db, me.profile, item, s.place, me.age, {i.exercise_slug for i in s.items})]


class Swap(BaseModel):
    slug: str
    avoid_old: bool = False


@router.post("/workout-items/{item_id}/swap")
def swap_item(item_id: UUID, body: Swap, me: Me, db: Db):
    s, item = own_item(db, me, item_id)
    new = db.get(Exercise, body.slug)
    if not new or new.min_age > me.age:
        raise not_found("That exercise")
    if body.avoid_old:
        me.profile.avoid_exercises = sorted({*me.profile.avoid_exercises, item.exercise_slug})
    if new.measure != item.exercise.measure:
        item.amount = new.dose
        item.sets = 1 if new.measure == "mins" else item.sets
    item.exercise_slug, item.exercise, item.done = new.slug, new, False
    s.minutes = planner.minutes_of(s.items)
    db.commit()
    return session_view(s, full=True)


@router.delete("/workout-items/{item_id}")
def remove_item(item_id: UUID, me: Me, db: Db):
    s, item = own_item(db, me, item_id)
    if len(s.items) == 1:
        raise ApiError(422, "last_exercise", "A workout needs at least one exercise. You can skip the whole workout instead.")
    s.items.remove(item)
    s.minutes = planner.minutes_of(s.items)
    db.commit()
    return session_view(s, full=True)


class AddItem(BaseModel):
    slug: str


@router.post("/workouts/{session_id}/items", status_code=201)
def add_item(session_id: UUID, body: AddItem, me: Me, db: Db):
    s, e = own_session(db, me, session_id), db.get(Exercise, body.slug)
    if not e or e.min_age > me.age:
        raise not_found("That exercise")
    if len(s.items) >= 16:
        raise ApiError(422, "full_workout", "This workout already has plenty in it.")
    s.items.append(WorkoutItem(position=max((i.position for i in s.items), default=0) + 1, exercise=e, exercise_slug=e.slug,
                               sets=1 if e.measure == "mins" else 2, amount=e.dose))
    s.minutes = planner.minutes_of(s.items)
    db.commit()
    return session_view(s, full=True)


# ------------------------------------------------------------------ sports and steps
class ActivityIn(BaseModel):
    sport: str
    minutes: int = Field(ge=1, le=720)
    day: date | None = None
    completed: bool = True
    note: str = Field("", max_length=300)


def activity_view(a: ActivityLog) -> dict:
    return {"id": a.id, "sport": a.sport, "minutes": a.minutes, "day": a.day, "completed": a.completed, "note": a.note}


@router.get("/activity")
def activity(me: Me, db: Db, days: int = Query(28, ge=7, le=366)):
    since = me.today - timedelta(days=days - 1)
    rows = db.scalars(select(ActivityLog).where(ActivityLog.user_id == me.id, ActivityLog.day >= since).order_by(ActivityLog.day.desc())).all()
    steps = db.scalars(select(StepLog).where(StepLog.user_id == me.id, StepLog.day >= since).order_by(StepLog.day)).all()
    return {"items": [activity_view(a) for a in rows], "track_steps": me.profile.track_steps,
            "steps": [{"day": s.day, "steps": s.steps, "source": s.source} for s in steps]}


@router.post("/activity", status_code=201, dependencies=[Once])
def add_activity(body: ActivityIn, me: Me, db: Db):
    if body.sport not in SPORTS:
        raise ApiError(422, "sport", "Please choose a sport from the list.")
    row = ActivityLog(user_id=me.id, sport=body.sport, minutes=body.minutes, day=checked_day(body.day, me.today),
                      completed=body.completed, note=body.note)
    db.add(row)
    db.commit()
    return activity_view(row)


@router.delete("/activity/{log_id}")
def delete_activity(log_id: UUID, me: Me, db: Db):
    row = db.get(ActivityLog, log_id)
    if not row or row.user_id != me.id:
        raise not_found("That entry")
    db.delete(row)
    db.commit()
    return {"ok": True}


class StepsIn(BaseModel):
    steps: int = Field(ge=0, le=100000)
    day: date | None = None


@router.put("/steps", dependencies=[Once])
def set_steps(body: StepsIn, me: Me, db: Db):
    day = checked_day(body.day, me.today)
    db.execute(insert(StepLog).values(user_id=me.id, day=day, steps=body.steps, source="manual")
               .on_conflict_do_update(index_elements=["user_id", "day", "source"], set_={"steps": body.steps}))
    db.commit()
    return {"day": day, "steps": body.steps}


# ------------------------------------------------------------------ connected devices
@router.get("/devices")
def list_devices(me: Me, db: Db):
    return devices.listing(db, me.id)


@router.post("/devices/google-health/connect")
def connect_google(me: Guarded, db: Db):
    return {"url": devices.begin_google(db, me.id)}


@router.get("/devices/google-health/callback", include_in_schema=False)
def google_callback(me: Me, db: Db, state: str = "", code: str = "", error: str = ""):
    result = "declined"
    if code and not error:
        try:
            devices.finish_google(db, me.id, code, state)
            result = "connected"
        except ApiError:
            result = "error"
    return RedirectResponse(f"{get_settings().app_url.rstrip('/')}/app/devices?result={result}", status_code=303)


@router.post("/devices/google-health/sync")
def sync_google(me: Me, db: Db):
    return {"days": devices.sync_google(db, me.id, today=me.today)}


@router.delete("/devices/google-health")
def disconnect_google(me: Me, db: Db):
    devices.disconnect(db, me.id)
    return {"ok": True}


# ------------------------------------------------------------------ form checks (numbers only, never images)
class FormIn(BaseModel):
    movement: Literal["squat", "lunge", "plank", "press", "tree", "warrior2", "mountain", "armraise", "sidebend"]
    reps: int = Field(0, ge=0, le=500)
    seconds: int = Field(0, ge=0, le=3600)
    visibility: float = Field(0, ge=0, le=1)
    observations: list[str] = Field(default_factory=list, max_length=8)


@router.get("/form-checks")
def form_checks(me: Guarded, db: Db):
    plans.require(db, me.id, "form")
    rows = db.scalars(select(FormCheck).where(FormCheck.user_id == me.id).order_by(FormCheck.created_at.desc()).limit(12))
    return [{"id": r.id, "movement": r.movement, "reps": r.reps, "seconds": r.seconds, "visibility": r.visibility,
             "observations": r.observations, "created_at": r.created_at} for r in rows]


@router.post("/form-checks", status_code=201)
def save_form(body: FormIn, me: Guarded, db: Db):
    plans.require(db, me.id, "form")
    db.add(FormCheck(user_id=me.id, **{**body.model_dump(), "observations": [o[:160] for o in body.observations]}))
    db.commit()
    return {"ok": True}
