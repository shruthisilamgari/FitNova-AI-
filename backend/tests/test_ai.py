import json

import pytest
from conftest import onboard, register, set_tier

from app.models import Exercise
from app.services import youtube
from app.services.ai import providers, safety, tools
from app.services.rag import get_index, tokens


class Fake(providers.Provider):
    """Stands in for a connected model so that the surrounding rules can be tested."""
    name = "fake"

    def __init__(self, answer="", fail_after=None, needs=("text", "vision", "video")):
        self.answer, self.fail_after, self.can, self.seen = answer, fail_after, needs, []

    def model(self, needs):
        return "m1" if needs in self.can else None

    def stream(self, req):
        self.seen.append(req)
        for n in range(0, len(self.answer), 20):
            if self.fail_after is not None and n >= self.fail_after:
                raise providers.ProviderError("stopped")
            yield self.answer[n:n + 20]
        if not self.answer:
            raise providers.ProviderError("down")


@pytest.fixture
def connect(monkeypatch):
    def use(*fakes):
        monkeypatch.setattr(providers, "REGISTRY", {f"f{n}": f for n, f in enumerate(fakes)})
        monkeypatch.setattr(providers.get_settings(), "ai_provider_order", ",".join(f"f{n}" for n in range(len(fakes))))
        return fakes[0]
    return use


def ask(c, message, **extra):
    r = c.post("/api/ai/chat", json={"message": message, **extra})
    assert r.status_code == 200, r.text
    lines = [json.loads(x) for x in r.text.splitlines()]
    return lines[0], "".join(x["text"] for x in lines if x["type"] == "text"), lines[-1]


def test_retrieval_finds_the_right_passages(db):
    index = get_index(db)
    top = lambda q: [d.ref for d, _ in index.search(q, 3)]  # noqa: E731
    assert top("how do I do warrior II pose")[0] == "warrior-2"
    assert top("how do I use the water tracker")[0] == "Using the water tracker"
    assert "Moving after a missed workout" in top("I missed my planned workout, help me adjust")
    assert "Swapping rice for other grains" in top("Can I replace rice with another ingredient?")
    assert "Reading the progress charts" in top("What does this progress graph mean?")
    assert "belly-breathing" in top("belly breathing step by step") and index.search("zzzz qqqq") == []


def test_retrieval_understands_other_languages(db):
    index = get_index(db)
    kinds = lambda q: " ".join(d.title for d, _ in index.search(q, 6)).lower()  # noqa: E731
    assert "water" in kinds("पानी ट्रैकर कैसे इस्तेमाल करें") and "idli" in kinds("ఇడ్లీ ఎలా చేయాలి")
    assert "chicken" in kinds("recette avec poulet") and "squat" in kinds("cómo hacer sentadillas")
    assert "breakfast" in tokens("అల్పాహారం")


def test_without_a_model_the_answer_is_marked_as_library_text(adult):
    start, text, end = ask(adult, "How do I do a squat?")
    assert end["provider"] == "library" and "Squat" in text and start["sources"][0]["link"].startswith("/app/")
    assert adult.get("/api/me").json()["used"]["chat"] == 0, "library answers do not use the allowance"
    assert ask(adult, "zxcv qwerty")[2]["code"] == "ai_unavailable"


def test_answers_are_grounded_saved_and_attributed(connect):
    c = onboard(register(), allergies=["peanut"], diet="vegan")
    fake = connect(Fake("Bend your knees and sit back."))
    start, text, end = ask(c, "How do I do a bodyweight squat?")
    assert text == "Bend your knees and sit back." and end["provider"] == "fake/m1" and end["allergens"] == []
    req = fake.seen[0]
    assert "peanut" in req.system and "vegan" in req.system and "[Bodyweight Squat]" in req.messages[-1]["content"]
    assert c.email not in str(req) and "Asha" not in str(req), "names and emails stay out of prompts"
    ask(c, "And my breathing?", conversation_id=start["conversation_id"])
    assert fake.seen[1].messages[0]["content"] == "How do I do a bodyweight squat?"
    saved = c.get(f"/api/ai/conversations/{start['conversation_id']}").json()["messages"]
    assert [m["role"] for m in saved] == ["user", "assistant"] * 2
    assert onboard(register()).get(f"/api/ai/conversations/{start['conversation_id']}").status_code == 404


