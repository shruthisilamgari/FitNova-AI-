"""The Workout Library: categories, filters, favourites, recently viewed, completion and demonstration videos."""
import json
from datetime import timedelta

import pytest
from conftest import onboard, register

from app.catalog import AREAS, EQUIPMENT, MUSCLES
from app.config import ROOT
from app.main import CSP
from app.seed.loader import parse_exercises
from app.services import videos

WANTED = ["chest", "back", "shoulders", "biceps", "triceps", "legs", "glutes", "abs", "full-body", "cardio", "yoga", "stretching"]


def test_every_category_is_filled_and_every_exercise_is_complete():
    moves = parse_exercises()
    assert len({e["slug"] for e in moves}) == len(moves)
    for area in WANTED:
        assert sum(area in e["areas"] for e in moves) >= 5, area
        assert sum(e["areas"][0] == area for e in moves) >= 3, area
    for e in moves:
        assert e["areas"] and set(e["areas"]) <= set(AREAS), e["slug"]
        assert len(e["benefits"]) >= 2 and len(e["steps"]) >= 3 and len(e["cues"]) >= 2 and len(e["mistakes"]) >= 2, e["slug"]
        assert e["summary"] and e["easier"] and e["harder"] and e["safety"] and set(e["equipment"]) <= set(EQUIPMENT), e["slug"]
        for key in ("benefits", "cues", "mistakes"):
            assert len(set(e[key])) == len(e[key]), (e["slug"], key)
    assert {"biceps", "triceps", "chest", "glutes"} <= {m for e in moves for m in e["muscles"]} and "arms" not in {m for e in moves for m in e["muscles"]}


def test_filters_work_alone_and_together():
    c = onboard(register())
    ask = lambda **q: c.get("/api/exercises", params=q).json()  # noqa: E731
    every = ask()
    assert [AREAS[e["areas"][0]] for e in every] == sorted((AREAS[e["areas"][0]] for e in every), key=list(AREAS.values()).index)
    chest = ask(area="chest")
    assert chest and all("chest" in e["areas"] for e in chest) and chest[0]["areas"][0] == "chest"
    assert {e["slug"] for e in ask(muscle="triceps")} >= {"triceps-pushdown", "push-up"}
    assert all(not e["equipment"] for e in ask(equipment="none")) and ask(equipment="none")
    assert all("dumbbells" in e["equipment"] and e["level"] == 1 and "biceps" in e["areas"] for e in ask(equipment="dumbbells", level=1, area="biceps"))
    assert ask(equipment="dumbbells", level=1, area="biceps")
    assert "dumbbell-curl" in {e["slug"] for e in ask(q="biceps")} and "dumbbell-curl" in {e["slug"] for e in ask(q="arms")}
    assert ask(q="hammer curl")[0]["slug"] == "hammer-curl" and ask(q="100%") == []
    card = ask(q="plank")[0]
    assert card["minutes"] >= 1 and card["sets"] >= 1 and card["favourite"] is False and card["done_days"] == 0


def test_shelf_counts_match_the_lists():
    c = onboard(register())
    shelf = c.get("/api/exercises/library").json()
    assert shelf["total"] == len(c.get("/api/exercises").json()) and [a["id"] for a in shelf["areas"]] == list(AREAS)
    for name, group in (("area", "areas"), ("muscle", "muscles"), ("equipment", "equipment")):
        for row in shelf[group]:
            assert row["count"] == len(c.get("/api/exercises", params={name: row["id"]}).json()), row
    assert {m["id"] for m in shelf["muscles"]} <= set(MUSCLES)


