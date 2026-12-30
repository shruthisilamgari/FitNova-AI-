"""Relational schema. Every user-owned row carries user_id with ON DELETE CASCADE,
so deleting an account removes all of its data in one statement."""
import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer,
    LargeBinary, String, Text, Time, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def user_fk(**kw) -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=kw.pop("index", True), **kw)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())


def tags() -> Mapped[list[str]]:
    return mapped_column(ARRAY(String(80)), default=list, server_default="{}")


# ---------------------------------------------------------------- accounts
class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    date_of_birth: Mapped[date] = mapped_column(Date)
    age_assurance: Mapped[str] = mapped_column(String(24), default="self_declared")  # or guardian_confirmed
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()
    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = created()
    last_seen_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmailToken(Base):
    """One-time links: guardian consent and password reset. Only the hash is stored."""
    __tablename__ = "email_tokens"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    purpose: Mapped[str] = mapped_column(String(24))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GuardianConsent(Base):
    __tablename__ = "guardian_consents"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    guardian_name: Mapped[str] = mapped_column(String(120))
    guardian_email: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | granted | declined
    requested_at: Mapped[datetime] = created()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    gender: Mapped[str | None] = mapped_column(String(40))
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)  # never collected under 18
    language: Mapped[str] = mapped_column(String(5), default="en")
    units: Mapped[str] = mapped_column(String(10), default="metric")
    theme: Mapped[str] = mapped_column(String(10), default="system")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    # fitness
    environments: Mapped[list[str]] = tags()
    home_styles: Mapped[list[str]] = tags()
    goals: Mapped[list[str]] = tags()
    level: Mapped[str] = mapped_column(String(16), default="beginner")
    days: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=lambda: [0, 2, 4])  # Monday = 0
    minutes: Mapped[int] = mapped_column(Integer, default=25)
    equipment: Mapped[list[str]] = tags()
    activities: Mapped[list[str]] = tags()
    intensity: Mapped[str] = mapped_column(String(16), default="moderate")
    programme_months: Mapped[int] = mapped_column(Integer, default=3)
    programme_start: Mapped[date | None] = mapped_column(Date)
    load_factor: Mapped[float] = mapped_column(Float, default=1.0)  # changed only by accepted suggestions
    avoid_exercises: Mapped[list[str]] = tags()
    # nutrition
    diet: Mapped[str] = mapped_column(String(12), default="vegetarian")
    allergies: Mapped[list[str]] = tags()
    intolerances: Mapped[list[str]] = tags()
    dislikes: Mapped[list[str]] = tags()
    cuisines: Mapped[list[str]] = tags()
    budget: Mapped[str] = mapped_column(String(12), default="medium")
    pantry: Mapped[list[str]] = tags()
    max_cook_minutes: Mapped[int] = mapped_column(Integer, default=45)
    # trackers and notices
    track_steps: Mapped[bool] = mapped_column(Boolean, default=False)
    water_goal_ml: Mapped[int | None] = mapped_column(Integer)
    water_every_minutes: Mapped[int] = mapped_column(Integer, default=0)  # 0 = reminders off
    glass_ml: Mapped[int] = mapped_column(Integer, default=250)
    notify_browser: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_sound: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_vibrate: Mapped[bool] = mapped_column(Boolean, default=True)
    ai_context: Mapped[bool] = mapped_column(Boolean, default=True)  # companion may use profile data
    meal_gap_min: Mapped[int] = mapped_column(Integer, default=120)
    meal_gap_max: Mapped[int] = mapped_column(Integer, default=300)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    user: Mapped[User] = relationship(back_populates="profile")


class CycleEntry(Base):
    """Optional private journal. The payload is encrypted before it reaches the database."""
    __tablename__ = "cycle_entries"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = created()