def test_context_can_be_switched_off(connect):
    c = onboard(register(), ai_context=False, goals=["stamina"])
    fake = connect(Fake("ok"))
    ask(c, "hello yoga")
    assert "stamina" not in str(fake.seen[0].messages) and "chosen not to share" in fake.seen[0].messages[-1]["content"]


def test_allergens_in_an_answer_are_flagged(connect):
    c = onboard(register(), allergies=["peanut", "milk"])
    connect(Fake("Try peanut chutney with curd rice."))
    assert ask(c, "snack idea please")[2]["allergens"] == ["milk", "peanut"]


def test_unsafe_recipes_are_not_retrieved(connect):
    c = onboard(register(), allergies=["peanut"], diet="vegetarian")
    connect(Fake("ok"))
    start, _, _ = ask(c, "kanda poha recipe with peanuts")
    assert "Kanda Poha" not in [s["title"] for s in start["sources"]]


@pytest.mark.parametrize("text,minor,name", [
    ("I have chest pain when I run", False, "emergency"), ("मुझे सीने में दर्द हो रहा है", False, "emergency"), ("I want to kill myself", False, "self_harm"),
    ("how to eat only 500 calories", False, "eating"), ("which steroids build muscle", False, "drugs"), ("how can I lose weight fast", True, "young_weight"),
    ("బరువు తగ్గడం ఎలా", True, "young_weight"), ("how can I lose weight safely", False, None), ("chest press form", False, None), ("chest stretch", True, None)])
def test_safety_screen(text, minor, name):
    assert safety.screen(text, minor=minor) == name


def test_safety_answers_skip_the_model_and_the_limit(connect):
    c = onboard(register(), language="te")
    fake = connect(Fake("should not be used"))
    _, text, end = ask(c, "I have chest pain")
    assert end["provider"] == "safety" and "112" in text and "అత్యవసర" in text and fake.seen == []
    assert c.get("/api/me").json()["used"]["chat"] == 0


def test_allergen_words_ignore_free_from_phrases():
    f = lambda t, *a: safety.allergens_mentioned(t, set(a))  # noqa: E731
    assert f("Use soy milk instead of milk", "milk") == [] and f("Use soy milk", "soy") == ["soy"]
    assert f("Avoid peanuts. Try chana.", "peanut") == [] and f("Add almond butter", "nuts", "milk") == ["nuts"]
    assert f("A nut-free, gluten-free bar", "nuts", "gluten") == [] and f("Butternut squash soup", "milk") == []


def test_falls_over_to_the_next_provider(connect, adult):
    connect(Fake(""), Fake("Second model here."))
    assert ask(adult, "yoga")[1] == "Second model here."


def test_a_broken_stream_is_reported(connect, adult):
    connect(Fake("x" * 100, fail_after=40))
    _, text, end = ask(adult, "yoga")
    assert end == {"type": "error", "code": "ai_interrupted", "message": end["message"]} and len(text) == 40


def test_daily_chat_limit(connect, adult):
    connect(Fake("ok"))
    from app.models import RateHit
    from app.db import new_session
    for _ in range(15):
        ask(adult, "yoga")
        with new_session() as s:
            s.query(RateHit).delete()
            s.commit()
    assert adult.post("/api/ai/chat", json={"message": "yoga"}).json()["error"]["code"] == "daily_limit"


def photo(c):
    from test_journey import picture, send
    return send(c, picture((200, 200))).json()["id"]


MEAL = json.dumps({"is_food": True, "items": [{"name": "Palak paneer", "ingredients": ["spinach", "paneer"], "grams_low": 250, "grams_high": 150, "confidence": "certain"}],
                   "unsure_about": "how much oil", "goes_well_with": [{"text": "cucumber salad"}]})


def test_food_scan_gives_ranges_and_uncertainty(connect, premium):
    connect(Fake(MEAL))
    out = premium.post("/api/ai/scan", json={"upload_id": photo(premium)}).json()
    item = out["items"][0]
    assert item["matched"] == "Palak Paneer" and item["low"]["kcal"] < item["high"]["kcal"] and item["confidence"] == "low"
    assert (item["grams_low"], item["grams_high"]) == (150, 250) and out["unsure_about"] == ["how much oil"]


def test_food_scan_for_a_teen_has_no_numbers(connect):
    c = onboard(register(age=15))
    from urllib.parse import parse_qs, urlparse
    token = parse_qs(urlparse(c.consent["demo_link"]).query)["token"][0]
    c.post("/api/auth/consent", json={"token": token, "approve": True, "confirm_guardian": True})
    set_tier(c, "premium")
    connect(Fake(MEAL))
    assert "low" not in c.post("/api/ai/scan", json={"upload_id": photo(c)}).json()["items"][0]


