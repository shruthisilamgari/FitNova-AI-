"""Reads the human-editable seed files and writes them to PostgreSQL. Safe to run again."""
import json
import re
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Challenge, Exercise, Food, Recipe, RecipeIngredient
from ..services.nutrition import summarise_recipe

HERE = Path(__file__).parent
STEP = re.compile(r"^\d+\.\s+")
RANK = {"vegan": 0, "veg": 1, "egg": 2, "fish": 3, "meat": 4}


def split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def parse_recipes() -> list[dict]:
    out: list[dict] = []
    for path in sorted((HERE / "recipes").glob("*.recipes")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            mark, rest = line[0], line[1:].strip()
            if mark == "@":
                f = [p.strip() for p in rest.split("|")]
                if len(f) != 12:
                    raise ValueError(f"{path.name}:{n}: expected 12 fields, found {len(f)}")
                out.append(dict(slug=f[0], title=f[1], books=split(f[2]), cuisine=f[3], categories=split(f[4]),
                                seasons=split(f[5]), prep_minutes=int(f[6]), cook_minutes=int(f[7]), difficulty=f[8],
                                servings=int(f[9]), budget=f[10], art=f[11], summary="", rest_note="", steps=[], swaps=[],
                                serving_note="", ingredients=[]))
            elif mark == ">":
                out[-1]["summary"] = rest
            elif mark == "*":
                out[-1]["rest_note"] = rest
            elif mark == "~":
                out[-1]["swaps"].append(rest)
            elif mark == "!":
                out[-1]["serving_note"] = rest
            elif mark == "-":
                f = [p.strip() for p in rest.split("|")]
                key, grams = f[1].split(":")
                out[-1]["ingredients"].append(dict(amount=f[0], food_key=key, grams=float(grams),
                                                   label=f[2] if len(f) > 2 else None))
            elif STEP.match(line):
                out[-1]["steps"].append(STEP.sub("", line))
            else:
                raise ValueError(f"{path.name}:{n}: unreadable line: {line[:60]}")
    return out


def parse_exercises() -> list[dict]:
    out: list[dict] = []
    keys = {"s": "start", "in": "inhale", "ex": "exhale", "e": "easier", "h": "harder", "g": "areas"}
    for n, line in enumerate((HERE / "exercises.txt").read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            f = [p.strip() for p in line[1:].split("|")]
            if len(f) != 12:
                raise ValueError(f"exercises.txt:{n}: expected 12 fields, found {len(f)}")
            out.append(dict(slug=f[0], name=f[1], kind=f[2], places=split(f[3]), equipment=split(f[4]), muscles=split(f[5]),
                            pattern=f[6], level=int(f[7]), min_age=int(f[8]), measure=f[9], dose=int(f[10]),
                            form_rule=f[11] or None, areas=[], benefits=[], steps=[], cues=[], mistakes=[], summary="", safety=""))
        elif line[0] == ">":
            out[-1]["summary"] = line[1:].strip()
        elif line[0] == "*":
            out[-1]["benefits"].append(line[1:].strip())
        elif line[0] == "+":
            out[-1]["cues"].append(line[1:].strip())
        elif line[0] == "-":
            out[-1]["mistakes"].append(line[1:].strip())
        elif line[0] == "!":
            out[-1]["safety"] = line[1:].strip()
        elif STEP.match(line):
            out[-1]["steps"].append(STEP.sub("", line))
        else:
            key, _, value = line.partition(":")
            out[-1][keys[key]] = split(value) if key == "g" else value.strip()
    return out


def parse_knowledge() -> list[dict]:
    """Help articles: '# title', optional 'link:' and 'keywords:' lines, then the text."""
    docs = []
    for path in sorted((HERE / "knowledge").glob("*.md")):
        for block in re.split(r"^# ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            title, _, body = block.partition("\n")
            meta = dict(re.findall(r"^(link|keywords): (.+)$", body, flags=re.M))
            text = re.sub(r"^(link|keywords): .+\n", "", body, flags=re.M).strip()
            docs.append({"kind": "app" if path.stem == "app-guide" else "wellbeing", "title": title.strip(),
                         "text": text, "keywords": meta.get("keywords", ""), "link": meta.get("link", "")})
    return docs


def derive(ingredients: list[dict], foods: dict[str, Food]) -> tuple[str, list[str]]:
    """Diet class and allergens always come from the ingredients, never from a hand-typed label."""
    used = [foods[i["food_key"]] for i in ingredients if i["food_key"]]
    diet = max((f.diet_class for f in used), key=RANK.get, default="vegan")
    return diet, sorted({a for f in used for a in f.allergens})


def seed_library(db: Session) -> dict:
    for row in json.loads((HERE / "foods.json").read_text(encoding="utf-8"))["foods"]:
        db.merge(Food(**row))
    db.flush()
    foods = {f.key: f for f in db.scalars(select(Food))}
    existing = {r.slug: r for r in db.scalars(select(Recipe).where(Recipe.owner_id.is_(None)))}
    recipes = parse_recipes()
    for data in recipes:
        items = data.pop("ingredients")
        for i in items:
            i["label"] = i["label"] or foods[i["food_key"]].name
        diet, allergens = derive(items, foods)
        nutrition = summarise_recipe([(i["food_key"], i["grams"]) for i in items], data["servings"], foods)
        recipe = existing.get(data["slug"]) or Recipe(slug=data["slug"])
        for key, value in {**data, "diet_class": diet, "allergens": allergens, "nutrition": nutrition}.items():
            setattr(recipe, key, value)
        db.add(recipe)
        db.flush()
        db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id))
        db.add_all(RecipeIngredient(recipe_id=recipe.id, position=n, **i) for n, i in enumerate(items))
    exercises = parse_exercises()
    for data in exercises:
        db.merge(Exercise(**data))
    challenges = json.loads((HERE / "challenges.json").read_text(encoding="utf-8"))
    for data in challenges:
        db.merge(Challenge(**data))
    db.commit()
    return {"foods": len(foods), "recipes": len(recipes), "exercises": len(exercises), "challenges": len(challenges)}


if __name__ == "__main__":
    from ..db import new_session
    with new_session() as session:
        print("Seeded:", seed_library(session))
