"""Sample history for the demo account. It is only ever attached to users with is_demo = True, and the app shows a banner."""
import random
import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from ..deps import local_now
from ..models import (
    ActivityLog, ChallengeCheckin, DailyCheckin, Enrolment, MealLog, Notification, Recipe, RecipeMark, StepLog, Subscription, User,
    VisionBoard, VisionCard, WaterLog, utcnow,
)
from ..security import new_token
from ..services import planner
from ..services.nutrition import SOURCE, plan_meals


def create_demo_user(db, tz: str, language: str) -> User:
    from ..routers.auth import create_user
    rng = random.Random(7)
    today = local_now(tz).date()
    user = create_user(db, email=f"demo-{uuid.uuid4().hex}@demo.invalid", password=new_token(), full_name="Demo Explorer",
                       dob=date(today.year - 29, 3, 14), language=language, tz=tz, demo=True)
    p = user.profile
    p.environments, p.home_styles = ["home", "outdoor"], ["yoga", "strength", "mobility"]
    p.goals, p.activities = ["strength", "habits", "stress"], ["yoga", "walking", "strength"]
    p.equipment, p.level, p.days, p.minutes = ["mat", "resistance band", "chair"], "beginner", sorted((today.weekday() + n) % 7 for n in (0, 2, 4, 5)), 30
    p.diet, p.cuisines, p.allergies = "vegetarian", ["South Indian", "North Indian"], ["peanut"]
    p.pantry, p.water_goal_ml, p.track_steps = ["moong", "ragi", "curd", "spinach"], 2000, True
    p.programme_start, p.onboarded_at = today - timedelta(days=30), utcnow()
    db.get(Subscription, user.id).tier, db.get(Subscription, user.id).mode = "premium", "test"
    db.flush()

    monday = today - timedelta(days=today.weekday())
    for back in range(4, -1, -1):
        week = monday - timedelta(days=7 * back)
        for s in planner.generate_week(db, user.id, p, 29, week, not_before=p.programme_start):
            if s.day >= today:
                continue
            s.status = "done" if rng.random() < 0.78 else "skipped"
            if s.status == "done":
                s.effort, s.minutes_done = rng.choice([2, 3, 3, 4]), s.minutes + rng.randint(-3, 4)
                for item in s.items:
                    item.done = True
        db.flush()
    planner.generate_week(db, user.id, p, 29, monday + timedelta(days=7), not_before=today)

    recipes = {r.slug: r for r in db.scalars(select(Recipe).where(Recipe.owner_id.is_(None)))}
    usual = {"breakfast": ["idli", "vegetable-upma", "moong-dal-chilla", "ragi-java"], "lunch": ["vegetable-pulao", "dal-tadka", "rajma-rice"],
             "dinner": ["palak-paneer", "sambar", "moong-khichdi"], "evening": ["roasted-makhana", "fruit-chaat"]}
    for n in range(30, -1, -1):
        d = today - timedelta(days=n)
        if rng.random() < 0.86:
            sips = rng.randint(3, 8) if n else 3
            for k in range(sips):  # spread over the hours that have passed since eight in the morning
                now = local_now(tz)
                wake = datetime.combine(d, time(8), now.tzinfo)
                until = now if not n else wake + timedelta(hours=13)
                db.add(WaterLog(user_id=user.id, day=d, ml=250, logged_at=(wake + (until - wake) * k / sips) if until > wake else now))
        if n:
            db.add(StepLog(user_id=user.id, day=d, steps=rng.randint(3800, 9800), source="manual"))
            if rng.random() < 0.7:
                db.add(DailyCheckin(user_id=user.id, day=d, energy=rng.choice([2, 3, 3, 4, 4, 5]), mood=rng.choice(["good", "okay", "great"])))
            if rng.random() < 0.3:
                db.add(ActivityLog(user_id=user.id, day=d, sport=rng.choice(["badminton", "walking", "cycling"]), minutes=rng.choice([20, 30, 45])))
        for slot, slugs in usual.items():
            if rng.random() < 0.72 and (n or slot == "breakfast"):
                r = recipes[rng.choice(slugs)]
                db.add(MealLog(user_id=user.id, day=d, slot=slot, title=r.title, recipe_id=r.id, quantity=1,
                               nutrition={"values": r.nutrition["per_serving"], "groups": r.nutrition["groups"], "source": SOURCE}))
    e = Enrolment(user_id=user.id, challenge_slug="hydration-30", started_on=today - timedelta(days=11))
    e.checkins = [ChallengeCheckin(day=today - timedelta(days=n)) for n in range(1, 12) if n not in (4, 9)]
    db.add(e)
    for slug in ("pesarattu", "palak-paneer", "date-nut-balls"):
        db.add(RecipeMark(user_id=user.id, recipe_id=recipes[slug].id, favourite=True))
    plan_meals(db, user.id, p, monday, 7, slots=list(usual) + ["morning"], seed=3)
    board = VisionBoard(user_id=user.id, title="My year ahead", background="peach")
    board.cards = [VisionCard(kind="goal", category="fitness", text="Hold Tree Pose for one minute on each side", x=4, y=6, w=28, z=1),
                   VisionCard(kind="goal", category="sport", text="Play badminton with friends every Sunday", x=37, y=12, w=27, z=2),
                   VisionCard(kind="note", category="travel", text="A sunrise trek with my sister", x=68, y=7, w=26, z=3),
                   VisionCard(kind="goal", category="food", text="Learn ten millet recipes", x=14, y=52, w=26, z=4),
                   VisionCard(kind="note", category="habit", text="Phone away by 10 pm", x=52, y=56, w=24, z=5)]
    db.add(board)
    db.add(Notification(user_id=user.id, kind="info", title="This is a demo account", detail="Sample data only. It is deleted after one day."))
    db.flush()
    return user