class DailyCheckin(Base):
    __tablename__ = "daily_checkins"
    __table_args__ = (UniqueConstraint("user_id", "day"), CheckConstraint("energy between 1 and 5"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    day: Mapped[date] = mapped_column(Date)
    energy: Mapped[int] = mapped_column(Integer)
    mood: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(500), default="")


# ---------------------------------------------------------------- food and recipes
class Food(Base):
    __tablename__ = "foods"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    allergens: Mapped[list[str]] = tags()
    diet_class: Mapped[str] = mapped_column(String(8))
    aisle: Mapped[str] = mapped_column(String(24))
    fdc_id: Mapped[int | None] = mapped_column(Integer)
    usda_name: Mapped[str | None] = mapped_column(String(200))
    proxy: Mapped[str | None] = mapped_column(String(120))
    per_100g: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        Index("ix_recipes_categories", "categories", postgresql_using="gin"),
        Index("ix_recipes_allergens", "allergens", postgresql_using="gin"),
    )
    id: Mapped[uuid.UUID] = pk()
    slug: Mapped[str] = mapped_column(String(90), unique=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    origin: Mapped[str] = mapped_column(String(16), default="library")  # library | custom | ai
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(400))
    books: Mapped[list[str]] = tags()  # veg | protein | plant
    diet_class: Mapped[str] = mapped_column(String(8), index=True)
    cuisine: Mapped[str] = mapped_column(String(40), index=True)
    categories: Mapped[list[str]] = tags()
    seasons: Mapped[list[str]] = tags()
    prep_minutes: Mapped[int] = mapped_column(Integer)
    cook_minutes: Mapped[int] = mapped_column(Integer)
    rest_note: Mapped[str] = mapped_column(String(120), default="")
    difficulty: Mapped[str] = mapped_column(String(10))
    servings: Mapped[int] = mapped_column(Integer)
    budget: Mapped[str] = mapped_column(String(8), default="low")
    steps: Mapped[list[str]] = mapped_column(JSONB)
    swaps: Mapped[list[str]] = mapped_column(JSONB, default=list)
    serving_note: Mapped[str] = mapped_column(String(300), default="")
    allergens: Mapped[list[str]] = tags()
    nutrition: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    art: Mapped[str] = mapped_column(String(160), default="bowl")
    created_at: Mapped[datetime] = created()
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        order_by="RecipeIngredient.position", cascade="all, delete-orphan", lazy="selectin")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(140))
    amount: Mapped[str] = mapped_column(String(50))
    grams: Mapped[float] = mapped_column(Float, default=0)
    food_key: Mapped[str | None] = mapped_column(ForeignKey("foods.key"), index=True)


class RecipeMark(Base):
    """Favourites and recently viewed."""
    __tablename__ = "recipe_marks"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True)
    favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MealPlanItem(Base):
    __tablename__ = "meal_plan_items"
    __table_args__ = (UniqueConstraint("user_id", "day", "slot"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    day: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(16))
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    custom_title: Mapped[str] = mapped_column(String(140), default="")
    note: Mapped[str] = mapped_column(String(300), default="")
    recipe: Mapped[Recipe | None] = relationship(lazy="joined")


class ShoppingItem(Base):
    __tablename__ = "shopping_items"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    label: Mapped[str] = mapped_column(String(140))
    amount: Mapped[str] = mapped_column(String(80), default="")
    aisle: Mapped[str] = mapped_column(String(24), default="Other")
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()


class MealLog(Base):
    __tablename__ = "meal_logs"
    __table_args__ = (Index("ix_meal_logs_user_day", "user_id", "day"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=False)
    day: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(160))
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("recipes.id", ondelete="SET NULL"))
    food_key: Mapped[str | None] = mapped_column(ForeignKey("foods.key"))
    quantity: Mapped[float] = mapped_column(Float, default=1)  # servings, or grams for a single food
    nutrition: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    source: Mapped[str] = mapped_column(String(16), default="manual")
    upload_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("uploads.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = created()


class MealReminder(Base):
    __tablename__ = "meal_reminders"
    __table_args__ = (UniqueConstraint("user_id", "slot"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    slot: Mapped[str] = mapped_column(String(16))
    at: Mapped[time] = mapped_column(Time)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class ReminderEvent(Base):
    __tablename__ = "reminder_events"
    __table_args__ = (UniqueConstraint("user_id", "kind", "slot", "day"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(12), default="meal")
    slot: Mapped[str] = mapped_column(String(16))
    day: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12))  # sent | done | skipped | snoozed
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- movement
class Exercise(Base):
    __tablename__ = "exercises"
    slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16), index=True)
    places: Mapped[list[str]] = tags()
    equipment: Mapped[list[str]] = tags()
    muscles: Mapped[list[str]] = tags()  # the first one does most of the work
    areas: Mapped[list[str]] = tags()  # library categories; the first is its home and names its video folder
    pattern: Mapped[str] = mapped_column(String(16))
    level: Mapped[int] = mapped_column(Integer)  # 1..3
    min_age: Mapped[int] = mapped_column(Integer, default=10)
    measure: Mapped[str] = mapped_column(String(8))  # reps | secs | mins
    dose: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(String(300))
    start: Mapped[str] = mapped_column(Text)
    steps: Mapped[list[str]] = mapped_column(JSONB)
    inhale: Mapped[str] = mapped_column(String(200))
    exhale: Mapped[str] = mapped_column(String(200))
    cues: Mapped[list[str]] = mapped_column(JSONB)
    mistakes: Mapped[list[str]] = mapped_column(JSONB)
    benefits: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    easier: Mapped[str] = mapped_column(String(240))
    harder: Mapped[str] = mapped_column(String(240))
    safety: Mapped[str] = mapped_column(String(300))
    form_rule: Mapped[str | None] = mapped_column(String(24))


