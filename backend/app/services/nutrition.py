"""Nutrition maths and the rule-based meal planner. No AI model is involved here."""
import random
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import and_, not_, or_, select
from sqlalchemy.orm import Session

from ..models import Food, MealPlanItem, Profile, Recipe, RecipeIngredient, RecipeMark

FIELDS = ("kcal", "protein", "carbs", "fat", "fibre", "sugars", "sodium", "calcium", "iron")
SOURCE = "USDA FoodData Central, SR Legacy"
DIET_ALLOWS = {"vegan": ["vegan"], "vegetarian": ["vegan", "veg"],
               "non-vegetarian": ["vegan", "veg", "egg", "fish", "meat"]}
INTOLERANCE_ALLERGEN = {"lactose": "milk", "gluten": "gluten"}
SLOT_CATEGORIES = {"breakfast": ["breakfast"], "morning": ["drinks", "smoothies", "tiffin"], "lunch": ["lunch"],
                   "evening": ["tiffin", "salads", "soups"], "dinner": ["dinner"]}
BUDGET_RANK = {"low": 0, "medium": 1, "high": 2}
GROUP_BY_AISLE = {"Grains": "grains", "Bakery": "grains", "Pulses": "protein", "Eggs": "protein", "Meat and fish": "protein",
                  "Chilled": "protein", "Vegetables": "vegetables", "Fruit": "fruit", "Dairy": "dairy", "Dry fruit": "nuts"}


def nutrients_for(per_100g: dict, grams: float) -> dict:
    return {k: per_100g[k] * grams / 100 for k in FIELDS if k in per_100g}


def add_up(parts: list[dict | None]) -> dict:
    total: dict[str, float] = defaultdict(float)
    for part in parts:
        for k in FIELDS:
            if part and k in part:
                total[k] += part[k]
    return tidy(total)


def tidy(values: dict) -> dict:
    return {k: round(v, 1 if k == "iron" else 0) for k, v in values.items()}


def summarise_recipe(items: list[tuple[str | None, float]], servings: int, foods: dict[str, Food]) -> dict:
    total: dict[str, float] = defaultdict(float)
    proxies, missing, groups = [], [], set()
    for key, grams in items:
        food = foods.get(key) if key else None
        if key == "water":
            continue
        if food is None or not food.per_100g:
            missing.append(food.name if food else "unlisted ingredient")
            continue
        if food.proxy:
            proxies.append({"food": food.name, "uses": food.proxy})
        if grams >= 25 and food.aisle in GROUP_BY_AISLE:
            groups.add(GROUP_BY_AISLE[food.aisle])
        for k, v in nutrients_for(food.per_100g, grams).items():
            total[k] += v
    return {"per_serving": tidy({k: v / servings for k, v in total.items()}), "source": SOURCE, "proxies": proxies,
            "not_counted": sorted(set(missing)), "groups": sorted(groups)}


def season_for(day: date) -> str:
    """Seasons follow the Indian calendar, which the recipe library is built around."""
    return "summer" if 3 <= day.month <= 5 else "monsoon" if 6 <= day.month <= 9 else "winter"


def avoided(profile: Profile) -> set[str]:
    return set(profile.allergies) | {INTOLERANCE_ALLERGEN[i] for i in profile.intolerances if i in INTOLERANCE_ALLERGEN}


def visible_to(user_id):
    return or_(Recipe.owner_id.is_(None), Recipe.owner_id == user_id)


def safe_filter(profile: Profile):
    """SQL condition: fits the member's diet, allergies, intolerances and dislikes."""
    parts = [Recipe.diet_class.in_(DIET_ALLOWS[profile.diet])]
    if avoid := avoided(profile):
        parts.append(not_(Recipe.allergens.overlap(sorted(avoid))))
    for word in profile.dislikes:
        like = f"%{word.strip().lower().replace('%', '')}%"
        parts.append(not_(Recipe.ingredients.any(RecipeIngredient.label.ilike(like))))
        parts.append(not_(Recipe.title.ilike(like)))
    return and_(*parts)


