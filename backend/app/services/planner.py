"""The fitness planner: a transparent set of rules that turns preferences and history into a weekly schedule.

How it works
1. Goals, home styles and activities give each kind of session a weight.
2. Training days are filled with the highest-weighted kinds, and each pick lowers that kind's weight for the week.
3. Exercises are chosen by place, equipment, level and age, with varied movement patterns.
4. Amounts follow the programme phase, and only grow when recent sessions were completed.
"""
import math
import random
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Exercise, Profile, WorkoutItem, WorkoutSession
from .ages import ADULT_AGE

LEVEL = {"beginner": 1, "intermediate": 2, "experienced": 3}
TITLES = {"strength": "Strength", "cardio": "Cardio", "yoga": "Yoga Flow", "mobility": "Mobility and Stretch",
          "mind": "Calm and Breathe", "dance": "Dance", "outdoor": "Outdoor Cardio"}
FOCUS_KINDS = {"strength": ["strength"], "cardio": ["cardio"], "yoga": ["yoga"], "mobility": ["mobility", "flexibility"],
               "mind": ["breathing", "meditation"], "dance": ["dance"], "outdoor": ["cardio"]}
FOCUS_PLACES = {"strength": ["gym", "home", "outdoor"], "cardio": ["gym", "home", "outdoor"], "yoga": ["home", "outdoor", "gym"],
                "mobility": ["home", "gym", "outdoor"], "mind": ["home", "outdoor"], "dance": ["home", "outdoor"],
                "outdoor": ["outdoor"]}
WEIGHTS = {
    "goals": {"strength": {"strength": 3}, "stamina": {"cardio": 3, "outdoor": 2}, "flexibility": {"mobility": 2.5, "yoga": 2.5},
              "mobility": {"mobility": 3}, "performance": {"strength": 2, "cardio": 2, "mobility": 1},
              "habits": {"strength": 1, "cardio": 1, "yoga": 1}, "wellness": {"strength": 1, "outdoor": 1, "yoga": 1, "mobility": 1},
              "stress": {"yoga": 2, "mind": 2.5}, "weight": {"strength": 2, "cardio": 2, "outdoor": 1},
              "fun": {"dance": 2, "cardio": 1.5, "outdoor": 1.5}, "skills": {"strength": 1.5, "yoga": 1.5, "dance": 1},
              "sport": {"strength": 1.5, "cardio": 1.5, "mobility": 1}, "energy": {"cardio": 1.5, "outdoor": 1.5},
              "sleep": {"yoga": 1.5, "mind": 1.5}, "calm": {"mind": 2, "yoga": 1.5}, "food": {}},
    "styles": {"yoga": {"yoga": 2}, "meditation": {"mind": 2}, "strength": {"strength": 2}, "flexibility": {"mobility": 1.5},
               "mobility": {"mobility": 1.5}, "dance": {"dance": 2}, "cardio": {"cardio": 2}},
    "activities": {"yoga": {"yoga": 1.5}, "meditation": {"mind": 1.5}, "strength": {"strength": 1.5},
                   "flexibility": {"mobility": 1}, "mobility": {"mobility": 1}, "walking": {"outdoor": 1.5},
                   "running": {"outdoor": 1.5}, "cycling": {"outdoor": 1.5}, "dance": {"dance": 1.5}, "sports": {"cardio": 1}},
}
PHASES = [("Foundation", "Learn the movements and find your rhythm."), ("Build", "Add a little more, one step at a time."),
          ("Flourish", "Bring it together and keep the habit going.")]


