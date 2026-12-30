from datetime import date, time, timedelta

import pytest
from conftest import onboard, register
from sqlalchemy import func, select

from app.models import Food, Recipe
from app.services.meals import analyse_gaps
from app.services.nutrition import season_for


def test_library_is_complete(db):
    rows = db.scalars(select(Recipe).where(Recipe.owner_id.is_(None))).all()
    assert len(rows) >= 90
    for r in rows:
        assert len(r.steps) >= 1 and r.ingredients and r.summary and r.art, r.slug
        assert r.nutrition["per_serving"]["kcal"] >= 0, r.slug
    for book, least in (("veg", 30), ("protein", 18), ("plant", 20)):
        assert db.scalar(select(func.count()).select_from(Recipe).where(Recipe.books.contains([book]))) >= least
    for category in ("breakfast", "lunch", "dinner", "tiffin", "drinks", "smoothies", "desserts", "salads", "soups", "quick"):
        assert db.scalar(select(func.count()).select_from(Recipe).where(Recipe.categories.contains([category]))) >= 3, category


def test_books_hold_only_fitting_recipes(db):
    for r in db.scalars(select(Recipe).where(Recipe.owner_id.is_(None))):
        if "plant" in r.books:
            assert r.diet_class == "vegan", f"{r.slug} is {r.diet_class}"
        if "veg" in r.books:
            assert r.diet_class in ("vegan", "veg"), f"{r.slug} is {r.diet_class}"


def test_nutrition_is_plausible_and_traceable(db):
    for r in db.scalars(select(Recipe).where(Recipe.owner_id.is_(None))):
        n = r.nutrition["per_serving"]
        from_macros = 4 * n["protein"] + 4 * n["carbs"] + 9 * n["fat"]
        assert n["kcal"] <= 1100, f"{r.slug}: {n['kcal']}"
        assert abs(from_macros - n["kcal"]) <= max(45, n["kcal"] * 0.3), f"{r.slug}: {n}"
    assert all(f.fdc_id and f.usda_name for f in db.scalars(select(Food).where(Food.per_100g.isnot(None))))


def test_search_filters():
    c = onboard(register())
    get = lambda **q: c.get("/api/recipes", params=q).json()  # noqa: E731
    assert any(i["slug"] == "idli" for i in get(q="idli")["items"])
    assert all("breakfast" in i["categories"] for i in get(category="breakfast")["items"])
    assert all(i["minutes"] <= 15 for i in get(max_minutes=15)["items"])
    vegan = get(diet="vegan")
    assert vegan["count"] > 20 and all(i["diet_class"] == "vegan" for i in vegan["items"])
    assert {i["slug"] for i in get(ingredient="ragi")["items"]} >= {"ragi-java", "ragi-mudde", "ragi-muffins"}
    assert get(q="100%")["count"] == 0
    milk_free = c.get("/api/recipes?without=milk&without=gluten").json()["items"]
    assert milk_free and not {"lassi", "vegetable-upma"} & {i["slug"] for i in milk_free}


def test_allergies_and_diet_are_respected_in_every_plan():
    c = onboard(register(), diet="vegetarian", allergies=["peanut", "nuts"], intolerances=["lactose"], dislikes=["mushroom"])
    start = c.get("/api/me").json()["today"]
    plan = c.post("/api/meal-plan/generate", json={"start": start, "days": 7}).json()
    assert len(plan["items"]) == 35 and plan["no_match"] == []
    for item in plan["items"]:
        d = c.get(f"/api/recipes/{item['recipe']['slug']}").json()
        assert not {"peanut", "nuts", "milk"} & set(d["allergens"]) and d["diet_class"] in ("vegan", "veg"), d["slug"]
    lunches = [i["recipe"]["slug"] for i in plan["items"] if i["slot"] == "lunch"]
    assert len(set(lunches)) >= 5, "lunches should vary across the week"


def test_vegan_plan_and_custom_meals_survive_replanning():
    c = onboard(register(), diet="vegan")
    day = c.get("/api/me").json()["today"]
    c.put("/api/meal-plan/item", json={"day": day, "slot": "lunch", "custom_title": "Lunch at grandma's"})
    plan = c.post("/api/meal-plan/generate", json={"start": day, "days": 1}).json()["items"]
    by_slot = {i["slot"]: i for i in plan}
    assert by_slot["lunch"]["custom_title"] == "Lunch at grandma's"
    assert all(i["recipe"]["diet_class"] == "vegan" for i in plan if i["recipe"])
    options = c.get(f"/api/meal-plan/item/{by_slot['dinner']['id']}/options").json()
    assert options and by_slot["dinner"]["recipe"]["slug"] not in [o["slug"] for o in options]


def test_shopping_list_adds_up_and_scales():
    c = onboard(register())
    day = c.get("/api/me").json()["today"]
    for slot, slug in (("lunch", "vegetable-pulao"), ("dinner", "rajma-rice")):
        c.put("/api/meal-plan/item", json={"day": day, "slot": slot, "recipe_slug": slug})
    c.post("/api/shopping", json={"label": "Tea towels"})
    assert c.post("/api/shopping/from-plan", json={"start": day, "days": 1, "people": 4}).status_code == 200
    items = {i["label"]: i for i in c.get("/api/shopping").json()}
    assert items["Rice"]["amount"] == "470 g"  # 280 g and 190 g, both recipes serve four
    assert "Tea towels" in items
    c.patch(f"/api/shopping/{items['Rice']['id']}", json={"done": True})
    c.delete("/api/shopping?only_done=true")
    assert "Rice" not in {i["label"] for i in c.get("/api/shopping").json()}


