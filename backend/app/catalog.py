"""The fixed choices used across the app: one source for validation, the planner and the interface."""

AGE_GROUPS = {"kids": "Kids", "teens": "Teens", "adults": "Adults", "seniors": "Seniors"}
LANGUAGES = {"en": "English", "hi": "हिन्दी", "te": "తెలుగు", "fr": "Français", "es": "Español"}
PLACES = {"gym": "Gym", "home": "Home", "outdoor": "Outdoor"}
HOME_STYLES = {"yoga": "Yoga", "meditation": "Meditation", "strength": "Strength exercises", "flexibility": "Flexibility",
               "mobility": "Mobility", "dance": "Dance", "cardio": "Home cardio"}
GOALS_ADULT = {"strength": "Improve strength", "stamina": "Improve stamina", "flexibility": "Improve flexibility",
               "mobility": "Improve mobility", "performance": "Improve sports performance",
               "habits": "Build consistent fitness habits", "wellness": "Improve general wellness",
               "stress": "Manage stress", "weight": "Weight management"}
GOALS_YOUNG = {"fun": "Have fun moving", "skills": "Learn new skills", "sport": "Get better at my sport",
               "energy": "Feel more energetic", "sleep": "Sleep well", "calm": "Feel calm and focused",
               "food": "Enjoy balanced food"}
LEVELS = {"beginner": "Beginner", "intermediate": "Intermediate", "experienced": "Experienced"}
INTENSITIES = {"gentle": "Gentle", "moderate": "Moderate", "lively": "Lively"}
EQUIPMENT = {"mat": "Mat", "chair": "Sturdy chair", "resistance band": "Resistance band", "dumbbells": "Dumbbells",
             "step": "Step or stair", "skipping rope": "Skipping rope", "bicycle": "Bicycle", "bench": "Bench",
             "barbell": "Barbell and rack", "machines": "Gym machines", "pull-up bar": "Pull-up bar"}
ACTIVITIES = {"yoga": "Yoga", "meditation": "Meditation", "strength": "Strength training", "flexibility": "Flexibility",
              "mobility": "Mobility", "walking": "Walking", "running": "Running", "cycling": "Cycling", "dance": "Dance",
              "sports": "Sports"}
DIETS = {"vegetarian": "Vegetarian", "non-vegetarian": "Non-vegetarian", "vegan": "Vegan"}
ALLERGENS = {"milk": "Milk", "gluten": "Gluten", "nuts": "Tree nuts", "peanut": "Peanut", "soy": "Soy", "egg": "Egg",
             "fish": "Fish", "sesame": "Sesame", "mustard": "Mustard", "celery": "Celery"}
INTOLERANCES = {"lactose": "Lactose", "gluten": "Gluten"}
CUISINES = {"South Indian": "South Indian", "North Indian": "North Indian", "East Indian": "East Indian",
            "West Indian": "West Indian", "International": "International"}
BUDGETS = {"low": "Low", "medium": "Medium", "high": "High"}
SEASONS = {"summer": "Summer", "monsoon": "Monsoon", "winter": "Winter"}
SLOTS = {"breakfast": "Breakfast", "morning": "Mid-morning snack", "lunch": "Lunch", "evening": "Evening snack",
         "dinner": "Dinner"}
CATEGORIES = {"breakfast": "Breakfast", "lunch": "Lunch", "dinner": "Dinner", "tiffin": "Tiffin and snacks",
              "drinks": "Juices and drinks", "smoothies": "Smoothies", "desserts": "Desserts",
              "salads": "Salads and bowls", "soups": "Soups", "quick": "Quick recipes"}
BOOKS = {
    "veg": {"title": "Vegetarian Delights", "area": "move",
            "summary": "A colourful collection of vegetarian meals, breakfasts, tiffins, snacks, juices and desserts."},
    "protein": {"title": "Protein & Non-Veg Kitchen", "area": "nutrition",
                "summary": "Balanced egg, chicken and fish recipes with plenty of vegetables and grains."},
    "plant": {"title": "Pure Plant Power", "area": "ai",
              "summary": "Fully plant-based meals, drinks and treats with creative alternatives."},
}
SPORTS = {"badminton": "Badminton", "swimming": "Swimming", "cricket": "Cricket", "basketball": "Basketball",
          "football": "Football", "volleyball": "Volleyball", "tennis": "Tennis", "table-tennis": "Table tennis",
          "cycling": "Cycling", "running": "Running", "walking": "Walking", "dancing": "Dancing", "hiking": "Hiking",
          "skating": "Skating", "yoga": "Yoga"}
MOODS = {"great": "Great", "good": "Good", "okay": "Okay", "low": "A bit low", "stressed": "Stressed"}
KINDS = {"strength": "Strength", "cardio": "Cardio", "yoga": "Yoga", "flexibility": "Flexibility", "mobility": "Mobility",
         "dance": "Dance", "breathing": "Breathing", "meditation": "Meditation"}
# The Workout Library's categories. Each one is also a folder in frontend/videos.
AREAS = {"chest": "Chest", "back": "Back##body", "shoulders": "Shoulders", "biceps": "Biceps", "triceps": "Triceps", "legs": "Legs",
         "glutes": "Glutes", "abs": "Abs and Core", "full-body": "Full Body", "cardio": "Cardio", "yoga": "Yoga",
         "stretching": "Stretching", "calm": "Breathing and Calm"}
MUSCLES = {"chest": "Chest", "upper back": "Upper back", "back muscles": "Back muscles", "shoulders": "Shoulders", "biceps": "Biceps",
           "triceps": "Triceps", "forearms": "Forearms", "core": "Core", "obliques": "Obliques", "glutes": "Glutes", "thighs": "Thighs",
           "inner thighs": "Inner thighs", "hamstrings": "Hamstrings", "calves": "Calves", "hips": "Hips", "neck": "Neck", "spine": "Spine"}


def goals_for(age: int) -> dict[str, str]:
    return GOALS_ADULT if age >= 18 else GOALS_YOUNG


def public_catalogue() -> dict:
    names = ("AGE_GROUPS LANGUAGES PLACES HOME_STYLES GOALS_ADULT GOALS_YOUNG LEVELS INTENSITIES EQUIPMENT ACTIVITIES DIETS "
             "ALLERGENS INTOLERANCES CUISINES BUDGETS SEASONS SLOTS CATEGORIES BOOKS SPORTS MOODS KINDS AREAS MUSCLES").split()
    return {n.lower(): globals()[n] for n in names}