def programme(profile: Profile, day: date) -> dict:
    """Where a given day sits in the 3 or 6 month programme."""
    weeks = 13 if profile.programme_months == 3 else 26
    start = profile.programme_start or day
    first_monday = start - timedelta(days=start.weekday())
    week = max(1, (day - first_monday).days // 7 + 1)
    phase = min(2, (min(week, weeks) - 1) * 3 // weeks)
    ends = first_monday + timedelta(weeks=weeks) - timedelta(days=1)
    return {"week": week, "weeks": weeks, "phase": phase, "phase_name": PHASES[phase][0], "phase_note": PHASES[phase][1],
            "easy_week": week % 4 == 0, "finished": week > weeks, "start": start.isoformat(), "end": ends.isoformat(),
            "phases": [{"name": n, "note": t, "from": p * weeks // 3 + 1, "to": (p + 1) * weeks // 3}
                       for p, (n, t) in enumerate(PHASES)]}


def recent_history(db: Session, user_id, before: date) -> dict:
    rows = db.execute(select(WorkoutSession.status, WorkoutSession.effort).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= before - timedelta(days=14), WorkoutSession.day < before)).all()
    done = [r for r in rows if r.status == "done"]
    efforts = [r.effort for r in done if r.effort]
    return {"planned": len(rows), "done": len(done), "rate": len(done) / len(rows) if rows else None,
            "effort": sum(efforts) / len(efforts) if efforts else None}


def volume(profile: Profile, prog: dict, history: dict, age: int) -> float:
    """Multiplier on the library amounts. Growth is small, and held back when recent weeks were missed or felt hard."""
    factor = {"gentle": 0.8, "moderate": 1.0, "lively": 1.15}[profile.intensity]
    ready = history["rate"] is None or (history["rate"] >= 0.6 and (history["effort"] or 3) <= 4)
    factor *= [1.0, 1.12, 1.22][prog["phase"]] if ready else 1.0
    if prog["easy_week"]:
        factor *= 0.8
    if age < ADULT_AGE or age >= 60:
        factor = min(factor, 1.0)
    return round(min(1.4, max(0.6, factor * profile.load_factor)), 2)


def weights(profile: Profile, age: int) -> dict[str, float]:
    total: dict[str, float] = defaultdict(float, {"strength": 0.6, "mobility": 0.5})
    for group, chosen in (("goals", profile.goals), ("activities", profile.activities),
                          ("styles", profile.home_styles if "home" in profile.environments else [])):
        for name in chosen:
            for focus, w in WEIGHTS[group].get(name, {}).items():
                total[focus] += w
    if age >= 60:
        total["mobility"] += 1.5
        total["strength"] += 0.5
    places = set(profile.environments or ["home"])
    return {f: w for f, w in total.items() if places & set(FOCUS_PLACES[f])}


def choose_focuses(profile: Profile, age: int, count: int, rng: random.Random) -> list[str]:
    pool, out = weights(profile, age), []
    for _ in range(count):
        ranked = sorted(pool, key=lambda f: pool[f] + rng.random() * 0.4, reverse=True)
        pick = next((f for f in ranked if not (out and out[-1] == f == "strength")), ranked[0])
        out.append(pick)
        pool[pick] *= 0.5
    return out


def usable(ex: Exercise, profile: Profile, place: str, age: int) -> bool:
    owned = set(profile.equipment) | ({"machines", "dumbbells", "bench", "mat", "barbell", "step", "pull-up bar"} if place == "gym" else {"mat"})
    if place == "home":
        owned.add("chair")
    return (place in ex.places and set(ex.equipment) <= owned and ex.level <= LEVEL[profile.level]
            and ex.min_age <= age and ex.slug not in profile.avoid_exercises)


def dose_for(ex: Exercise, factor: float) -> int:
    value = ex.dose * factor
    step = 5 if ex.measure == "secs" else 1
    return max(step, int(round(value / step) * step))


def seconds_for(ex: Exercise, sets: int, amount: int) -> int:
    per_set = amount * 4 if ex.measure == "reps" else amount if ex.measure == "secs" else amount * 60
    return sets * per_set + (sets * 35 if ex.measure != "mins" else 20)


def suggested(ex: Exercise) -> tuple[int, int]:
    """Rounds and minutes for doing one exercise on its own, as the library shows it."""
    sets = 1 if ex.measure == "mins" else {"strength": 3, "cardio": 3, "yoga": 2, "flexibility": 2}.get(ex.kind, 1)
    return sets, max(1, round(seconds_for(ex, sets, ex.dose) / 60))


def build_items(profile: Profile, focus: str, place: str, library: list[Exercise], factor: float, age: int,
                rng: random.Random, used: dict) -> list[WorkoutItem]:
    ok = [e for e in library if usable(e, profile, place, age)]
    if focus == "strength" and place == "gym":  # at a gym, make use of the gym
        ok = [e for e in ok if e.kind != "strength" or e.equipment] or ok

    def pick(pool: list[Exercise], n: int, patterns: bool = False) -> list[Exercise]:
        chosen: list[Exercise] = []
        while len(chosen) < n:
            left = [e for e in pool if e not in chosen]
            if not left:
                break
            seen = [c.pattern for c in chosen]
            chosen.append(min(left, key=lambda e: (seen.count(e.pattern) * 3 if patterns else 0) + used[e.slug] * 2
                              + (2 if e.pattern == "single" else 0)  # small one-joint moves come after the big ones
                              - (0.8 if e.equipment else 0) + rng.random() * 1.5))
        for e in chosen:
            used[e.slug] += 1
        return chosen

    budget = profile.minutes * 60
    warm = [] if focus in ("mind", "mobility") else pick([e for e in ok if e.kind == "mobility"], 2 if profile.minutes >= 20 else 1)
    cool_pool = [e for e in ok if e.kind == "flexibility"] or [e for e in ok if e.pattern == "stretch"]
    cool = [] if focus in ("mind", "mobility") else pick([e for e in cool_pool if e not in warm], 1)
    if focus in ("strength", "cardio", "outdoor") and profile.minutes >= 30:
        cool += pick([e for e in ok if e.kind == "breathing"], 1)
    rows = [(e, "warmup", 1, dose_for(e, 1)) for e in warm]
    ends = [(e, "cooldown", 1, dose_for(e, 1)) for e in cool]
    spent = sum(seconds_for(e, s, a) for e, _, s, a in rows + ends)

    pool = [e for e in ok if e.kind in FOCUS_KINDS[focus] and e not in warm + cool]
    if focus == "outdoor":
        pool = [e for e in pool if e.measure == "mins"] or pool
    main = pick(pool, 7, patterns=True)
    if focus == "yoga":  # flow first, resting poses last
        main.sort(key=lambda e: (e.pattern == "mind", e.slug != "sun-salutation"))
    base_sets = 1 if focus in ("yoga", "mind", "mobility") else 2 if profile.level == "beginner" or age < ADULT_AGE else 3
    picked: list[list] = []
    for e in main:
        sets = 1 if e.measure == "mins" else base_sets
        amount = dose_for(e, factor)
        cost = seconds_for(e, sets, amount)
        if picked and spent + cost > budget * 1.08:
            continue
        if not picked and e.measure == "mins":  # one long block should not overrun a short session
            amount = max(2, min(amount, math.floor((budget - spent) / 60)))
            cost = seconds_for(e, 1, amount)
        picked.append([e, "main", sets, amount])
        spent += cost
    timed = [p for p in picked if p[0].measure == "mins"]
    if timed and spent < budget * 0.85:  # stretch steady blocks to fill the time the member asked for
        extra = int((budget - spent) // 60 // len(timed))
        for p in timed:
            p[3] += min(extra, p[3])
    rows += [tuple(p) for p in picked] + ends
    return [WorkoutItem(position=n, exercise=e, exercise_slug=e.slug, part=part, sets=s, amount=a)
            for n, (e, part, s, a) in enumerate(rows)]


def minutes_of(items: list[WorkoutItem]) -> int:
    return max(1, round(sum(seconds_for(i.exercise, i.sets, i.amount) for i in items) / 60))


def generate_week(db: Session, user_id, profile: Profile, age: int, week_start: date, *, not_before: date,
                  salt: int = 0) -> list[WorkoutSession]:
    """(Re)write the still-planned sessions of one week. Finished and skipped sessions are never touched."""
    db.execute(delete(WorkoutSession).where(
        WorkoutSession.user_id == user_id, WorkoutSession.status == "planned",
        WorkoutSession.day >= max(week_start, not_before), WorkoutSession.day < week_start + timedelta(days=7)))
    taken = set(db.scalars(select(WorkoutSession.day).where(
        WorkoutSession.user_id == user_id, WorkoutSession.day >= week_start, WorkoutSession.day < week_start + timedelta(days=7))))
    prog = programme(profile, week_start + timedelta(days=6))
    if prog["finished"]:
        return []
    rng = random.Random(f"{user_id}:{week_start}:{salt}")
    factor = volume(profile, prog, recent_history(db, user_id, week_start), age)
    library = list(db.scalars(select(Exercise).order_by(Exercise.slug)))
    days = sorted(set(profile.days))
    focuses = choose_focuses(profile, age, len(days), rng)
    used: dict = defaultdict(int)
    out = []
    for n, (weekday, focus) in enumerate(zip(days, focuses)):
        day = week_start + timedelta(days=weekday)
        places = [p for p in FOCUS_PLACES[focus] if p in (profile.environments or ["home"])]
        place = places[(n + prog["week"]) % len(places)] if focus in ("strength", "cardio") else places[0]
        items = build_items(profile, focus, place, library, factor, age, rng, used)
        if day < not_before or day in taken or not items:
            continue
        session = WorkoutSession(user_id=user_id, day=day, title=TITLES[focus], focus=focus, place=place, week=prog["week"],
                                 minutes=minutes_of(items), items=items)
        db.add(session)
        out.append(session)
    db.flush()
    return out


def ensure_schedule(db: Session, user_id, profile: Profile, age: int, today: date) -> None:
    """Keep this week and next week planned. Later weeks wait, so they can use what really happened."""
    if not profile.onboarded_at:
        return
    monday = today - timedelta(days=today.weekday())
    changed = False
    for start in (monday, monday + timedelta(days=7)):
        end = start + timedelta(days=7)
        count = db.scalar(select(func.count()).select_from(WorkoutSession).where(
            WorkoutSession.user_id == user_id, WorkoutSession.day >= start, WorkoutSession.day < end))
        if not count:
            changed |= bool(generate_week(db, user_id, profile, age, start, not_before=today))
    if changed:
        db.commit()


def alternatives(db: Session, profile: Profile, item: WorkoutItem, place: str, age: int, exclude: set[str]) -> list[Exercise]:
    """Similar exercises first. A short session at home can already hold most of them, so other suitable ones fill the list."""
    ex, calm = item.exercise, {"breathing", "meditation"}
    fits = [e for e in db.scalars(select(Exercise).order_by(Exercise.name))
            if e.slug not in exclude and usable(e, profile, place, age) and (e.kind in calm) == (ex.kind in calm)]
    if not fits:
        raise ApiError(404, "no_alternative", "There is no similar exercise for your place and equipment yet.")
    return sorted(fits, key=lambda e: (e.pattern != ex.pattern, e.kind != ex.kind, abs(e.level - ex.level)))[:6]
