from collections import Counter
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, not_, or_, select
from sqlalchemy.dialects.postgresql import insert

from ..catalog import BOOKS, CATEGORIES
from ..deps import Db, Guarded, Me, Once
from ..errors import ApiError, not_found
from ..models import Food, Recipe, RecipeIngredient, RecipeMark, ShoppingItem, utcnow
from ..seed.loader import derive
from ..services import plans, words
from ..services.ai import providers, tools
from ..services.nutrition import (
    avoided, candidates, conflicts, safe_filter, season_for, shopping_from, summarise_recipe, visible_to,
)

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


def nutrition_view(recipe: Recipe, minor: bool) -> dict | None:
    """Under 18, the app shows food groups and no nutrient numbers."""
    if not recipe.nutrition:
        return None
    return {"groups": recipe.nutrition["groups"]} if minor else recipe.nutrition


def card(r: Recipe, me, favourites: set) -> dict:
    return {"id": r.id, "slug": r.slug, "title": r.title, "summary": r.summary, "cuisine": r.cuisine, "minutes": r.prep_minutes + r.cook_minutes,
            "difficulty": r.difficulty, "servings": r.servings, "diet_class": r.diet_class, "categories": r.categories, "seasons": r.seasons,
            "art": r.art, "origin": r.origin, "favourite": r.id in favourites, "conflicts": conflicts(r, me.profile)}


def detail(r: Recipe, me, favourites: set) -> dict:
    return {**card(r, me, favourites), "prep_minutes": r.prep_minutes, "cook_minutes": r.cook_minutes, "rest_note": r.rest_note,
            "books": r.books, "allergens": r.allergens, "budget": r.budget, "steps": r.steps, "swaps": r.swaps,
            "serving_note": r.serving_note, "nutrition": nutrition_view(r, me.is_minor),
            "ingredients": [{"label": i.label, "amount": i.amount, "grams": i.grams, "food_key": i.food_key} for i in r.ingredients]}


def favourites_of(db, user_id) -> set:
    return set(db.scalars(select(RecipeMark.recipe_id).where(RecipeMark.user_id == user_id, RecipeMark.favourite)))


def find(db, me, slug: str) -> Recipe:
    row = db.scalar(select(Recipe).where(Recipe.slug == slug, visible_to(me.id)))
    if not row:
        raise not_found("That recipe")
    return row


def recipe_of_the_day(db, me) -> Recipe | None:
    """The same pick all day: something that fits the member and the season."""
    pool = candidates(db, me.id, me.profile, ["breakfast", "lunch", "dinner"][me.today.toordinal() % 3])
    in_season = [r for r in pool if not r.seasons or season_for(me.today) in r.seasons] or pool
    return in_season[(me.today.toordinal() * 7 + me.id.int) % len(in_season)] if in_season else None


@router.get("/books")
def books(me: Me, db: Db):
    counts = {b: db.scalar(select(func.count()).select_from(Recipe).where(Recipe.owner_id.is_(None), Recipe.books.contains([b]))) for b in BOOKS}
    marks = favourites_of(db, me.id)
    recent = db.scalars(select(Recipe).join(RecipeMark, RecipeMark.recipe_id == Recipe.id).where(
        RecipeMark.user_id == me.id, RecipeMark.viewed_at.isnot(None)).order_by(RecipeMark.viewed_at.desc()).limit(8)).all()
    pick = recipe_of_the_day(db, me)
    mine = db.scalar(select(func.count()).select_from(Recipe).where(Recipe.owner_id == me.id))
    return {"books": [{"id": k, **v, "count": counts[k]} for k, v in BOOKS.items()], "recent": [card(r, me, marks) for r in recent],
            "of_the_day": card(pick, me, marks) if pick else None, "favourites": len(marks), "mine": mine, "season": season_for(me.today)}