class ExerciseMark(Base):
    """Favourites and recently viewed."""
    __tablename__ = "exercise_marks"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    exercise_slug: Mapped[str] = mapped_column(ForeignKey("exercises.slug", ondelete="CASCADE"), primary_key=True)
    favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExerciseDone(Base):
    """Exercises marked as completed in the library, at most once a day each. Plan sessions keep their own ticks."""
    __tablename__ = "exercise_done"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    exercise_slug: Mapped[str] = mapped_column(ForeignKey("exercises.slug", ondelete="CASCADE"), primary_key=True)
    minutes: Mapped[int] = mapped_column(Integer)


class WorkoutSession(Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (Index("ix_workout_user_day", "user_id", "day"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=False)
    day: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(80))
    focus: Mapped[str] = mapped_column(String(24))
    place: Mapped[str] = mapped_column(String(16))
    week: Mapped[int] = mapped_column(Integer, default=1)
    minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="planned")  # planned | done | skipped
    effort: Mapped[int | None] = mapped_column(Integer)  # 1 easy .. 5 very hard
    minutes_done: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(500), default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items: Mapped[list["WorkoutItem"]] = relationship(
        order_by="WorkoutItem.position", cascade="all, delete-orphan", lazy="selectin")


class WorkoutItem(Base):
    __tablename__ = "workout_items"
    id: Mapped[uuid.UUID] = pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workout_sessions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    exercise_slug: Mapped[str] = mapped_column(ForeignKey("exercises.slug"))
    part: Mapped[str] = mapped_column(String(10), default="main")  # warmup | main | cooldown
    sets: Mapped[int] = mapped_column(Integer, default=1)
    amount: Mapped[int] = mapped_column(Integer)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    exercise: Mapped[Exercise] = relationship(lazy="joined")


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    __table_args__ = (Index("ix_activity_user_day", "user_id", "day"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=False)
    day: Mapped[date] = mapped_column(Date)
    sport: Mapped[str] = mapped_column(String(24))
    minutes: Mapped[int] = mapped_column(Integer)
    completed: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str] = mapped_column(String(300), default="")


class StepLog(Base):
    __tablename__ = "step_logs"
    __table_args__ = (UniqueConstraint("user_id", "day", "source"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    day: Mapped[date] = mapped_column(Date)
    steps: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(24), default="manual")


class WaterLog(Base):
    __tablename__ = "water_logs"
    __table_args__ = (Index("ix_water_user_day", "user_id", "day"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=False)
    day: Mapped[date] = mapped_column(Date)
    ml: Mapped[int] = mapped_column(Integer)
    logged_at: Mapped[datetime] = created()


class DeviceConnection(Base):
    __tablename__ = "device_connections"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    provider: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16))  # authorising | connected | error
    state_hash: Mapped[str | None] = mapped_column(String(64))
    secrets: Mapped[bytes | None] = mapped_column(LargeBinary)  # encrypted OAuth tokens
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail: Mapped[str] = mapped_column(String(200), default="")


class FormCheck(Base):
    """Summary of an on-device camera session. No image or landmark data is stored."""
    __tablename__ = "form_checks"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    movement: Mapped[str] = mapped_column(String(24))
    reps: Mapped[int] = mapped_column(Integer, default=0)
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    visibility: Mapped[float] = mapped_column(Float, default=0)
    observations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = created()


# ---------------------------------------------------------------- challenges, vision, reviews
class Challenge(Base):
    __tablename__ = "challenges"
    slug: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(300))
    days: Mapped[int] = mapped_column(Integer)
    area: Mapped[str] = mapped_column(String(16))
    badge: Mapped[str] = mapped_column(String(60))
    tasks: Mapped[list[str]] = mapped_column(JSONB)
    premium: Mapped[bool] = mapped_column(Boolean, default=False)