def conflicts(recipe: Recipe, profile: Profile) -> list[str]:
    return sorted(set(recipe.allergens) & avoided(profile))


def score(recipe: Recipe, profile: Profile, season: str, liked: set, used: dict, rng: random.Random) -> float:
    value = rng.random() * 2
    if profile.cuisines:
        value += 3 if recipe.cuisine in profile.cuisines else -1
    elif recipe.cuisine != "International":
        value += 1.5  # Indian food leads unless the member chooses otherwise
    if recipe.seasons:
        value += 2 if season in recipe.seasons else -2.5
    value -= 1.5 * max(0, BUDGET_RANK[recipe.budget] - BUDGET_RANK[profile.budget])
    if profile.pantry:
        labels = " ".join(i.label.lower() for i in recipe.ingredients)
        value += min(3, sum(1 for p in profile.pantry if p.strip().lower() in labels))
    if recipe.id in liked:
        value += 2
    return value - 4 * used.get(recipe.id, 0)


def candidates(db: Session, user_id, profile: Profile, slot: str) -> list[Recipe]:
    base = select(Recipe).where(visible_to(user_id), safe_filter(profile), Recipe.categories.overlap(SLOT_CATEGORIES[slot]))
    if slot in ("morning", "evening"):
        base = base.where(not_(Recipe.categories.overlap(["lunch"])))
    quick = base.where(Recipe.prep_minutes + Recipe.cook_minutes <= profile.max_cook_minutes)
    # A fixed order keeps a seeded draw repeatable.
    return (list(db.scalars(quick.order_by(Recipe.slug))) or list(db.scalars(base.order_by(Recipe.slug))))


def plan_meals(db: Session, user_id, profile: Profile, start: date, days: int, *, slots: list[str], season: str | None = None,
               seed: int | None = None, keep_custom: bool = True) -> list[MealPlanItem]:
    """Fill each slot with the best-fitting recipe, avoiding repeats across the plan."""
    rng = random.Random(seed)
    season = season or season_for(start)
    liked = set(db.scalars(select(RecipeMark.recipe_id).where(RecipeMark.user_id == user_id, RecipeMark.favourite)))
    end = start + timedelta(days=days)
    existing = {(i.day, i.slot): i for i in db.scalars(select(MealPlanItem).where(
        MealPlanItem.user_id == user_id, MealPlanItem.day >= start - timedelta(days=3), MealPlanItem.day < end))}
    used: dict = defaultdict(int)
    for (day, _), item in existing.items():
        if day < start and item.recipe_id:
            used[item.recipe_id] += 1
    pools = {slot: candidates(db, user_id, profile, slot) for slot in slots}
    out = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        for slot in slots:
            item = existing.get((day, slot))
            if item and item.custom_title and keep_custom:
                out.append(item)
                continue
            if not pools[slot]:
                continue
            best = max(pools[slot], key=lambda r: score(r, profile, season, liked, used, rng))
            used[best.id] += 1
            if item is None:
                item = MealPlanItem(user_id=user_id, day=day, slot=slot)
                db.add(item)
            item.recipe, item.recipe_id, item.custom_title = best, best.id, ""
            out.append(item)
    db.flush()
    return out


def shopping_from(recipes: list[tuple[Recipe, float]], foods: dict[str, Food]) -> list[dict]:
    """Combine ingredients across recipes. Each recipe is scaled by the servings needed."""
    grams: dict[str, float] = defaultdict(float)
    for recipe, scale in recipes:
        for i in recipe.ingredients:
            if i.food_key and i.food_key != "water":
                grams[i.food_key] += i.grams * scale
    rows = []
    for key, g in grams.items():
        food = foods[key]
        amount = "a little" if g < 3 else f"{round(g)} g" if g < 1000 else f"{g / 1000:.1f} kg"
        rows.append({"label": food.name, "amount": amount, "aisle": food.aisle})
    return sorted(rows, key=lambda r: (r["aisle"], r["label"]))
