"""The adaptive progress engine.

Each finished week is summed up from real records. A few readable rules then suggest small changes. A suggestion does
nothing until the member accepts it, and accepting one only changes the setting it names.
"""
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import SPORTS
from ..models import Profile, Suggestion, WeeklyReview, WorkoutSession
from .ages import ADULT_AGE
from .stats import summary

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MILESTONES = [("sessions_done", 1, "First workout of the week done"), ("sessions_done", 3, "Three workouts in one week"),
              ("active_minutes", 150, "150 active minutes in one week"), ("water_days", 7, "Water logged every day"),
              ("habit_days", 5, "Steady habits on five or more days")]


def suggest(profile: Profile, age: int, report: dict, missed: Counter) -> list[dict]:
    out = []

    def add(code, title, reason, change, **params):
        out.append({"code": code, "title": title, "reason": reason, "change": {**change, "params": params}})

    due, rate = report["sessions_due"], (report["completion"] or 0) / 100
    effort, energy = report["effort_average"], report["energy_average"]
    if due >= 2 and rate < 0.5 and profile.minutes > 15:
        add("shorter", "Try {minutes}-minute sessions next week", "You finished {done} of {due} planned sessions. Shorter ones may fit your week better.",
            {"minutes": max(10, profile.minutes - 10)}, minutes=max(10, profile.minutes - 10), done=report["sessions_done"], due=due)
    if missed and len(profile.days) < 7:
        day, count = missed.most_common(1)[0]
        active = {date.fromisoformat(d["day"]).weekday() for d in report["days"] if d["workout_minutes"] + d["sport_minutes"]}
        free = [d for d in range(7) if d not in profile.days]
        if day in profile.days and free:
            to = next((d for d in free if d in active), free[0])
            add("move_day", "Move your {from} session to {to}", "Your {from} session was missed this week.",
                {"days": sorted({*profile.days, to} - {day})}, **{"from": WEEKDAYS[day], "to": WEEKDAYS[to]})
    if effort and effort >= 4.3 or energy and energy <= 2.3:
        add("ease", "Make next week a little easier", "Your sessions felt very hard or your energy was low. A lighter week helps you recover.",
            {"load_factor": round(max(0.7, profile.load_factor * 0.9), 2)})
    elif ADULT_AGE <= age < 60 and effort and effort <= 2.2 and rate >= 0.8 and due >= 2:
        add("grow", "Add a little more to each exercise", "You finished most sessions and they felt easy. This adds about 8%.",
            {"load_factor": round(min(1.25, profile.load_factor * 1.08), 2)})
    if report["sports"]:
        top = report["sports"][0]["sport"]
        activity = {"running": "running", "walking": "walking", "cycling": "cycling", "dancing": "dance", "yoga": "yoga"}.get(top, "sports")
        if activity not in profile.activities:
            add("favourite", "Plan more around {sport}", "It was your most logged activity this week.",
                {"activities": sorted({*profile.activities, activity})}, sport=SPORTS.get(top, top))
    if report["water_days"] < 4 and not profile.water_every_minutes:
        add("water", "Turn on a water reminder every 2 hours", "Water was logged on {days} of 7 days.", {"water_every_minutes": 120},
            days=report["water_days"])
    add("meals", "Plan next week's meals from your preferences", "This fills empty meals next week. Meals you wrote yourself stay as they are.",
        {"plan_meals": True})
    return out


def create_review(db: Session, user_id, profile: Profile, age: int, week_start: date, today: date) -> WeeklyReview:
    """The review of a finished week. Asking again returns the same one."""
    found = db.scalar(select(WeeklyReview).where(WeeklyReview.user_id == user_id, WeeklyReview.week_start == week_start))
    if found:
        return found
    end = week_start + timedelta(days=6)
    report = summary(db, user_id, week_start, end, today)
    before = summary(db, user_id, week_start - timedelta(days=7), week_start - timedelta(days=1), today)
    report["previous"] = {k: before[k] for k in ("sessions_done", "active_minutes", "water_days", "habit_days")}
    missed_rows = db.scalars(select(WorkoutSession).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= week_start, WorkoutSession.day <= end,
        WorkoutSession.day < today, WorkoutSession.status.in_(["planned", "skipped"]))).all()
    report["milestones"] = [text for key, goal, text in MILESTONES if report[key] >= goal]
    report["notes"] = [s.note for s in db.scalars(select(WorkoutSession).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= week_start, WorkoutSession.day <= end, WorkoutSession.note != ""))][:5]
    review = WeeklyReview(user_id=user_id, week_start=week_start, report=report)
    review.suggestions = [Suggestion(position=n, **s) for n, s in enumerate(
        suggest(profile, age, report, Counter(s.day.weekday() for s in missed_rows)))]
    db.add(review)
    db.flush()
    return review
