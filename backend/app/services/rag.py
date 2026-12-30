"""Lexical retrieval: plain word matching ranked with BM25. There are no embeddings and no vector database.

Sources are the recipe library, the exercise library and the help articles. A small dictionary maps common Hindi,
Telugu, French and Spanish words to the English words used in the library.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Exercise, Recipe
from . import words

WORD = re.compile(r"[^\W_]+(?:[\u0900-\u0D7F]+)*", re.UNICODE)
STOP = set("""a an and are as at be but by can could did do does for from get give had has have how i if in into is it its just
make me my need of on or our please should so tell than that the their them then there these they this to use want was we
what when where which who why will with would you your am about any some explain help show like without instead another
le la les un une des du de et est en pour avec je que qui comment quoi el los las una del es y para con como que mi puedo
kya kaise hai ka ki ke ko mein se""".split())
# K1 limits how much repeating a word helps. B controls how much long documents are discounted.
K1, B = 1.4, 0.6

LEXICON = {
    "rice": "चावल अन्नं బియ్యం అన్నం riz arroz", "breakfast": "नाश्ता नाश्ते అల్పాహారం టిఫిన్ déjeuner desayuno",
    "lunch": "भोजन మధ్యాహ్నం almuerzo", "dinner": "रात डिनर రాత్రి dîner cena", "water": "पानी నీరు నీళ్లు eau agua",
    "yoga": "योग योगा యోగా యోగ", "breathing": "सांस साँस श्वास श्वसन శ్వాస respiration respirer respiración respirar",
    "meditation": "ध्यान ధ్యానం méditation meditación", "vegetable": "सब्ज़ी सब्जी सब्जियां కూరగాయలు légume légumes verdura verduras",
    "vegetarian": "शाकाहारी శాకాహార శాకాహారం végétarien végétarienne vegetariano vegetariana", "chicken": "चिकन मुर्गा చికెన్ కోడి poulet pollo",
    "fish": "मछली చేప చేపలు poisson pescado", "egg": "अंडा अंडे గుడ్డు గుడ్లు oeuf œuf œufs huevo huevos", "milk": "दूध పాలు lait leche",
    "protein": "प्रोटीन ప్రోటీన్ protéine protéines proteína proteínas", "squat": "स्क्वाट స్క్వాట్ sentadilla sentadillas",
    "exercise": "व्यायाम कसरत వ్యాయామం exercice exercices ejercicio ejercicios", "workout": "वर्कआउट వర్కౌట్ entraînement séance entrenamiento",
    "pose": "आसन मुद्रा ఆసనం భంగిమ posture postura", "replace": "बदल बदले స్థానంలో బదులు మార్చు remplacer reemplazar sustituir",
    "missed": "छूट छूटा మిస్ తప్పిపోయింది manqué perdí perdido", "weight": "वजन वज़न బరువు poids peso",
    "sleep": "नींद నిద్ర sommeil dormir sueño", "stress": "तनाव ఒత్తిడి estrés", "allergy": "एलर्जी అలర్జీ allergie alergia",
    "summer": "गर्मी गर्मियों వేసవి été verano", "winter": "सर्दी सर्दियों శీతాకాలం hiver invierno", "monsoon": "बारिश बरसात వర్షాకాలం mousson monzón",
    "soup": "सूप సూప్ soupe sopa", "juice": "जूस रस రసం జ్యూస్ jus zumo jugo", "salad": "सलाद సలాడ్ salade ensalada",
    "progress": "प्रगति పురోగతి progrès progreso", "graph": "ग्राफ గ్రాఫ్ graphique gráfico", "tracker": "ट्रैकर ట్రాకర్ suivi registro",
    "recipe": "रेसिपी विधि వంటకం వంటకాలు recette recettes receta recetas", "challenge": "चुनौती సవాలు défi desafío reto",
    "walk": "चलना टहलना నడక marche marcher caminar", "run": "दौड़ना दौड़ పరుగు courir correr", "back": "पीठ कमर వీపు నడుము dos espalda",
    "knee": "घुटना घुटने మోకాలు genou rodilla", "millet": "बाजरा मिलेट చిరుధాన్యాలు రాగి mijo", "lentil": "दाल పప్పు lentilles lentejas",
    "ingredient": "सामग्री పదార్థాలు పదార్థం ingrédient ingrédients ingrediente ingredientes", "reminder": "रिमाइंडर रिमाइन्डर రిమైండర్ rappel recordatorio",
    "warm": "वार्मअप వార్మప్ échauffement calentamiento", "dosa": "दोसा डोसा దోస దోశ", "idli": "इडली ఇడ్లీ", "paneer": "पनीर పనీర్",
}
SYNONYMS = {word: english for english, words in LEXICON.items() for word in words.split()}
SYNONYMS.update({"curd": "yogurt", "dahi": "yogurt", "roti": "atta", "aubergine": "brinjal", "eggplant": "brinjal", "press": "push",
                 "pushup": "push", "workouts": "workout", "video": "youtube", "situps": "core", "abs": "core", "chapati": "atta",
                 "garbanzo": "chickpea", "chana": "chickpea", "veg": "vegetarian", "kitchen": "ingredient", "cook": "recipe"})


def stem(word: str) -> str:
    if len(word) > 4 and word.isascii():
        for end in ("ies", "ing", "es", "s"):
            if word.endswith(end) and not word.endswith("ss"):
                return word[: -len(end)] + ("y" if end == "ies" else "")
    return word


def tokens(text: str) -> list[str]:
    out = []
    for raw in WORD.findall(text.lower()):
        if raw in STOP or (len(raw) < 2 and not raw.isdigit()):
            continue
        out.append(stem(raw))
        if raw in SYNONYMS:
            out.append(stem(SYNONYMS[raw]))
    return out


@dataclass
class Doc:
    kind: str  # recipe | exercise | wellbeing | app
    ref: str
    title: str
    text: str
    link: str
    keywords: str = ""
    allergens: list[str] = field(default_factory=list)
    diet_class: str = ""
    min_age: int = 0
    # What to quote when no AI model is connected: a heading (or none) and its lines. Each line has a translation.
    parts: list[tuple[str, list[str]]] = field(default_factory=list)


class LexicalIndex:
    def __init__(self, docs: list[Doc]):
        self.docs = docs
        self.counts = []
        self.lengths = []
        df: Counter = Counter()
        for d in docs:
            # A match in the title counts four times, and one in the keywords twice.
            counts = Counter(tokens(d.title) * 4 + tokens(d.keywords) * 2 + tokens(d.text))
            self.counts.append(counts)
            self.lengths.append(sum(counts.values()))
            df.update(counts.keys())
        self.average = sum(self.lengths) / max(1, len(docs))
        self.idf = {t: math.log(1 + (len(docs) - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def search(self, query: str, limit: int = 5, keep=lambda d: True) -> list[tuple[Doc, float]]:
        asked = set(tokens(query))
        ranked = []
        for doc, counts, length in zip(self.docs, self.counts, self.lengths):
            score = sum(self.idf[w] * counts[w] * (K1 + 1) / (counts[w] + K1 * (1 - B + B * length / self.average))
                        for w in asked if w in counts)
            if score > 0 and keep(doc):
                ranked.append((doc, round(score, 3)))
        ranked.sort(key=lambda x: -x[1])
        return ranked[:limit]


def recipe_doc(r: Recipe) -> Doc:
    text = (f"{r.summary} Cuisine: {r.cuisine}. Meals: {', '.join(r.categories)}. Diet: {r.diet_class}. "
            f"Takes {r.prep_minutes + r.cook_minutes} minutes for {r.servings}. Contains allergens: {', '.join(r.allergens) or 'none listed'}. "
            f"Ingredients: {', '.join(f'{i.amount} {i.label}' for i in r.ingredients)}. "
            f"Method: {' '.join(r.steps)} Swaps: {' '.join(r.swaps)} {r.serving_note}")
    diet = {"vegan": "vegan vegetarian plant", "veg": "vegetarian"}.get(r.diet_class, "non-vegetarian")
    return Doc("recipe", r.slug, r.title, text, f"/app/recipes/{r.slug}", f"{' '.join(r.categories)} {diet} {' '.join(r.seasons)}",
               r.allergens, r.diet_class, parts=[("", [r.summary]), ("Ingredients", [i.label for i in r.ingredients])])


def exercise_doc(e: Exercise) -> Doc:
    text = (f"{e.summary} Start: {e.start} Steps: {' '.join(e.steps)} Breathing: {e.inhale} {e.exhale} "
            f"Cues: {' '.join(e.cues)} Common mistakes: {' '.join(e.mistakes)} Benefits: {' '.join(e.benefits)} Easier: {e.easier} Harder: {e.harder} Safety: {e.safety}")
    return Doc("exercise", e.slug, e.name, text, f"/app/workouts/{e.slug}",
               f"{e.kind} {' '.join(e.areas)} {' '.join(e.muscles)} {' '.join(e.places)} {in_other_languages(e.name)}", min_age=e.min_age,
               parts=[("", [e.summary]), ("Starting position", [e.start]), ("Step by step", e.steps), ("Breathe in", [e.inhale]),
                      ("Breathe out", [e.exhale]), ("Stay safe.", [e.safety])])


def in_other_languages(title: str) -> str:
    return " ".join(words.say(title, language) for language in words.OTHERS if title in words.table(language))


_index: LexicalIndex | None = None


def get_index(db: Session, refresh: bool = False) -> LexicalIndex:
    """Built once per process from the shared library. Members' own recipes are never put in it."""
    global _index
    if _index is None or refresh:
        from ..seed.loader import parse_knowledge
        docs = [recipe_doc(r) for r in db.scalars(select(Recipe).where(Recipe.owner_id.is_(None)))]
        docs += [exercise_doc(e) for e in db.scalars(select(Exercise))]
        docs += [Doc(k["kind"], k["title"], k["title"], k["text"], k["link"], f"{k['keywords']} {in_other_languages(k['title'])}",
                     parts=[("", [k["text"]])]) for k in parse_knowledge()]
        _index = LexicalIndex(docs)
    return _index