def test_favourites_recent_and_custom_recipes():
    c, other = onboard(register()), onboard(register())
    c.put("/api/recipes/pesarattu/favourite", json={"on": True})
    c.get("/api/recipes/dhokla")
    assert [i["slug"] for i in c.get("/api/recipes?favourite=true").json()["items"]] == ["pesarattu"]
    assert c.get("/api/recipes/books").json()["recent"][0]["slug"] == "dhokla"
    made = c.post("/api/recipes", json={"title": "Paneer toast", "categories": ["tiffin"], "prep_minutes": 5, "cook_minutes": 5, "servings": 2, "diet_class": "vegan",
                                        "ingredients": [{"label": "Paneer", "grams": 100, "food_key": "paneer"}, {"label": "Bread", "grams": 80, "food_key": "bread"}],
                                        "steps": ["Toast the bread and top it."]}).json()
    assert made["diet_class"] == "veg" and set(made["allergens"]) == {"milk", "gluten"}, "labels follow the ingredients"
    assert other.get(f"/api/recipes/{made['slug']}").status_code == 404
    assert c.delete("/api/recipes/idli").status_code == 403
    assert c.delete(f"/api/recipes/{made['slug']}").status_code == 200


def test_allergy_conflicts_are_flagged_on_recipes():
    c = onboard(register(), allergies=["peanut"])
    assert c.get("/api/recipes/poha").json()["conflicts"] == ["peanut"]
    assert "poha" not in {i["slug"] for i in c.get("/api/recipes?fits_me=true").json()["items"]}


def test_meal_log_totals_for_adults_only():
    adult = onboard(register())
    adult.post("/api/meals", json={"slot": "breakfast", "recipe_slug": "idli", "quantity": 2})
    adult.post("/api/meals", json={"slot": "morning", "food_key": "banana", "quantity": 100})
    adult.post("/api/meals", json={"slot": "lunch", "title": "Office thali"})
    day = adult.get("/api/meals").json()
    one = adult.get("/api/recipes/idli").json()["nutrition"]["per_serving"]["kcal"]
    assert day["totals"]["kcal"] == pytest.approx(2 * one + 89, abs=2)
    assert day["without_values"] == ["Office thali"] and day["groups"]["fruit"] == 1
    teen = onboard(register(age=15))
    logged = teen.post("/api/meals", json={"slot": "breakfast", "recipe_slug": "idli"}).json()
    body = teen.get("/api/meals").json()
    assert logged["nutrition"] is None and body["totals"] is None and "values" not in body["week"][0] and body["groups"]
    assert "per_serving" not in teen.get("/api/recipes/idli").json()["nutrition"]


def test_meals_are_private_and_not_in_the_future():
    c, other = onboard(register()), onboard(register())
    made = c.post("/api/meals", json={"slot": "lunch", "title": "Curd rice"}).json()
    assert other.delete(f"/api/meals/{made['id']}").status_code == 404
    ahead = (date.today() + timedelta(days=3)).isoformat()
    assert c.post("/api/meals", json={"slot": "lunch", "title": "x", "day": ahead}).status_code == 422


def test_gap_analysis_uses_the_members_own_range():
    gaps = analyse_gaps({"breakfast": time(8), "morning": time(9), "lunch": time(13), "dinner": time(21)}, 120, 300)
    assert [(g["minutes"], g["status"]) for g in gaps] == [(60, "close"), (240, "within"), (480, "wide")]


def test_reminders_edit_snooze_skip_done():
    c = onboard(register())
    r = c.patch("/api/reminders/lunch", json={"at": "14:30"}).json()
    assert next(i for i in r["items"] if i["slot"] == "lunch")["at"] == "14:30"
    assert next(g for g in r["gaps"] if g["to"] == "lunch")["to_time"] == "14:30"
    snoozed = c.post("/api/reminders/lunch/action", json={"action": "snoozed", "minutes": 15}).json()
    assert next(i for i in snoozed["items"] if i["slot"] == "lunch")["snooze_until"]
    for action in ("skipped", "done", "open"):
        out = c.post("/api/reminders/lunch/action", json={"action": action}).json()
        assert next(i for i in out["items"] if i["slot"] == "lunch")["status"] == action
    assert c.patch("/api/reminders/lunch", json={"enabled": False}).json()["items"][2]["enabled"] is False
    assert c.patch("/api/reminders/brunch", json={"enabled": False}).status_code == 422


def test_water_log_edit_and_week():
    c = onboard(register())
    a = c.post("/api/water", json={"ml": 250}).json()
    c.post("/api/water", json={"ml": 500})
    c.patch(f"/api/water/{a['id']}", json={"ml": 300})
    w = c.get("/api/water").json()
    assert w["total"] == 800 and w["week"][-1]["ml"] == 800 and w["goal"] is None
    c.delete(f"/api/water/{a['id']}")
    assert c.get("/api/water").json()["total"] == 500


def test_queued_changes_apply_once():
    c = onboard(register())
    for _ in range(3):
        r = c.post("/api/water", json={"ml": 200}, headers={"Idempotency-Key": "queued-1"})
        assert r.status_code in (200, 201)
    assert c.get("/api/water").json()["total"] == 200
    bad = c.post("/api/meals", json={"slot": "lunch", "recipe_slug": "missing"}, headers={"Idempotency-Key": "queued-2"})
    assert bad.status_code == 404
    ok = c.post("/api/meals", json={"slot": "lunch", "recipe_slug": "idli"}, headers={"Idempotency-Key": "queued-2"})
    assert ok.status_code == 201, "a failed attempt must not use up the key"


def test_seasons():
    assert [season_for(date(2026, m, 5)) for m in (1, 4, 7, 11)] == ["winter", "summer", "monsoon", "winter"]
