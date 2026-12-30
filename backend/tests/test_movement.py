from datetime import date, timedelta

import pytest
from conftest import onboard, register, set_tier
from sqlalchemy import select

from app.models import Exercise, Profile, User, WorkoutSession
from app.services import planner
from app.services.devices import parse_steps


def test_exercise_library_is_complete(db):
    rows = db.scalars(select(Exercise)).all()
    assert len(rows) >= 60 and {e.kind for e in rows} == {"strength", "cardio", "yoga", "flexibility", "mobility", "dance", "breathing", "meditation"}
    for e in rows:
        assert e.start and len(e.steps) >= 3 and e.inhale and e.exhale and e.cues and e.mistakes and e.easier and e.harder and e.safety, e.slug


def test_age_limits_apply_to_the_library():
    child = onboard(register(age=11))
    slugs = {e["slug"] for e in child.get("/api/exercises").json()}
    assert "squat" in slugs and not {"barbell-squat", "leg-press", "goblet-squat"} & slugs
    assert child.get("/api/exercises/barbell-squat").status_code == 404


@pytest.mark.parametrize("age,extra", [
    (11, {"environments": ["home"], "minutes": 15}), (16, {"environments": ["outdoor"], "minutes": 20}),
    (30, {"environments": ["gym"], "equipment": [], "level": "experienced", "minutes": 60}), (30, {"environments": ["home", "outdoor", "gym"], "minutes": 45}),
    (70, {"environments": ["home"], "minutes": 25}), (30, {"environments": ["home"], "home_styles": ["meditation"], "goals": ["stress"], "minutes": 10})])
def test_schedule_fits_the_member(db, age, extra):
    c = onboard(register(age=age), **extra)
    r = c.get("/api/workouts", params={"days": 14}).json()
    assert r["sessions"], "a schedule is ready straight after onboarding"
    level = {"beginner": 1, "experienced": 3}[extra.get("level", "beginner")]
    for s in r["sessions"]:
        full = c.get(f"/api/workouts/{s['id']}").json()
        assert s["place"] in extra["environments"]
        assert s["minutes"] <= extra["minutes"] * 1.25 + 2, (s["title"], s["minutes"])
        for i in full["items"]:
            e = db.get(Exercise, i["exercise"]["slug"])
            assert e.min_age <= age and e.level <= level and s["place"] in e.places, e.slug


def test_rest_days_are_kept():
    c = onboard(register(), days=[0, 3])
    days = {date.fromisoformat(s["day"]).weekday() for s in c.get("/api/workouts?days=14").json()["sessions"]}
    assert days <= {0, 3}


def test_edit_move_swap_and_finish():
    c = onboard(register())
    today = c.get("/api/me").json()["today"]
    s = next(x for x in c.get("/api/workouts?days=14").json()["sessions"] if x["day"] == today)
    full = c.get(f"/api/workouts/{s['id']}").json()
    item = next(i for i in full["items"] if i["part"] == "main")
    options = c.get(f"/api/workout-items/{item['id']}/options").json()
    swapped = c.post(f"/api/workout-items/{item['id']}/swap", json={"slug": options[0]["slug"], "avoid_old": True}).json()
    assert options[0]["slug"] in [i["exercise"]["slug"] for i in swapped["items"]]
    assert item["exercise"]["slug"] in c.get("/api/me").json()["profile"]["avoid_exercises"]
    assert c.patch(f"/api/workout-items/{item['id']}", json={"done": True}).json()["done_count"] == 1
    done = c.patch(f"/api/workouts/{s['id']}", json={"status": "done", "effort": 3, "note": "Felt good"}).json()
    assert done["status"] == "done" and done["note"] == "Felt good"
    later = next(x for x in c.get("/api/workouts?days=14").json()["sessions"] if x["day"] > today)
    assert c.patch(f"/api/workouts/{later['id']}", json={"status": "done"}).json()["error"]["code"] == "future_workout"
    assert c.patch(f"/api/workouts/{later['id']}", json={"status": "skipped"}).json()["status"] == "skipped"


def test_every_exercise_can_be_swapped_for_a_suitable_one(db):
    c = onboard(register(), environments=["home"], equipment=[])
    for s in c.get("/api/workouts?days=14").json()["sessions"]:
        items = c.get(f"/api/workouts/{s['id']}").json()["items"]
        for i in items:
            options = c.get(f"/api/workout-items/{i['id']}/options").json()
            assert isinstance(options, list) and options, (s["title"], i["exercise"]["slug"])
            assert not {o["slug"] for o in options} & {x["exercise"]["slug"] for x in items}
            assert all(set(db.get(Exercise, o["slug"]).equipment) <= {"mat", "chair"} for o in options)