@router.get("")
def search(me: Me, db: Db, q: str = Query("", max_length=80), book: str = "", category: str = "", cuisine: str = "",
           diet: Literal["", "vegan", "vegetarian", "non-vegetarian"] = "", max_minutes: int = Query(0, ge=0), ingredient: str = Query("", max_length=60),
           without: Annotated[list[str], Query()] = [], season: str = "", favourite: bool = False, mine: bool = False, fits_me: bool = False):
    stmt = select(Recipe).where(visible_to(me.id))
    if book:
        stmt = stmt.where(Recipe.books.contains([book]))
    if category in CATEGORIES:
        stmt = stmt.where(Recipe.categories.contains([category]))
    if cuisine:
        stmt = stmt.where(Recipe.cuisine == cuisine)
    if diet:
        stmt = stmt.where(Recipe.diet_class.in_({"vegan": ["vegan"], "vegetarian": ["vegan", "veg"], "non-vegetarian": ["egg", "fish", "meat"]}[diet]))
    if max_minutes:
        stmt = stmt.where(Recipe.prep_minutes + Recipe.cook_minutes <= max_minutes)
    if without:
        stmt = stmt.where(not_(Recipe.allergens.overlap(without)))
    if season:
        stmt = stmt.where(or_(func.cardinality(Recipe.seasons) == 0, Recipe.seasons.contains([season])))
    for word in [w for w in ingredient.replace(",", " ").split() if w]:
        stmt = stmt.where(Recipe.ingredients.any(or_(RecipeIngredient.label.icontains(word, autoescape=True),
                                                     RecipeIngredient.label.in_(words.english(word, me.profile.language)))))
    for word in q.split():
        same = words.english(word, me.profile.language)
        stmt = stmt.where(or_(Recipe.title.icontains(word, autoescape=True), Recipe.summary.icontains(word, autoescape=True),
                              Recipe.cuisine.icontains(word, autoescape=True), Recipe.summary.in_(same), Recipe.cuisine.in_(same),
                              Recipe.ingredients.any(or_(RecipeIngredient.label.icontains(word, autoescape=True),
                                                         RecipeIngredient.label.in_(same)))))
    if mine:
        stmt = stmt.where(Recipe.owner_id == me.id)
    if fits_me:
        stmt = stmt.where(safe_filter(me.profile))
    marks = favourites_of(db, me.id)
    if favourite:
        stmt = stmt.where(Recipe.id.in_(marks))
    rows = db.scalars(stmt.order_by(Recipe.title)).all()
    return {"count": len(rows), "items": [card(r, me, marks) for r in rows]}


@router.get("/foods")
def foods(me: Me, db: Db, q: str = Query("", max_length=60)):
    rows = db.scalars(select(Food).where(or_(Food.name.icontains(q, autoescape=True), Food.name.in_(words.english(q, me.profile.language))),
                                         Food.per_100g.isnot(None)).order_by(Food.name).limit(20))
    return [{"key": f.key, "name": f.name, "proxy": f.proxy} for f in rows]


class IngredientIn(BaseModel):
    label: str = Field(min_length=1, max_length=140)
    amount: str = Field("", max_length=50)
    grams: float = Field(0, ge=0, le=10000)
    food_key: str | None = Field(None, max_length=40)


class RecipeIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    summary: str = Field("", max_length=400)
    cuisine: str = Field("International", max_length=40)
    categories: list[Literal["breakfast", "lunch", "dinner", "tiffin", "drinks", "smoothies", "desserts", "salads", "soups", "quick"]] = Field(min_length=1)
    prep_minutes: int = Field(ge=0, le=600)
    cook_minutes: int = Field(ge=0, le=600)
    servings: int = Field(ge=1, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    diet_class: Literal["vegan", "veg", "egg", "fish", "meat"] = "veg"
    allergens: list[str] = []
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=30)
    steps: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(min_length=1, max_length=20)


RANK = ["vegan", "veg", "egg", "fish", "meat"]


def store(db, me, body: RecipeIn, origin: str, swaps=()) -> Recipe:
    library = {f.key: f for f in db.scalars(select(Food))}
    items = [i.model_dump() for i in body.ingredients]
    for i in items:
        i["food_key"] = i["food_key"] if i["food_key"] in library else None
    diet, allergens = derive(items, library)
    known = [i for i in items if i["food_key"] and i["grams"]]
    recipe = Recipe(
        slug=f"my-{uuid4().hex[:12]}", owner_id=me.id, origin=origin, books=[], art="bowl:#F4C98B:leaf", swaps=list(swaps),
        # Matched ingredients can only make the label stricter than what the member entered.
        diet_class=max(diet, body.diet_class, key=RANK.index), allergens=sorted({*allergens, *body.allergens}),
        nutrition=summarise_recipe([(i["food_key"], i["grams"]) for i in items], body.servings, library) if known else None,
        **body.model_dump(exclude={"ingredients", "diet_class", "allergens"}))
    recipe.ingredients = [RecipeIngredient(position=n, **i) for n, i in enumerate(items)]
    db.add(recipe)
    db.flush()
    return recipe


