"""FitNova knowledge as an MCP server, so other AI tools can use the same lexical search as the companion.

Run: python backend/mcp_server.py   (stdio transport). It is read-only and never exposes member data.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from app.db import new_session  # noqa: E402
from app.models import Exercise, Food, Recipe  # noqa: E402
from app.routers.movement import ex_detail  # noqa: E402
from app.services.rag import get_index  # noqa: E402

server = MCPServer("fitnova-knowledge")


@server.tool()
def search_knowledge(query: str, kind: str = "", limit: int = 5) -> list[dict]:
    """Search FitNova recipes, exercises and help articles by keyword (BM25). kind: recipe, exercise, wellbeing or app."""
    with new_session() as db:
        hits = get_index(db).search(query, max(1, min(limit, 10)), lambda d: not kind or d.kind == kind)
    return [{"kind": d.kind, "ref": d.ref, "title": d.title, "score": s, "text": d.text[:900]} for d, s in hits]


@server.tool()
def get_recipe(slug: str) -> dict:
    """One library recipe with ingredients, steps, allergens and approximate nutrition per serving."""
    with new_session() as db:
        r = db.query(Recipe).filter(Recipe.slug == slug, Recipe.owner_id.is_(None)).one_or_none()
        if r is None:
            return {"error": "not found"}
        return {"title": r.title, "summary": r.summary, "cuisine": r.cuisine, "servings": r.servings, "allergens": r.allergens,
                "ingredients": [f"{i.amount} {i.label}" for i in r.ingredients], "steps": r.steps, "swaps": r.swaps, "nutrition": r.nutrition}


@server.tool()
def get_exercise(slug: str) -> dict:
    """One exercise with steps, breathing, alignment cues, common mistakes and safety notes."""
    with new_session() as db:
        e = db.get(Exercise, slug)
        return ex_detail(e) if e else {"error": "not found"}


@server.tool()
def food_values(name: str) -> list[dict]:
    """Reference nutrients per 100 g from USDA FoodData Central for foods whose name matches."""
    with new_session() as db:
        rows = db.query(Food).filter(Food.name.icontains(name, autoescape=True), Food.per_100g.isnot(None)).limit(8)
        return [{"name": f.name, "per_100g": f.per_100g, "fdc_id": f.fdc_id, "usda_record": f.usda_name, "stand_in_for": f.proxy} for f in rows]


if __name__ == "__main__":
    server.run()
