import random
from datetime import date, time, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from ..catalog import SLOTS
from ..deps import Db, Me, Once
from ..errors import ApiError, not_found
from ..models import Food, MealLog, MealPlanItem, MealReminder, Recipe, ReminderEvent, ShoppingItem, Upload, WaterLog, utcnow
from ..services.meals import analyse_gaps, in_usual_order
from ..services.nutrition import (
    GROUP_BY_AISLE, SOURCE, add_up, nutrients_for, plan_meals, score, season_for, shopping_from, tidy, candidates, visible_to,
)
from ..services.stats import food_groups
from .profile import checked_day
from .recipes import card, favourites_of

router = APIRouter(prefix="/api", tags=["meals"])
Slot = Literal["breakfast", "morning", "lunch", "evening", "dinner"]
LogSlot = Literal["breakfast", "morning", "lunch", "evening", "dinner", "drink"]


# ------------------------------------------------------------------ meal plan
def plan_view(i: MealPlanItem, me, marks) -> dict:
    return {"id": i.id, "day": i.day, "slot": i.slot, "custom_title": i.custom_title, "note": i.note,
            "recipe": card(i.recipe, me, marks) if i.recipe else None}


def plan_rows(db, me, start: date, days: int):
    return db.scalars(select(MealPlanItem).where(MealPlanItem.user_id == me.id, MealPlanItem.day >= start,
                                                 MealPlanItem.day < start + timedelta(days=days))).all()


@router.get("/meal-plan")
def get_plan(me: Me, db: Db, start: date | None = None, days: int = Query(7, ge=1, le=31)):
    start = start or me.week_start
    marks = favourites_of(db, me.id)
    return {"start": start, "season": season_for(start), "items": [plan_view(i, me, marks) for i in plan_rows(db, me, start, days)]}


class PlanRequest(BaseModel):
    start: date
    days: int = Field(ge=1, le=7)
    slots: list[Slot] = Field(default_factory=lambda: list(SLOTS), min_length=1)
    season: Literal["summer", "monsoon", "winter"] | None = None


@router.post("/meal-plan/generate")
def generate_plan(body: PlanRequest, me: Me, db: Db):
    if not me.today - timedelta(days=7) <= body.start <= me.today + timedelta(days=60):
        raise ApiError(422, "bad_day", "Please choose a day within the next two months.")
    items = plan_meals(db, me.id, me.profile, body.start, body.days, slots=body.slots, season=body.season)
    db.commit()
    marks = favourites_of(db, me.id)
    empty = sorted(set(body.slots) - {i.slot for i in items})
    return {"items": [plan_view(i, me, marks) for i in items], "no_match": empty}


class PlanItem(BaseModel):
    day: date
    slot: Slot
    recipe_slug: str | None = None
    custom_title: str = Field("", max_length=140)
    note: str = Field("", max_length=300)


@router.put("/meal-plan/item", dependencies=[Once])
def set_item(body: PlanItem, me: Me, db: Db):
    recipe = db.scalar(select(Recipe).where(Recipe.slug == body.recipe_slug, visible_to(me.id))) if body.recipe_slug else None
    if body.recipe_slug and not recipe:
        raise not_found("That recipe")
    if not recipe and not body.custom_title.strip():
        raise ApiError(422, "empty_meal", "Please choose a recipe or write a meal.")
    values = {"recipe_id": recipe.id if recipe else None, "custom_title": "" if recipe else body.custom_title.strip(), "note": body.note}
    db.execute(insert(MealPlanItem).values(user_id=me.id, day=body.day, slot=body.slot, **values)
               .on_conflict_do_update(index_elements=["user_id", "day", "slot"], set_=values))
    db.commit()
    row = db.scalar(select(MealPlanItem).where(MealPlanItem.user_id == me.id, MealPlanItem.day == body.day, MealPlanItem.slot == body.slot))
    return plan_view(row, me, favourites_of(db, me.id))


def own_item(db, me, item_id: UUID) -> MealPlanItem:
    row = db.get(MealPlanItem, item_id)
    if not row or row.user_id != me.id:
        raise not_found("That meal")
    return row


