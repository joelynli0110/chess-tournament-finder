"""Entry restrictions read from tournament section names. Pure functions.

Organisers often state a rating limit in the section name ("A-Open (Elo ab 1900)",
"B-Turnier unter 2100 FIDE-Elo"). These are heuristics on free text, not rules: the binding
limits are in each tournament's regulations, which we do not parse yet.
"""

import re
from dataclasses import dataclass

RATING = r"([12]\d{3})"
NATIONAL = re.compile(r"\b(dwz|twz|elo\s*national|national)\b", re.IGNORECASE)
RATING_WORD = re.compile(r"\b(elo|fide|dwz|twz|rating|wertung)\b", re.IGNORECASE)

# (pattern, kind, adjustment): "unter 2100" and "U2100" mean below 2100, so the maximum is 2099.
PATTERNS = [
    # Also French jusqu'à, Italian fino a, Spanish hasta, Dutch tot, Czech and Polish do.
    (re.compile(r"\b(?:max\.?|bis|up\s+to|jusqu.?\s*[àa]|fino\s+a|hasta|tot|do|≤)\s*" + RATING,
                re.IGNORECASE), "max", 0),
    (re.compile(RATING + r"\s*max\b", re.IGNORECASE), "max", 0),
    # Also French sous, Italian sotto, Spanish menos de.
    (re.compile(r"(?:\bunter|\bunder|\bsous|\bsotto|\bmenos\s+de|<|\bu)\s*" + RATING + r"\b",
                re.IGNORECASE), "max", -1),
    # Also French dès / à partir de, Dutch vanaf, Spanish desde, Italian oltre, Czech and Polish od.
    (re.compile(r"\b(?:min\.?|ab|from|over|d[èe]s|partir\s+de|vanaf|desde|oltre|od|≥|>=)\s*"
                + RATING, re.IGNORECASE), "min", 0),
    (re.compile(RATING + r"\s*\+", re.IGNORECASE), "min", 0),
    (re.compile(r"\b" + RATING + r"\s*[-–]\s*" + RATING + r"\b"), "range", 0),
]
AGE_OR_GENDER = re.compile(
    r"\b(senior\w*|over\s*\d\d|\d\d\s*\+|ü\s*\d\d|jeugd\w*|jugend\w*|junior\w*|youth|"
    r"u\s*\d\d|kinder\w*|frauen\w*|damen|women|ladies|weltfrauentag)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RatingLimit:
    minimum: int | None
    maximum: int | None
    national: bool  # the name refers to a national rating such as DWZ

    def allows(self, rating: int) -> bool:
        return (self.minimum is None or rating >= self.minimum) and (
            self.maximum is None or rating <= self.maximum
        )


def _looks_like_a_year(value: int, name: str, year: int) -> bool:
    return abs(value - year) <= 2 and not RATING_WORD.search(name)


def rating_limit(name: str, year: int) -> RatingLimit | None:
    """The rating limit stated in a section name, if any. ``year`` helps to skip years."""
    minimum = maximum = None
    for pattern, kind, adjust in PATTERNS:
        for match in pattern.finditer(name):
            values = [int(group) for group in match.groups()]
            if any(_looks_like_a_year(v, name, year) for v in values):
                continue
            if kind == "range":
                low, high = values
                if not RATING_WORD.search(name) or low >= high:
                    continue
                minimum, maximum = low, high
            elif kind == "max":
                maximum = values[0] + adjust
            else:
                minimum = values[0]
    if minimum is None and maximum is None:
        return None
    return RatingLimit(minimum, maximum, bool(NATIONAL.search(name)))


def age_or_gender_hint(name: str) -> bool:
    """True if the name suggests an age or gender section (seniors, youth, women)."""
    return bool(AGE_OR_GENDER.search(name))
