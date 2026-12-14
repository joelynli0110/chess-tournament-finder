"""Turn precomputed site data into one player's ranked list. Pure: plain data in and out."""

from bisect import bisect_left
from datetime import date

from ..continents import continent as continent_of
from ..continents import federation_code, flag
from ..eligibility import rating_limit
from ..norms import NORMS, UNRATED, Opponent, field_allows_norm, score_needed
from ..rating import effective_k

MONTH_CHOICES = (1, 3, 6)
# Norm goals the visitor can choose; norms are checked only for the chosen one.
NORM_CHOICES = tuple(NORMS)
PAGE_SIZE = 20
# "outlook": highest expected gain first. "date": earliest start first.
SORT_CHOICES = ("outlook", "date")


def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    days_in_month = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28,
                     31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]  # fmt: skip
    return date(year, month, min(day.day, days_in_month))


def interpolate(table: list[list], rating: int) -> tuple[float, int | None]:
    """Linear interpolation between grid ratings; clamped at both ends of the grid."""
    ratings = [row[0] for row in table]
    if rating <= ratings[0]:
        return table[0][1], table[0][2]
    if rating >= ratings[-1]:
        return table[-1][1], table[-1][2]
    upper = bisect_left(ratings, rating)
    low, high = table[upper - 1], table[upper]
    share = (rating - low[0]) / (high[0] - low[0])
    gain = low[1] + share * (high[1] - low[1])
    if low[2] is None or high[2] is None:
        return gain, low[2] or high[2]
    return gain, round(low[2] + share * (high[2] - low[2]))


def continents_in(tournaments: list[dict]) -> list[str]:
    """Continents that have at least one tournament, for the filter's options."""
    found = {continent_of(t["federation"]) for t in tournaments} - {None}
    return sorted(found)


def recommend(
    tournaments: list[dict],
    player: dict,
    today: date,
    months: int,
    norm: str | None = None,
    sort: str = "outlook",
    continent: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """Return (recommended rows, hidden rows). Hidden rows state a rating limit in their name
    that the player's FIDE rating does not meet. With a norm goal, only tournaments whose
    field allows that norm (FIDE B.01, 1.4) are kept. The expected gain decides the order.
    ``sort="date"`` orders by start date instead; ``continent`` keeps one FIDE continent.

    ``player`` has rating, k_factor, federation (FIDE code) and titles (set)."""
    until = add_months(today, months)
    rows, hidden = [], []
    for tournament in tournaments:
        start = date.fromisoformat(tournament["start"])
        if not (today <= start <= until) or not tournament["gain"]:
            continue
        if continent and continent_of(tournament["federation"]) != continent:
            continue
        limit = rating_limit(tournament["name"], today.year)
        if limit and not limit.national and not limit.allows(player["rating"]):
            hidden.append({**{key: tournament[key] for key in ("tnr", "name", "start")},
                           "minimum": limit.minimum, "maximum": limit.maximum})
            continue
        # The visitor stays anonymous, so if they have already entered, they are counted
        # once more in the field; with dozens of entrants that barely moves the estimate.
        others = tournament["field"]
        per_k, average = interpolate(tournament["gain"], player["rating"])
        k = effective_k(player["k_factor"], tournament["rounds"])
        strength = lambda p: p["rating"] or p["listed_rating"] or UNRATED
        opponents = [Opponent(p["rating"], frozenset(p["titles"]), p["federation"]) for p in others]
        field_check = field_allows_norm(
            norm, player["federation"], tournament["rounds"], opponents) if norm else None
        if field_check and not field_check.possible:
            continue
        # FIDE B.01 1.4.8: least score that makes a norm against the strongest entrants,
        # the same group field_allows_norm checks. Real pairings decide the opponents.
        best = sorted(opponents, key=lambda o: -(o.rating or UNRATED))[: tournament["rounds"]]
        norm_score = score_needed(norm, best) if norm else None
        rows.append(
            {
                **{key: tournament[key] for key in
                   ("tnr", "name", "start", "end", "rounds", "location", "federation", "source")},
                "expected_change": round(k * per_k, 1),
                "k": k,
                "average_opponent": average,
                "seed": 1 + sum(1 for p in others if strength(p) > player["rating"]),
                "field_size": len(others) + 1,
                "country": federation_code(tournament["federation"]),
                "country_name": tournament["federation"].split("(")[0].strip(),
                "flag": flag(tournament["federation"]),
                "norm_score": norm_score,
                "norm_average": field_check.best_average if field_check else None,
                "national_limit": limit if limit and limit.national else None,
            }
        )
    if sort == "date":
        rows.sort(key=lambda row: (row["start"], -row["expected_change"]))
    else:
        rows.sort(key=lambda row: (-row["expected_change"], row["start"]))
    hidden.sort(key=lambda row: row["start"])
    return rows, hidden