@router.get("/meal-plan/item/{item_id}/options")
def swap_options(item_id: UUID, me: Me, db: Db):
    row = own_item(db, me, item_id)
    marks, rng = favourites_of(db, me.id), random.Random()
    pool = [r for r in candidates(db, me.id, me.profile, row.slot) if r.id != row.recipe_id]
    pool.sort(key=lambda r: -score(r, me.profile, season_for(row.day), marks, {}, rng))
    return [card(r, me, marks) for r in pool[:6]]


@router.delete("/meal-plan/item/{item_id}")
def clear_item(item_id: UUID, me: Me, db: Db):
    db.delete(own_item(db, me, item_id))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ shopping list
@router.get("/shopping")
def shopping(me: Me, db: Db):
    rows = db.scalars(select(ShoppingItem).where(ShoppingItem.user_id == me.id).order_by(ShoppingItem.done, ShoppingItem.aisle, ShoppingItem.label))
    return [{"id": r.id, "label": r.label, "amount": r.amount, "aisle": r.aisle, "done": r.done} for r in rows]


class FromPlan(BaseModel):
    start: date
    days: int = Field(ge=1, le=14)
    people: int = Field(1, ge=1, le=12)


@router.post("/shopping/from-plan")
def shopping_plan(body: FromPlan, me: Me, db: Db):
    """Replace the unticked list with everything the planned recipes need."""
    planned = [(i.recipe, body.people / i.recipe.servings) for i in plan_rows(db, me, body.start, body.days) if i.recipe]
    if not planned:
        raise ApiError(422, "empty_plan", "There are no planned recipes on those days yet.")
    rows = shopping_from(planned, {f.key: f for f in db.scalars(select(Food))})
    db.execute(delete(ShoppingItem).where(ShoppingItem.user_id == me.id, ShoppingItem.done.is_(False), ShoppingItem.aisle != "My items"))
    db.add_all(ShoppingItem(user_id=me.id, **r) for r in rows)
    db.commit()
    return {"added": len(rows)}


class ShopIn(BaseModel):
    label: str = Field(min_length=1, max_length=140)
    amount: str = Field("", max_length=80)


@router.post("/shopping", status_code=201, dependencies=[Once])
def add_shopping(body: ShopIn, me: Me, db: Db):
    row = ShoppingItem(user_id=me.id, label=body.label.strip(), amount=body.amount, aisle="My items")
    db.add(row)
    db.commit()
    return {"id": row.id}


class ShopPatch(BaseModel):
    done: bool


@router.patch("/shopping/{item_id}", dependencies=[Once])
def tick_shopping(item_id: UUID, body: ShopPatch, me: Me, db: Db):
    row = db.get(ShoppingItem, item_id)
    if not row or row.user_id != me.id:
        raise not_found()
    row.done = body.done
    db.commit()
    return {"done": row.done}


@router.delete("/shopping")
def clear_shopping(me: Me, db: Db, only_done: bool = True):
    stmt = delete(ShoppingItem).where(ShoppingItem.user_id == me.id)
    db.execute(stmt.where(ShoppingItem.done) if only_done else stmt)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ meal log
class LogIn(BaseModel):
    slot: LogSlot
    day: date | None = None
    title: str = Field("", max_length=160)
    recipe_slug: str | None = None
    food_key: str | None = None
    quantity: float = Field(1, gt=0, le=3000)  # servings of a recipe, or grams of a food
    source: Literal["manual", "photo"] = "manual"
    upload_id: UUID | None = None
    note: str = Field("", max_length=300)
    estimate: dict[str, float] | None = None  # values a member typed in or accepted from a scan