def test_favourites_and_recently_viewed_belong_to_one_member():
    c, other = onboard(register()), onboard(register())
    assert c.put("/api/exercises/plank/favourite", json={"on": True}).json() == {"favourite": True}
    for slug in ("squat", "plank", "squat"):
        assert c.get(f"/api/exercises/{slug}").status_code == 200
    shelf = c.get("/api/exercises/library").json()
    assert [e["slug"] for e in shelf["recent"]] == ["squat", "plank"] and shelf["favourites"] == 1
    assert [e["slug"] for e in c.get("/api/exercises?favourite=true").json()] == ["plank"] and c.get("/api/exercises/plank").json()["favourite"]
    empty = other.get("/api/exercises/library").json()
    assert empty["recent"] == [] and empty["favourites"] == 0 and other.get("/api/exercises?favourite=true").json() == []
    c.put("/api/exercises/plank/favourite", json={"on": False})
    assert c.get("/api/exercises?favourite=true").json() == []
    assert c.put("/api/exercises/no-such/favourite", json={"on": True}).status_code == 404


def test_completed_exercises_are_counted_once_a_day_and_show_in_progress():
    from datetime import date
    c = onboard(register())
    today = date.fromisoformat(c.get("/api/me").json()["today"])
    done = lambda on=True, **kw: c.put("/api/exercises/squat/completed", json={"on": on, **kw})  # noqa: E731
    before = c.get("/api/progress").json()
    assert done().json() == {"done_today": True, "done_days": 1, "last_done": today.isoformat()} and done().json()["done_days"] == 1
    assert done(day=(today - timedelta(days=2)).isoformat()).json()["done_days"] == 2
    assert done(day=(today + timedelta(days=1)).isoformat()).status_code == 422
    after = c.get("/api/progress").json()
    minutes = c.get("/api/exercises/squat").json()["minutes"]
    assert after["library_done"] == 2 and after["active_minutes"] == before["active_minutes"] + 2 * minutes and after["active_days"] == 2
    assert 0 < c.get("/api/dashboard").json()["bloom"]["move"] < 1
    assert [e["slug"] for e in c.get("/api/exercises?completed=true").json()] == ["squat"]
    assert c.get("/api/exercises/library").json()["completed"] == 1
    assert done(on=False).json() == {"done_today": False, "done_days": 1, "last_done": (today - timedelta(days=2)).isoformat()}
    export = c.get("/api/export").json()
    assert len(export["exercise_done"]) == 1 and export["exercise_marks"]


def test_ticks_in_the_plan_count_as_completed():
    c = onboard(register())
    today = c.get("/api/me").json()["today"]
    session = next(s for s in c.get("/api/workouts?days=14").json()["sessions"] if s["day"] == today)
    item = c.get(f"/api/workouts/{session['id']}").json()["items"][0]
    slug = item["exercise"]["slug"]
    c.patch(f"/api/workout-items/{item['id']}", json={"done": True})
    e = c.get(f"/api/exercises/{slug}").json()
    assert e["done_today"] and e["done_in_plan"] and e["done_days"] == 1
    assert c.put(f"/api/exercises/{slug}/completed", json={"on": True}).json()["done_days"] == 1, "the same day is not counted twice"


def test_age_limits_cover_saving_and_completing():
    child = onboard(register(age=11))
    assert child.put("/api/exercises/barbell-curl/favourite", json={"on": True}).status_code == 404
    assert child.put("/api/exercises/barbell-curl/completed", json={"on": True}).status_code == 404
    assert child.get("/api/exercises/library").json()["total"] == len(child.get("/api/exercises").json()) < len(parse_exercises())


# ------------------------------------------------------------------ videos
@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """A stand-in for frontend/videos, for the lookup and for the web server."""
    from app.main import app
    monkeypatch.setattr(videos, "FOLDER", tmp_path)
    mounted = next(r.app for r in app.routes if getattr(r, "name", "") == "videos")
    monkeypatch.setattr(mounted, "all_directories", [tmp_path])

    def put(name, data=b"x" * 5000):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
        videos.refresh()
    videos.refresh()
    yield put
    videos.refresh()


def test_a_missing_video_is_named_and_a_new_one_appears(shelf):
    c = onboard(register())
    e = c.get("/api/exercises/push-up").json()
    assert e["video"] is None and e["video_file"] == "frontend/videos/chest/push-up.mp4"
    shelf("chest/push-up.mp4"), shelf("chest/push-up.jpg"), shelf("chest/empty.mp4", b"")
    e = c.get("/api/exercises/push-up").json()
    assert e["video"]["src"].startswith("/videos/chest/push-up.mp4?v=") and e["video"]["poster"].startswith("/videos/chest/push-up.jpg?v=")
    assert e["video"]["type"] == "video/mp4" and "video_file" not in e
    assert [x["slug"] for x in c.get("/api/exercises?video=true").json()] == ["push-up"] and c.get("/api/exercises/library").json()["videos"] == 1


