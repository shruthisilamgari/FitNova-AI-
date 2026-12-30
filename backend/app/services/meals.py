"""Meal times: defaults and a neutral look at the gaps between them."""
from datetime import time

from ..catalog import SLOTS

DEFAULT_TIMES = {"breakfast": time(8, 0), "morning": time(10, 45), "lunch": time(13, 15), "evening": time(16, 45),
                 "dinner": time(20, 0)}


def analyse_gaps(times: dict[str, time], low: int, high: int) -> list[dict]:
    """Gap between consecutive meals, compared only with the range the member chose."""
    ordered = sorted(times.items(), key=lambda kv: kv[1])
    out = []
    for (a, at_a), (b, at_b) in zip(ordered, ordered[1:]):
        minutes = (at_b.hour * 60 + at_b.minute) - (at_a.hour * 60 + at_a.minute)
        status = "close" if minutes < low else "wide" if minutes > high else "within"
        out.append({"from": a, "to": b, "from_time": at_a.strftime("%H:%M"), "to_time": at_b.strftime("%H:%M"),
                    "minutes": minutes, "status": status})
    return out


def in_usual_order(times: dict[str, time]) -> bool:
    values = [times[s] for s in SLOTS if s in times]
    return values == sorted(values)