def test_rebuilding_keeps_finished_sessions():
    c = onboard(register())
    me = c.get("/api/me").json()
    s = next(x for x in c.get("/api/workouts").json()["sessions"] if x["day"] == me["today"])
    c.patch(f"/api/workouts/{s['id']}", json={"status": "done"})
    after = c.post("/api/workouts/generate", json={"start": me["week_start"]}).json()["sessions"]
    assert s["id"] in [x["id"] for x in after] and len([x for x in after if x["day"] == me["today"]]) == 1
    far = (date.fromisoformat(me["today"]) + timedelta(days=30)).isoformat()
    assert c.post("/api/workouts/generate", json={"start": far}).status_code == 422


def test_volume_only_grows_when_recent_weeks_were_completed():
    p = Profile(intensity="moderate", load_factor=1.0, programme_months=3, programme_start=date(2026, 1, 5))
    build = planner.programme(p, date(2026, 2, 23))
    assert build["phase_name"] == "Build" and not build["easy_week"] and build["week"] == 8 or build["easy_week"]
    week9 = planner.programme(p, date(2026, 3, 2))
    good, missed = {"rate": 0.9, "effort": 3}, {"rate": 0.3, "effort": 3}
    assert planner.volume(p, week9, good, 30) > planner.volume(p, week9, missed, 30) == 1.0
    assert planner.volume(p, week9, good, 15) <= 1.0 and planner.volume(p, week9, good, 65) <= 1.0


def test_workouts_are_private():
    a, b = onboard(register()), onboard(register())
    s = a.get("/api/workouts?days=14").json()["sessions"][0]
    assert b.get(f"/api/workouts/{s['id']}").status_code == 404
    assert b.patch(f"/api/workouts/{s['id']}", json={"status": "skipped"}).status_code == 404


def test_sports_and_steps():
    c = onboard(register(), track_steps=True)
    assert c.post("/api/activity", json={"sport": "badminton", "minutes": 40}).status_code == 201
    assert c.post("/api/activity", json={"sport": "quidditch", "minutes": 40}).status_code == 422
    c.put("/api/steps", json={"steps": 4000})
    c.put("/api/steps", json={"steps": 6500})
    a = c.get("/api/activity").json()
    assert a["items"][0]["sport"] == "badminton" and [s["steps"] for s in a["steps"]] == [6500]


def test_devices_never_claim_a_connection():
    c = onboard(register())
    status = {d["id"]: d["status"] for d in c.get("/api/devices").json()}
    assert status == {"google-health": "not_configured", "apple-health": "needs_app", "health-connect": "needs_app"}
    assert c.post("/api/devices/google-health/connect").status_code == 503
    assert parse_steps({"rollupDataPoints": [{"civilStartTime": {"date": {"year": 2026, "month": 5, "day": 2}}, "steps": {"countSum": "8123"}}, {"steps": {}}]}) == {date(2026, 5, 2): 8123}


def test_progress_reviews_and_suggestions(db):
    c = onboard(register(), days=[0, 1, 2, 3, 4, 5, 6])
    set_tier(c, "advanced")
    user = db.scalar(select(User).where(User.email == c.email))
    me = c.get("/api/me").json()
    monday = date.fromisoformat(me["week_start"])
    user.profile.programme_start = monday - timedelta(days=7)
    for s in planner.generate_week(db, user.id, user.profile, 30, monday - timedelta(days=7), not_before=monday - timedelta(days=7)):
        s.status, s.effort = ("done", 5) if s.day.weekday() < 2 else ("skipped", None)
    db.commit()
    review = c.get("/api/reviews").json()["items"][0]
    assert review["report"]["sessions_done"] == 2 and review["report"]["completion"] == 29
    codes = {s["code"]: s for s in review["suggestions"]}
    assert {"shorter", "ease", "water", "meals"} <= set(codes)
    assert c.get("/api/me").json()["profile"]["minutes"] == 30, "nothing changes before the member accepts"
    c.post(f"/api/suggestions/{codes['water']['id']}", json={"accept": False})
    c.post(f"/api/suggestions/{codes['shorter']['id']}", json={"accept": True})
    p = c.get("/api/me").json()["profile"]
    assert p["minutes"] == 20 and p["water_every_minutes"] == 0
    assert c.post(f"/api/suggestions/{codes['shorter']['id']}", json={"accept": True}).status_code == 409
    c.post(f"/api/suggestions/{codes['meals']['id']}", json={"accept": True})
    assert len(c.get("/api/meal-plan", params={"start": (monday + timedelta(days=7)).isoformat()}).json()["items"]) == 35
    assert len(c.get("/api/reviews").json()["items"]) == 1, "a week is reviewed once"


def test_progress_range_follows_the_plan():
    c = onboard(register())
    assert c.get("/api/progress?days=90").json()["trimmed_to"] == 30
    set_tier(c, "premium")
    r = c.get("/api/progress?days=90").json()
    assert r["trimmed_to"] is None and len(r["days"]) == 90
    report = c.get("/api/progress/report.csv?days=7")
    assert report.status_code == 200 and len(report.text.strip().splitlines()) == 8