def fill_nutrition(db, me, body: LogIn) -> tuple[str, UUID | None, dict | None]:
    if body.recipe_slug:
        r = db.scalar(select(Recipe).where(Recipe.slug == body.recipe_slug, visible_to(me.id)))
        if not r:
            raise not_found("That recipe")
        if not r.nutrition:
            return r.title, r.id, None
        values = {k: v * body.quantity for k, v in r.nutrition["per_serving"].items()}
        return r.title, r.id, {"values": tidy(values), "groups": r.nutrition["groups"], "source": SOURCE}
    if body.food_key:
        f = db.get(Food, body.food_key)
        if not f or not f.per_100g:
            raise not_found("That food")
        groups = [GROUP_BY_AISLE[f.aisle]] if f.aisle in GROUP_BY_AISLE else []
        return f.name, None, {"values": tidy(nutrients_for(f.per_100g, body.quantity)), "groups": groups, "source": SOURCE}
    if not body.title.strip():
        raise ApiError(422, "empty_meal", "Please name the food you had.")
    if body.estimate and not me.is_minor:
        allowed = {k: max(0, min(v, 20000)) for k, v in body.estimate.items() if k in ("kcal", "protein", "carbs", "fat", "fibre")}
        return body.title.strip(), None, {"values": tidy(allowed), "groups": [], "source": "photo estimate" if body.source == "photo" else "entered by you"}
    return body.title.strip(), None, None


def log_view(r: MealLog, minor: bool) -> dict:
    n = r.nutrition or {}
    return {"id": r.id, "day": r.day, "slot": r.slot, "title": r.title, "quantity": r.quantity, "food_key": r.food_key, "source": r.source,
            "upload_id": r.upload_id, "note": r.note, "groups": n.get("groups", []),
            "nutrition": None if minor or not n.get("values") else {**n["values"], "source": n.get("source")}}


@router.post("/meals", status_code=201, dependencies=[Once])
def log_meal(body: LogIn, me: Me, db: Db):
    day = checked_day(body.day, me.today)
    if body.upload_id:
        up = db.get(Upload, body.upload_id)
        if not up or up.user_id != me.id:
            raise not_found("That photo")
    title, recipe_id, nutrition = fill_nutrition(db, me, body)
    row = MealLog(user_id=me.id, day=day, slot=body.slot, title=title, recipe_id=recipe_id, food_key=body.food_key, quantity=body.quantity,
                  nutrition=nutrition, source=body.source, upload_id=body.upload_id, note=body.note)
    db.add(row)
    db.commit()
    return log_view(row, me.is_minor)


@router.get("/meals")
def meal_day(me: Me, db: Db, day: date | None = None):
    day = day or me.today
    rows = db.scalars(select(MealLog).where(MealLog.user_id == me.id, MealLog.day == day).order_by(MealLog.created_at)).all()
    week = db.scalars(select(MealLog).where(MealLog.user_id == me.id, MealLog.day > day - timedelta(days=7), MealLog.day <= day)).all()
    out = {"day": day, "items": [log_view(r, me.is_minor) for r in rows], "groups": food_groups(rows), "week": [], "totals": None}
    for n in range(7):
        d = day - timedelta(days=6 - n)
        logs = [r for r in week if r.day == d]
        entry = {"day": d, "meals": len({r.slot for r in logs}), "groups": len(food_groups(logs))}
        if not me.is_minor:
            entry["values"] = add_up([(r.nutrition or {}).get("values") for r in logs])
        out["week"].append(entry)
    if not me.is_minor:
        out["totals"] = add_up([(r.nutrition or {}).get("values") for r in rows])
        out["without_values"] = [r.title for r in rows if not (r.nutrition or {}).get("values")]
        out["source"] = SOURCE
    return out


@router.delete("/meals/{log_id}")
def delete_meal(log_id: UUID, me: Me, db: Db):
    if not db.execute(delete(MealLog).where(MealLog.id == log_id, MealLog.user_id == me.id)).rowcount:
        raise not_found("That meal")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ meal times and reminders
def reminder_rows(db, me) -> list[MealReminder]:
    rows = db.scalars(select(MealReminder).where(MealReminder.user_id == me.id)).all()
    return sorted(rows, key=lambda r: list(SLOTS).index(r.slot))


@router.get("/reminders")
def reminders(me: Me, db: Db):
    rows = reminder_rows(db, me)
    events = {e.slot: e for e in db.scalars(select(ReminderEvent).where(
        ReminderEvent.user_id == me.id, ReminderEvent.kind == "meal", ReminderEvent.day == me.today))}
    times = {r.slot: r.at for r in rows}
    return {"day": me.today, "ordered": in_usual_order(times),
            "gaps": analyse_gaps(times, me.profile.meal_gap_min, me.profile.meal_gap_max),
            "items": [{"slot": r.slot, "at": r.at.strftime("%H:%M"), "enabled": r.enabled,
                       "status": events[r.slot].status if r.slot in events else "open",
                       "snooze_until": events[r.slot].snooze_until if r.slot in events else None} for r in rows]}


