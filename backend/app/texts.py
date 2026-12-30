"""The few sentences the server writes itself, for notifications shown while the app is closed."""
SLOT_NAMES = {
    "en": {"breakfast": "Breakfast", "morning": "Mid-morning snack", "lunch": "Lunch", "evening": "Evening snack", "dinner": "Dinner"},
    "hi": {"breakfast": "नाश्ता", "morning": "सुबह का स्नैक", "lunch": "दोपहर का भोजन", "evening": "शाम का स्नैक", "dinner": "रात का भोजन"},
    "te": {"breakfast": "అల్పాహారం", "morning": "ఉదయం స్నాక్", "lunch": "మధ్యాహ్న భోజనం", "evening": "సాయంత్రం స్నాక్", "dinner": "రాత్రి భోజనం"},
    "fr": {"breakfast": "Petit-déjeuner", "morning": "Collation du matin", "lunch": "Déjeuner", "evening": "Goûter", "dinner": "Dîner"},
    "es": {"breakfast": "Desayuno", "morning": "Tentempié de media mañana", "lunch": "Almuerzo", "evening": "Merienda", "dinner": "Cena"},
}
BODY = {"en": "It's the time you chose for this meal.", "hi": "यह इस भोजन के लिए आपका चुना हुआ समय है।",
        "te": "ఈ భోజనానికి మీరు ఎంచుకున్న సమయం ఇది.", "fr": "C'est l'heure que vous avez choisie pour ce repas.",
        "es": "Es la hora que elegiste para esta comida."}


def meal_reminder(slot: str, language: str) -> tuple[str, str]:
    lang = language if language in SLOT_NAMES else "en"
    return SLOT_NAMES[lang][slot], BODY[lang]
