"""Numbers for the dashboard, analytics and weekly reviews. Everything is counted from the member's own records."""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    ActivityLog, ChallengeCheckin, DailyCheckin, Enrolment, ExerciseDone, MealLog, ReminderEvent, StepLog, WaterLog, WorkoutSession,
)


def by_day(db: Session, model, value, user_id, start: date, end: date, *where) -> dict[date, float]:
    rows = db.execute(select(model.day, value).where(model.user_id == user_id, model.day >= start, model.day <= end, *where)
                      .group_by(model.day)).all()
    return {d: float(v or 0) for d, v in rows}


def daily(db: Session, user_id, start: date, end: date) -> list[dict]:
    done = WorkoutSession.status == "done"
    minutes = func.sum(func.coalesce(WorkoutSession.minutes_done, WorkoutSession.minutes))
    workouts = by_day(db, WorkoutSession, func.count(), user_id, start, end, done)
    workout_min = by_day(db, WorkoutSession, minutes, user_id, start, end, done)
    sport_min = by_day(db, ActivityLog, func.sum(ActivityLog.minutes), user_id, start, end, ActivityLog.completed)
    library = by_day(db, ExerciseDone, func.count(), user_id, start, end)
    library_min = by_day(db, ExerciseDone, func.sum(ExerciseDone.minutes), user_id, start, end)
    water = by_day(db, WaterLog, func.sum(WaterLog.ml), user_id, start, end)
    steps = by_day(db, StepLog, func.max(StepLog.steps), user_id, start, end)
    meals = by_day(db, MealLog, func.count(func.distinct(MealLog.slot)), user_id, start, end)
    energy = by_day(db, DailyCheckin, func.max(DailyCheckin.energy), user_id, start, end)
    challenge = dict(db.execute(select(ChallengeCheckin.day, func.count()).join(Enrolment).where(
        Enrolment.user_id == user_id, ChallengeCheckin.day >= start, ChallengeCheckin.day <= end)
        .group_by(ChallengeCheckin.day)).all())
    out = []
    for n in range((end - start).days + 1):
        d = start + timedelta(days=n)
        row = {"day": d.isoformat(), "workouts": int(workouts.get(d, 0)), "library": int(library.get(d, 0)),
               "workout_minutes": int(workout_min.get(d, 0) + library_min.get(d, 0)),
               "sport_minutes": int(sport_min.get(d, 0)), "water_ml": int(water.get(d, 0)), "steps": int(steps.get(d, 0)),
               "meals": int(meals.get(d, 0)), "energy": int(energy[d]) if d in energy else None,
               "challenges": int(challenge.get(d, 0))}
        row["habits"] = sum([row["workout_minutes"] + row["sport_minutes"] > 0, row["water_ml"] > 0, row["meals"] > 0,
                             row["energy"] is not None, row["challenges"] > 0])
        out.append(row)
    return out


def summary(db: Session, user_id, start: date, end: date, today: date) -> dict:
    days = daily(db, user_id, start, end)
    until = min(end, today)
    status = dict(db.execute(select(WorkoutSession.status, func.count()).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= start, WorkoutSession.day <= until,
        # today's session is still open, so it does not count as missed yet
        (WorkoutSession.day < today) | (WorkoutSession.status != "planned")).group_by(WorkoutSession.status)).all())
    due = sum(status.values())
    sports = db.execute(select(ActivityLog.sport, func.count(), func.sum(ActivityLog.minutes)).where(
        ActivityLog.user_id == user_id, ActivityLog.day >= start, ActivityLog.day <= end, ActivityLog.completed)
        .group_by(ActivityLog.sport).order_by(func.sum(ActivityLog.minutes).desc())).all()
    focus = db.execute(select(WorkoutSession.focus, func.count()).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= start, WorkoutSession.day <= end,
        WorkoutSession.status == "done").group_by(WorkoutSession.focus).order_by(func.count().desc())).all()
    effort = db.scalar(select(func.avg(WorkoutSession.effort)).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= start, WorkoutSession.day <= end))
    water_days = [d["water_ml"] for d in days if d["water_ml"]]
    energies = [d["energy"] for d in days if d["energy"]]
    return {"start": start.isoformat(), "end": end.isoformat(), "days": days, "sessions_done": status.get("done", 0),
            "library_done": sum(d["library"] for d in days),
            "sessions_due": due, "sessions_skipped": status.get("skipped", 0),
            "completion": round(100 * status.get("done", 0) / due) if due else None,
            "active_minutes": sum(d["workout_minutes"] + d["sport_minutes"] for d in days),
            "active_days": sum(1 for d in days if d["workout_minutes"] + d["sport_minutes"] > 0),
            "water_days": len(water_days), "water_average": round(sum(water_days) / len(water_days)) if water_days else None,
            "energy_average": round(sum(energies) / len(energies), 1) if energies else None,
            "effort_average": round(float(effort), 1) if effort else None,
            "habit_days": sum(1 for d in days if d["habits"] >= 2),
            "sports": [{"sport": s, "sessions": c, "minutes": int(m)} for s, c, m in sports],
            "focus": [{"focus": f, "sessions": c} for f, c in focus]}


def bloom(db: Session, user_id, today: date, water_goal: int | None, learned: bool) -> dict:
    """Today's six petals, each from 0 to 1. A petal only fills from something the member really logged."""
    d = daily(db, user_id, today, today)[0]
    items = db.scalars(select(WorkoutSession).where(WorkoutSession.user_id == user_id, WorkoutSession.day == today)).all()
    part = max((sum(i.done for i in s.items) / len(s.items) for s in items if s.items), default=0)
    active = db.scalar(select(func.count()).select_from(Enrolment).where(Enrolment.user_id == user_id, Enrolment.status == "active")) or 0
    ticked = db.scalar(select(func.count(func.distinct(ReminderEvent.slot))).where(
        ReminderEvent.user_id == user_id, ReminderEvent.day == today, ReminderEvent.status == "done", ReminderEvent.kind == "meal")) or 0
    moved = 1.0 if d["workouts"] or d["sport_minutes"] >= 10 else max(part, min(1, d["library"] / 3))
    return {"move": round(moved, 2), "meals": round(min(1, max(d["meals"], ticked) / 3), 2),
            "water": round(min(1, d["water_ml"] / (water_goal or 1500)), 2),
            "challenge": round(min(1, d["challenges"] / active), 2) if active else 0,
            "learn": 1.0 if learned else 0, "checkin": 1.0 if d["energy"] else 0}


def food_groups(logs: list[MealLog]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for log in logs:
        for g in (log.nutrition or {}).get("groups", []):
            counts[g] += 1
    return dict(counts)
