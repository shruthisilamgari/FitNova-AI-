"""Search and library answers work in the member's own language."""
import pytest
from conftest import onboard, register
from test_ai import ask

from app.services import words

# language: spinach, squat, water, a question about water, a question about a squat
ASKED = {
    "hi": ("पालक", "स्क्वाट", "पानी", "पानी ट्रैकर का इस्तेमाल कैसे करें?", "गॉब्लेट स्क्वाट कैसे करें?"),
    "te": ("పాలకూర", "స్క్వాట్", "నీటి", "నీటి ట్రాకర్ ఎలా వాడాలి?", "గాబ్లెట్ స్క్వాట్ ఎలా చేయాలి?"),
    "fr": ("épinards", "squat", "eau", "Comment utiliser le suivi de l’eau ?", "Comment faire un goblet squat ?"),
    "es": ("espinaca", "sentadilla", "agua", "¿Cómo uso el registro de agua?", "¿Cómo hago la sentadilla goblet?"),
}


@pytest.fixture(params=ASKED)
def abroad(request):
    c = onboard(register())
    assert c.patch("/api/profile", json={"language": request.param}).status_code == 200
    return c, request.param, ASKED[request.param]


def test_search_understands_the_members_language(abroad):
    c, _, (spinach, squat, water, *_) = abroad
    english = {r["slug"] for r in c.get("/api/recipes", params={"q": "spinach"}).json()["items"]}
    own = {r["slug"] for r in c.get("/api/recipes", params={"q": spinach}).json()["items"]}
    assert "palak-paneer" in own and len(own & english) > len(english) / 2
    assert "palak-paneer" in {r["slug"] for r in c.get("/api/recipes", params={"ingredient": spinach}).json()["items"]}
    assert "goblet-squat" in {e["slug"] for e in c.get("/api/exercises", params={"q": squat}).json()}
    assert any("pinach" in f["name"] for f in c.get("/api/recipes/foods", params={"q": spinach}).json())
    found = c.get("/api/ai/search", params={"q": water}).json()
    assert any("water" in f["title"].lower() for f in found), found
    assert any(f["link"].endswith("palak-paneer") for f in c.get("/api/ai/search", params={"q": spinach}).json())


def test_library_answers_come_in_the_members_language(abroad):
    c, language, (*_, about_water, about_squat) = abroad
    for question, title in ((about_water, "Using the water tracker"), (about_squat, "Goblet Squat")):
        start, text, end = ask(c, question)
        assert end["provider"] == "library" and start["sources"][0]["title"] == title, start
        assert text.startswith(f"**{words.say(title, language)}**")
        lines = [x for x in text.splitlines() if x and not x.startswith("**")]
        assert not [x for x in lines if " the " in x], "no English is left over"


def test_words_must_start_a_word_in_latin_scripts():
    assert "Rice" in words.english("riz", "fr") and not any("orizon" in words.say(x, "fr") for x in words.english("riz", "fr"))
    assert words.english("a", "fr") == [] and words.english("rice", "en") == []
    assert words.english("epinards", "fr") == words.english("ÉPINARDS", "fr") != []
