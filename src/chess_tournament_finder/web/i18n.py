"""User-facing strings live in locales/<language>.json, never inline in code or templates."""

import json
from functools import cache
from pathlib import Path

LOCALES = Path(__file__).parent / "locales"
DEFAULT_LANGUAGE = "en"
LANGUAGES = ("en", "de", "fr", "zh")


def pick_language(chosen: str | None, accept_language: str = "") -> str:
    """An explicit choice (``lang`` in the URL or form) wins; otherwise the browser's
    preferred language if we have it; otherwise English."""
    if chosen in LANGUAGES:
        return chosen
    for part in accept_language.split(","):
        code = part.split(";")[0].strip().lower().split("-")[0]
        if code in LANGUAGES:
            return code
    return DEFAULT_LANGUAGE


@cache
def strings(language: str = DEFAULT_LANGUAGE) -> dict[str, str]:
    return json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))


def translate(key: str, language: str = DEFAULT_LANGUAGE, **values) -> str:
    return strings(language)[key].format(**values)


def date_range(start: str, end: str, current_year: int, language: str = DEFAULT_LANGUAGE) -> str:
    """A compact range such as "19–24 Dec" from ISO dates; the year is added when the range
    leaves the current year or crosses into the next one."""
    from datetime import date

    first, last = date.fromisoformat(start), date.fromisoformat(end)
    month = lambda d: translate(f"date.month_{d.month}", language)  # noqa: E731
    if first.year != last.year:
        return translate("date.range_years", language, d1=first.day, m1=month(first), y1=first.year,
                         d2=last.day, m2=month(last), y2=last.year)
    if (first.month, first.year) == (last.month, last.year):
        text = translate("date.range_month", language, d1=first.day, d2=last.day, m=month(first))
        if first == last:
            text = translate("date.day", language, d=first.day, m=month(first))
    else:
        text = translate("date.range", language, d1=first.day, m1=month(first), d2=last.day, m2=month(last))
    if last.year != current_year:
        text = translate("date.with_year", language, text=text, year=last.year)
    return text


def points(score: float) -> str:
    """Chess score with a half: 6.5 -> '6½', 0.5 -> '½', 7.0 -> '7'."""
    whole, half = int(score), score % 1 >= 0.5
    if half:
        return f"{whole}½" if whole else "½"
    return str(whole)


def signed(change: float) -> str:
    """Whole rating points with a sign: 12.4 -> '+12', -3 -> '−3', 0.2 -> '±0'."""
    value = round(change)
    if value == 0:
        return "±0"
    return f"+{value}" if value > 0 else f"−{-value}"