class Enrolment(Base):
    __tablename__ = "enrolments"
    __table_args__ = (Index("ix_enrol_user", "user_id", "status"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=False)
    challenge_slug: Mapped[str] = mapped_column(ForeignKey("challenges.slug"))
    started_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | completed | left
    remind_at: Mapped[time | None] = mapped_column(Time)
    challenge: Mapped[Challenge] = relationship(lazy="joined")
    checkins: Mapped[list["ChallengeCheckin"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ChallengeCheckin(Base):
    __tablename__ = "challenge_checkins"
    enrolment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enrolments.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)


class Badge(Base):
    __tablename__ = "badges"
    __table_args__ = (UniqueConstraint("user_id", "code"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    code: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(60))
    earned_at: Mapped[datetime] = created()


class VisionBoard(Base):
    __tablename__ = "vision_boards"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    title: Mapped[str] = mapped_column(String(80))
    background: Mapped[str] = mapped_column(String(16), default="peach")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    cards: Mapped[list["VisionCard"]] = relationship(order_by="VisionCard.z", cascade="all, delete-orphan", lazy="selectin")


class VisionCard(Base):
    __tablename__ = "vision_cards"
    id: Mapped[uuid.UUID] = pk()
    board_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vision_boards.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # goal | note | image
    category: Mapped[str] = mapped_column(String(16), default="wellness")
    text: Mapped[str] = mapped_column(String(400), default="")
    upload_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"))
    x: Mapped[float] = mapped_column(Float, default=5)  # percent of board width
    y: Mapped[float] = mapped_column(Float, default=5)  # percent of board height
    w: Mapped[float] = mapped_column(Float, default=26)
    z: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[bool] = mapped_column(Boolean, default=False)


class WeeklyReview(Base):
    __tablename__ = "weekly_reviews"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    week_start: Mapped[date] = mapped_column(Date)
    report: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()
    suggestions: Mapped[list["Suggestion"]] = relationship(
        order_by="Suggestion.position", cascade="all, delete-orphan", lazy="selectin")


class Suggestion(Base):
    __tablename__ = "suggestions"
    id: Mapped[uuid.UUID] = pk()
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("weekly_reviews.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(160))
    reason: Mapped[str] = mapped_column(String(300))
    change: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | accepted | rejected


# ---------------------------------------------------------------- uploads, AI, billing, notices
class Upload(Base):
    __tablename__ = "uploads"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    purpose: Mapped[str] = mapped_column(String(12))  # meal | vision
    original_name: Mapped[str] = mapped_column(String(160))
    mime: Mapped[str] = mapped_column(String(40))
    received_bytes: Mapped[int] = mapped_column(BigInteger)
    stored_bytes: Mapped[int] = mapped_column(BigInteger)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(String(200))
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class UploadBlob(Base):
    """The picture itself, when UPLOAD_STORE=database. The cascade removes it together with its upload."""
    __tablename__ = "upload_blobs"
    upload_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class UploadUsage(Base):
    """Bytes received per local day. Deleting a file does not refund the day's allowance."""
    __tablename__ = "upload_usage"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    bytes: Mapped[int] = mapped_column(BigInteger, default=0)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(60), default="")
    sources: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = created()


class AiUsage(Base):
    __tablename__ = "ai_usage"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    feature: Mapped[str] = mapped_column(String(16), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class VideoGuide(Base):
    __tablename__ = "video_guides"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    video_id: Mapped[str] = mapped_column(String(20), default="")
    title: Mapped[str] = mapped_column(String(200))
    channel: Mapped[str] = mapped_column(String(120), default="")
    basis: Mapped[str] = mapped_column(String(16))  # video | transcript | upload | library
    provider: Mapped[str] = mapped_column(String(60), default="")
    guide: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()


class Translation(Base):
    """Cache of machine translations of library content."""
    __tablename__ = "translations"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    provider: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = created()


class Subscription(Base):
    __tablename__ = "subscriptions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    tier: Mapped[str] = mapped_column(String(10), default="basic")
    mode: Mapped[str] = mapped_column(String(10), default="free")  # free | test | live
    external_id: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime] = created()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))
    detail: Mapped[str] = mapped_column(String(120), default="")
    link: Mapped[str] = mapped_column(String(80), default="/app")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    keys: Mapped[dict] = mapped_column(JSONB)


class IdempotencyKey(Base):
    """Lets a phone replay queued changes safely. The key is written in the same transaction
    as the change it protects, so a replay either finds the key or applies the change once."""
    __tablename__ = "idempotency_keys"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = created()


class RateHit(Base):
    __tablename__ = "rate_hits"
    bucket: Mapped[str] = mapped_column(String(120), primary_key=True)
    window: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)