class ReminderPatch(BaseModel):
    at: time | None = None
    enabled: bool | None = None


@router.patch("/reminders/{slot}", dependencies=[Once])
def edit_reminder(slot: Slot, body: ReminderPatch, me: Me, db: Db):
    row = db.scalar(select(MealReminder).where(MealReminder.user_id == me.id, MealReminder.slot == slot))
    if body.at is not None:
        row.at = body.at.replace(second=0, microsecond=0, tzinfo=None)
        # A changed time may still be ahead today, so an automatic "sent" mark no longer counts.
        db.execute(delete(ReminderEvent).where(ReminderEvent.user_id == me.id, ReminderEvent.slot == slot,
                                               ReminderEvent.day == me.today, ReminderEvent.status.in_(["sent", "snoozed"])))
    if body.enabled is not None:
        row.enabled = body.enabled
    db.commit()
    return reminders(me, db)


class ReminderAction(BaseModel):
    action: Literal["done", "skipped", "snoozed", "open"]
    minutes: int = Field(10, ge=5, le=120)


@router.post("/reminders/{slot}/action", dependencies=[Once])
def act_reminder(slot: Slot, body: ReminderAction, me: Me, db: Db):
    if body.action == "open":
        db.execute(delete(ReminderEvent).where(ReminderEvent.user_id == me.id, ReminderEvent.kind == "meal",
                                               ReminderEvent.slot == slot, ReminderEvent.day == me.today))
    else:
        values = {"status": body.action, "snooze_until": utcnow() + timedelta(minutes=body.minutes) if body.action == "snoozed" else None}
        db.execute(insert(ReminderEvent).values(user_id=me.id, kind="meal", slot=slot, day=me.today, **values)
                   .on_conflict_do_update(index_elements=["user_id", "kind", "slot", "day"], set_=values))
    db.commit()
    return reminders(me, db)


# ------------------------------------------------------------------ water
class WaterIn(BaseModel):
    ml: int = Field(ge=10, le=3000)
    day: date | None = None


@router.get("/water")
def water(me: Me, db: Db, day: date | None = None):
    day = day or me.today
    rows = db.scalars(select(WaterLog).where(WaterLog.user_id == me.id, WaterLog.day > day - timedelta(days=7), WaterLog.day <= day)
                      .order_by(WaterLog.logged_at.desc())).all()
    p = me.profile
    return {"day": day, "goal": p.water_goal_ml, "glass": p.glass_ml, "every": p.water_every_minutes,
            "total": sum(r.ml for r in rows if r.day == day),
            "items": [{"id": r.id, "ml": r.ml, "logged_at": r.logged_at} for r in rows if r.day == day],
            "week": [{"day": d, "ml": sum(r.ml for r in rows if r.day == d)} for d in (day - timedelta(days=6 - n) for n in range(7))]}


@router.post("/water", status_code=201, dependencies=[Once])
def add_water(body: WaterIn, me: Me, db: Db):
    row = WaterLog(user_id=me.id, day=checked_day(body.day, me.today), ml=body.ml, logged_at=me.now)
    db.add(row)
    db.commit()
    return {"id": row.id, "ml": row.ml, "logged_at": row.logged_at}


def own_water(db, me, log_id: UUID) -> WaterLog:
    row = db.get(WaterLog, log_id)
    if not row or row.user_id != me.id:
        raise not_found("That entry")
    return row


@router.patch("/water/{log_id}")
def edit_water(log_id: UUID, body: WaterIn, me: Me, db: Db):
    row = own_water(db, me, log_id)
    row.ml = body.ml
    db.commit()
    return {"id": row.id, "ml": row.ml}


@router.delete("/water/{log_id}")
def delete_water(log_id: UUID, me: Me, db: Db):
    db.delete(own_water(db, me, log_id))
    db.commit()
    return {"ok": True}
