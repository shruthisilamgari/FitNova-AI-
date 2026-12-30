from datetime import date

GROUPS = [("kids", 10, 12), ("teens", 13, 19), ("adults", 20, 59), ("seniors", 60, 120)]
MIN_AGE, ADULT_AGE = 10, 18


def age_on(born: date, today: date) -> int:
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def group_for(age: int) -> str | None:
    return next((g for g, low, high in GROUPS if low <= age <= high), None)