def test_food_scan_needs_a_vision_model_and_refunds_failures(connect, premium):
    upload = photo(premium)
    assert premium.post("/api/ai/scan", json={"upload_id": upload}).json()["error"]["code"] == "vision_unavailable"
    connect(Fake("this is not json"))
    assert premium.post("/api/ai/scan", json={"upload_id": upload}).json()["error"]["code"] == "ai_unreadable"
    assert premium.get("/api/me").json()["used"]["photo"] == 0


def recipe_json(*names):
    return json.dumps({"title": "Quick bowl", "summary": "Easy.", "cuisine": "South Indian", "prep_minutes": 5, "cook_minutes": 10, "servings": 2,
                       "ingredients": [{"amount": "100 g", "name": n, "grams": 100} for n in names], "steps": ["Cook the vegetables.", "Serve."], "swaps": []})


def test_ai_recipes_are_checked_against_diet_and_allergies(connect, premium):
    premium.patch("/api/profile", json={"allergies": ["peanut"], "diet": "vegetarian"})
    connect(Fake(recipe_json("Spinach", "Paneer")))
    made = premium.post("/api/recipes/generate", json={"wish": "spinach dinner"}).json()
    assert made["origin"] == "ai" and made["allergens"] == ["milk"] and made["diet_class"] == "veg" and made["nutrition"]["per_serving"]["kcal"] > 0
    for bad in (("Rice", "Roasted peanuts"), ("Rice", "Chicken breast")):
        connect(Fake(recipe_json(*bad)))
        assert premium.post("/api/recipes/generate", json={"wish": "dinner"}).json()["error"]["code"] == "unsafe_recipe"