def test_settings_can_point_to_another_file_but_not_to_a_missing_one(shelf):
    shelf("abs/front view.mp4")
    shelf("videos.json", json.dumps({"plank": "abs/front view.mp4", "squat": {"video": "legs/gone.mp4"}, "push-up": {"video": "../secret.mp4"}}).encode())
    src = videos.find("plank", ["abs"])["src"]
    assert src.startswith("/videos/abs/front%20view.mp4?v=") and register().get(src).status_code == 200
    assert videos.find("squat", ["legs"]) is None and videos.find("push-up", ["chest"]) is None
    shelf("videos.json", b"{ not json")
    assert videos.find("plank", ["abs"]) is None


def test_videos_are_sent_in_parts_and_nothing_else_is_served(shelf):
    c = register()
    shelf("chest/push-up.mp4", bytes(range(256)) * 40)
    src = videos.find("push-up", ["chest"])["src"]
    part = c.get(src, headers={"Range": "bytes=256-511", "Accept-Encoding": "gzip"})
    assert part.status_code == 206 and part.content == bytes(range(256)) and part.headers["content-range"] == "bytes 256-511/10240"
    whole = c.get(src, headers={"Accept-Encoding": "gzip"})
    assert whole.headers["content-type"] == "video/mp4" and "content-encoding" not in whole.headers and "immutable" in whole.headers["cache-control"]
    shelf("notes.txt", b"private")
    for path in ("/videos/notes.txt", "/videos/README.md", "/videos/videos.json", "/videos/chest/none.mp4", "/videos/../main.py"):
        assert c.get(path).status_code == 404, path


def test_videos_can_live_on_another_server(shelf, monkeypatch):
    shelf("videos.json", json.dumps({"plank": {"video": "abs/plank.mp4", "poster": "abs/plank.jpg"}}).encode())
    monkeypatch.setattr(videos.get_settings(), "video_base_url", "https://files.example.com/fitnova/")
    assert videos.find("plank", ["abs"]) == {"src": "https://files.example.com/fitnova/abs/plank.mp4", "type": "video/mp4",
                                             "poster": "https://files.example.com/fitnova/abs/plank.jpg"}
    assert videos.find("squat", ["legs"]) is None, "only files that were named are promised"


def test_the_maker_is_named_and_a_borrowed_video_stays_off_the_public_app(shelf, monkeypatch):
    shelf("abs/plank.mp4"), shelf("abs/plank.jpg"), shelf("legs/squat.mp4")
    shelf("videos.json", json.dumps({"plank": {"video": "abs/plank.mp4", "poster": "abs/plank.jpg", "credit": "@maker", "permission": False}}).encode())
    c = register()
    v = videos.find("plank", ["abs"])
    assert v["credit"] == "@maker" and c.get(v["src"]).status_code == 200 and "credit" not in videos.find("squat", ["legs"])
    monkeypatch.setattr(videos.get_settings(), "app_env", "production")
    assert videos.find("plank", ["abs"]) is None and videos.find("squat", ["legs"])
    assert [c.get(f"/videos/{p}").status_code for p in ("abs/plank.mp4", "abs/PLANK.mp4", "abs/x/../plank.mp4", "abs/plank.jpg", "legs/squat.mp4")] == [404, 404, 404, 404, 200]


def test_the_real_video_folder_is_ready():
    folder = ROOT / "frontend" / "videos"
    assert all((folder / a).is_dir() for a in AREAS) and "media-src 'self'" in CSP
    known = {e["slug"] for e in parse_exercises()}
    for slug, entry in json.loads((folder / "videos.json").read_text(encoding="utf-8")).items():
        assert slug in known, slug
        assert (folder / (entry if isinstance(entry, str) else entry["video"])).is_file(), slug