@router.post("", status_code=201, dependencies=[Once])
def create(body: RecipeIn, me: Me, db: Db):
    recipe = store(db, me, body, "custom")
    db.commit()
    return detail(recipe, me, set())


class Wish(BaseModel):
    wish: str = Field(min_length=3, max_length=400)


@router.post("/generate", status_code=201)
def generate(body: Wish, me: Guarded, db: Db):
    """Write a new recipe with the connected AI model. Rejected if it breaks the member's diet or allergies."""
    if not providers.available():
        raise providers.AiUnavailable()
    plans.spend(db, me.id, me.today, "recipe")
    try:
        ai, matched, label = tools.invent_recipe(db, me.profile, me.profile.language, body.wish)
    except ApiError:
        plans.refund(db, me.id, me.today, "recipe")
        raise
    counts = Counter(f.key for f in matched if f)
    data = RecipeIn(
        title=ai.title, summary=ai.summary, cuisine=ai.cuisine, categories=["dinner" if ai.cook_minutes else "tiffin"],
        prep_minutes=ai.prep_minutes, cook_minutes=ai.cook_minutes, servings=ai.servings, diet_class="vegan", steps=ai.steps,
        ingredients=[IngredientIn(label=i.name, amount=i.amount, grams=i.grams, food_key=f.key if f and counts[f.key] == 1 else None)
                     for i, f in zip(ai.ingredients, matched)])
    recipe = store(db, me, data, "ai", ai.swaps[:4])
    db.commit()
    return {**detail(recipe, me, set()), "provider": label}


@router.get("/{slug}")
def read(slug: str, me: Me, db: Db):
    r = find(db, me, slug)
    db.execute(insert(RecipeMark).values(user_id=me.id, recipe_id=r.id, viewed_at=utcnow())
               .on_conflict_do_update(index_elements=["user_id", "recipe_id"], set_={"viewed_at": utcnow()}))
    db.commit()
    similar = db.scalars(select(Recipe).where(visible_to(me.id), Recipe.id != r.id, safe_filter(me.profile),
                                              Recipe.categories.overlap(r.categories)).order_by(func.random()).limit(3)).all()
    marks = favourites_of(db, me.id)
    return {**detail(r, me, marks), "similar": [card(s, me, marks) for s in similar]}


@router.delete("/{slug}")
def remove(slug: str, me: Me, db: Db):
    r = find(db, me, slug)
    if r.owner_id != me.id:
        raise ApiError(403, "not_yours", "Library recipes cannot be deleted.")
    db.delete(r)
    db.commit()
    return {"ok": True}


class Favourite(BaseModel):
    on: bool


@router.put("/{slug}/favourite", dependencies=[Once])
def favourite(slug: str, body: Favourite, me: Me, db: Db):
    r = find(db, me, slug)
    db.execute(insert(RecipeMark).values(user_id=me.id, recipe_id=r.id, favourite=body.on)
               .on_conflict_do_update(index_elements=["user_id", "recipe_id"], set_={"favourite": body.on}))
    db.commit()
    return {"favourite": body.on}


class ToShopping(BaseModel):
    servings: int = Field(ge=1, le=20)


@router.post("/{slug}/shopping", dependencies=[Once])
def to_shopping(slug: str, body: ToShopping, me: Me, db: Db):
    r = find(db, me, slug)
    library = {f.key: f for f in db.scalars(select(Food))}
    rows = shopping_from([(r, body.servings / r.servings)], library)
    rows += [{"label": i.label, "amount": i.amount, "aisle": "Other"} for i in r.ingredients if not i.food_key]
    db.add_all(ShoppingItem(user_id=me.id, **row) for row in rows)
    db.commit()
    return {"added": len(rows)}