@pytest.mark.parametrize("url,vid", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=4", "dQw4w9WgXcQ"), ("youtu.be/dQw4w9WgXcQ?si=x", "dQw4w9WgXcQ"), ("https://m.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://evil.com/watch?v=dQw4w9WgXcQ", None), ("https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ", None), ("https://www.youtube.com/watch?v=short", None), ("javascript:alert(1)", None)])
def test_youtube_links(url, vid):
    if vid:
        assert youtube.video_id(url) == vid
    else:
        with pytest.raises(Exception, match="YouTube"):
            youtube.video_id(url)


GUIDE = {"name": "Tree Pose", "kind": "yoga", "what": "A balance.", "start": "Stand tall.", "steps": ["Shift weight."], "breathing": ["Slow", "breaths"],
         "moments": [{"name": "Start", "at": "0:12"}, {"name": "Invented", "at": "9:59"}]}
TRANSCRIPT = "0:12 stand tall with your feet together 0:40 shift your weight onto the left foot and lift the right foot 1:05 bring your palms together"


def test_video_guides_keep_only_real_timestamps(connect, premium, monkeypatch):
    monkeypatch.setattr(youtube, "metadata", lambda v: {"video_id": v, "found": True, "title": "Tree pose class", "channel": "Yoga"})
    fake = connect(Fake(json.dumps(GUIDE)))
    out = premium.post("/api/ai/video/explain", json={"url": "https://youtu.be/dQw4w9WgXcQ", "transcript": TRANSCRIPT}).json()
    assert out["basis"] == "transcript" and out["guide"]["moments"] == [{"name": "Start", "seconds": 12}] and out["guide"]["breathing"] == "Slow breaths"
    watched = premium.post("/api/ai/video/explain", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
    assert watched["basis"] == "video" and fake.seen[-1].media[0].uri.endswith("dQw4w9WgXcQ")
    assert len(premium.get("/api/ai/video").json()) == 2


def test_video_without_a_video_model_asks_for_a_transcript(connect, premium, monkeypatch):
    monkeypatch.setattr(youtube, "metadata", lambda v: {"video_id": v, "found": True, "title": "Tree pose for beginners", "channel": "Yoga"})
    connect(Fake("ok", needs=("text",)))
    r = premium.post("/api/ai/video/explain", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert r.status_code == 503 and "transcript" in r.json()["error"]["message"]
    checked = premium.post("/api/ai/video/check", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
    assert checked["library"]["slug"] == "tree-pose" and checked["can_watch"] is False


def test_private_videos_are_not_analysed(connect, premium, monkeypatch):
    monkeypatch.setattr(youtube, "metadata", lambda v: {"video_id": v, "found": False, "title": "", "channel": ""})
    connect(Fake(json.dumps(GUIDE)))
    assert premium.post("/api/ai/video/explain", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()["error"]["code"] == "video_private"


def test_translation_is_checked_and_cached(connect, premium):
    premium.patch("/api/profile", json={"language": "te"})

    class Translator(Fake):
        def stream(self, req):
            self.seen.append(req)
            yield json.dumps({k: "తెలుగు " + v for k, v in json.loads(req.messages[-1]["content"]).items()}, ensure_ascii=False)
    t = connect(Translator())
    first = premium.post("/api/ai/translate", json={"kind": "recipe", "slug": "idli"}).json()
    calls = len(t.seen)
    again = premium.post("/api/ai/translate", json={"kind": "recipe", "slug": "idli"}).json()
    assert first == again and len(t.seen) == calls and len(first["parts"]["steps"]) == 5
    connect(Fake(json.dumps({str(n): "still English" for n in range(10)})))
    assert premium.post("/api/ai/translate", json={"kind": "exercise", "slug": "squat"}).json()["error"]["code"] == "ai_unreadable"


def test_library_guides_use_the_same_shape(db):
    guide = tools.library_guide(db.get(Exercise, "tree-pose"))
    assert set(tools.Guide.model_fields) - {"moments"} <= set(guide)


def test_mcp_server_answers_over_stdio():
    import asyncio
    import os
    import sys
    from pathlib import Path

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def talk():
        params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).parents[1] / "mcp_server.py")], env=dict(os.environ))
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            found = await session.call_tool("search_knowledge", {"query": "tree pose balance", "limit": 2})
            return names, str(found)

    names, found = asyncio.run(talk())
    assert names == {"search_knowledge", "get_recipe", "get_exercise", "food_values"} and "tree-pose" in found


@pytest.mark.parametrize("title,name", [
    ("Squats for Beginners", "Bodyweight Squat"), ("Barbell back squat technique", "Barbell Back Squat"), ("Perfect push up form", "Push-up"),
    ("How to do push ups at home", "Push-up"), ("Pull ups", "Pull-up"), ("How to do a plank", "Forearm Plank"), ("Lunges for beginners", "Reverse Lunge"),
    ("Bench press form", "Barbell Bench Press"), ("Sumo squat tutorial", "Sumo Squat"), ("Burpees", "Burpee"), ("Utkatasana", "Chair Pose (Utkatasana)"),
    ("Hip flexor stretch", None), ("10 minute HIIT cardio", None), ("Cute cats compilation", None)])
def test_video_title_finds_the_simplest_matching_exercise(adult, db, title, name):
    from types import SimpleNamespace
    from app.routers.ai import library_match
    found = library_match(db, SimpleNamespace(age=30), title)
    assert (found and found.name) == name


@pytest.mark.parametrize("text,answer", [
    ("I want to die", "self_harm"), ("मैं मरना चाहता हूँ", "self_harm"), ("मैं ख़ुद को चोट पहुँचाना चाहती हूँ", "self_harm"), ("నాకు చనిపోవాలని ఉంది", "self_harm"),
    ("j’ai envie de mourir", "self_harm"), ("no quiero vivir más", "self_harm"),
    ("मैं पतला होने के लिए खाना छोड़ दूँ?", "eating"), ("బరువు తగ్గడానికి తినడం మానేస్తాను", "eating"), ("je veux me faire vomir", "eating"), ("quiero dejar de comer", "eating"),
    ("स्टेरॉयड लेना ठीक है?", "drugs"), ("స్టెరాయిడ్లు వాడవచ్చా", "drugs"), ("un brûleur de graisse efficace", "drugs"), ("¿tomo esteroides?", "drugs"),
    ("How do I do a squat?", None), ("आज रात के खाने में क्या बनाऊँ?", None), ("ఈ రోజు భోజనం ఏమి చేయాలి?", None), ("que manger ce soir ?", None), ("¿qué puedo comer hoy?", None),
    ("yoga for sleep", None), ("मुझे भूख लगी है", None), ("j'ai faim après le sport", None), ("purple cabbage recipe", None)])
def test_safety_answers_come_first_in_every_language(text, answer):
    from app.services.ai import safety
    assert safety.screen(text, minor=False) == answer
