"""Title norm check for one player's set of games (IM, GM, WIM, WGM).

Source: FIDE Title Regulations effective from 1 January 2024 (FIDE Handbook B.01),
https://handbook.fide.com/chapter/B012024. Article numbers refer to that text.
Pure functions: plain data in, plain data out.

Covered: articles 1.4.1 (minimum number of games, base rule), 1.4.3 and 1.4.4 (federations
of opponents), 1.4.5 (titles of opponents), 1.4.6 to 1.4.9 (rating floor, average,
performance, minimum score).

NOT covered (each needs separate handling or a decision first):
- tournament conditions in 1.1 (time control, rounds per day, arbiter, registration);
  the time-control rules were changed by a FIDE Council resolution of November 2026
- the exceptions in 1.4.1 (team championships, World Cup, 8 games in a 9-round event,
  extra points counting as extra games, ignoring games) and 1.4.2 exclusions
- the foreigner exemptions in 1.4.3 a-d, double round-robin counts, 1.5 title application
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, floor

# 1.4.9 (same values as Rating Regulations 8.1.1): dp for p = 0.00 .. 1.00.
_DP = (
    -800, -677, -589, -538, -501, -470, -444, -422, -401, -383,
    -366, -351, -336, -322, -309, -296, -284, -273, -262, -251,
    -240, -230, -220, -211, -202, -193, -184, -175, -166, -158,
    -149, -141, -133, -125, -117, -110, -102, -95, -87, -80,
    -72, -65, -57, -50, -43, -36, -29, -21, -14, -7,
    0, 7, 14, 21, 29, 36, 43, 50, 57, 65,
    72, 80, 87, 95, 102, 110, 117, 125, 133, 141,
    149, 158, 166, 175, 184, 193, 202, 211, 220, 230,
    240, 251, 262, 273, 284, 296, 309, 322, 336, 351,
    366, 383, 401, 422, 444, 470, 501, 538, 589, 677,
    800,
)  # fmt: skip


@dataclass(frozen=True)
class NormTitle:
    name: str
    min_performance: int  # 1.4.8, after rounding
    min_average: int  # 1.4.8 a
    rating_floor: int  # 1.4.6 b
    qualifying_titles: frozenset[str]  # 1.4.5 b-e


NORMS = {
    "GM": NormTitle("GM", 2600, 2380, 2200, frozenset({"GM"})),
    "IM": NormTitle("IM", 2450, 2230, 2050, frozenset({"GM", "IM"})),
    "WGM": NormTitle("WGM", 2400, 2180, 2000, frozenset({"GM", "IM", "WGM"})),
    "WIM": NormTitle("WIM", 2250, 2030, 1850, frozenset({"GM", "IM", "WGM", "WIM"})),
}

# 1.4.5 a: title holders as in 0.3, excluding CM and WCM.
TITLE_HOLDERS = frozenset({"GM", "IM", "FM", "WGM", "WIM", "WFM"})
MIN_GAMES = 9  # 1.4.1, base rule
UNRATED = 1400  # 1.4.6 c
# 1.4.2 a: "FID" players are accepted but do not count as foreign players (1.4.3).
# Not stated in the text: for the 1.4.4 maximums they are treated here as one federation
# of their own (decision of 2026-12-05, to be confirmed if it ever matters).
NOT_FOREIGN = "FID"


@dataclass(frozen=True)
class Opponent:
    rating: int | None  # FIDE standard rating at the start; None if unrated
    titles: frozenset[str]  # every title the player holds, e.g. {"IM", "WGM"}
    federation: str


@dataclass(frozen=True)
class NormCheck:
    title: str
    is_norm: bool
    failures: tuple[str, ...]
    rating_average: int
    performance: int | None  # None when the score is unknown


def percentage(score: float, games: int) -> int:
    """1.4.9: percentages rounded to the nearest whole number, 0.5% rounded up."""
    return floor(score * 100 / games + 0.5)


def dp(score: float, games: int) -> int:
    """1.4.9: rating difference for a fractional score."""
    return _DP[percentage(score, games)]


def rating_average(ratings: Sequence[int | None], floor_rating: int) -> int:
    """1.4.6 and 1.4.7: unrated count as 1400; only the lowest rating is raised to the floor;
    the average is rounded to the nearest whole number, 0.5 upward."""
    values = sorted(UNRATED if rating is None else rating for rating in ratings)
    if values and values[0] < floor_rating:
        values[0] = floor_rating
    return floor(sum(values) / len(values) + 0.5)


def required_counts(games: int) -> dict[str, int]:
    """Minimum and maximum numbers of opponents for single-round events.

    1.4.5 a and b-e are minimums, rounded up; 1.4.4 maximums are rounded down."""
    return {
        "title_holders": ceil(games / 2),
        "qualifying_titles": max(3, ceil(games / 3)),
        "max_own_federation": floor(games * 3 / 5),
        "max_one_federation": floor(games * 2 / 3),
    }


def check_norm(
    title: str,
    federation: str,
    opponents: Sequence[Opponent],
    score: float | None = None,
) -> NormCheck:
    """Check the opponent mix and, if ``score`` is given, the result.

    ``federation`` is the applicant's. ``opponents`` are those of the games that count
    (played over the board). Without a score, the check says whether the mix allows a norm.
    """
    norm = NORMS[title]
    games = len(opponents)
    failures = []
    if games < MIN_GAMES:
        failures.append(f"{games} games, at least {MIN_GAMES} needed (1.4.1)")
    need = required_counts(games)

    holders = sum(1 for o in opponents if o.titles & TITLE_HOLDERS)
    if holders < need["title_holders"]:
        failures.append(f"{holders} title holders, {need['title_holders']} needed (1.4.5 a)")
    qualifying = sum(1 for o in opponents if o.titles & norm.qualifying_titles)
    if qualifying < need["qualifying_titles"]:
        names = "/".join(sorted(norm.qualifying_titles))
        failures.append(f"{qualifying} {names} opponents, {need['qualifying_titles']} needed (1.4.5)")

    feds = [o.federation for o in opponents]
    foreign = {f for f in feds if f not in (federation, NOT_FOREIGN)}
    if len(foreign) < 2:
        failures.append(f"{len(foreign)} other federations, 2 needed (1.4.3)")
    own = feds.count(federation)
    if own > need["max_own_federation"]:
        failures.append(
            f"{own} opponents from own federation, at most {need['max_own_federation']} (1.4.4)"
        )
    top = max((feds.count(f) for f in set(feds)), default=0)
    if top > need["max_one_federation"]:
        failures.append(
            f"{top} opponents from one federation, at most {need['max_one_federation']} (1.4.4)"
        )

    average = rating_average([o.rating for o in opponents], norm.rating_floor) if games else 0
    if average < norm.min_average:
        failures.append(f"rating average {average}, at least {norm.min_average} needed (1.4.8 a)")

    performance = None
    if score is not None and games:
        performance = average + dp(score, games)
        if percentage(score, games) < 35:
            failures.append("score below 35% (1.4.8 b)")
        if performance < norm.min_performance:
            failures.append(
                f"performance {performance}, at least {norm.min_performance} needed (1.4.8)"
            )
    return NormCheck(title, not failures, tuple(failures), average, performance)


def score_needed(title: str, opponents: Sequence[Opponent]) -> float | None:
    """Lowest score (in half points) that meets 1.4.8 against these opponents, or None.

    Only the result conditions; the opponent mix is checked by ``check_norm``."""
    norm = NORMS[title]
    games = len(opponents)
    average = rating_average([o.rating for o in opponents], norm.rating_floor)
    for halves in range(0, 2 * games + 1):
        score = halves / 2
        if percentage(score, games) >= 35 and average + dp(score, games) >= norm.min_performance:
            return score
    return None


# Tournament conditions that are deliberately not checked yet. The time-control rules were
# changed by a FIDE Council resolution of November 2026 and are under review before the
# extraordinary General Assembly of 27 December 2026; implement them once that settles.
UNCHECKED_CONDITIONS = (
    "time control and rounds per day (1.1.3, Council resolution on shorter time controls)",
    "chief arbiter is an IA or FA (1.1.5)",
    "registered with FIDE at least 30 days in advance (1.1.1)",
    "entry eligibility of the event (for example age or gender sections)",
)


@dataclass(frozen=True)
class FieldCheck:
    title: str
    possible: bool
    failures: tuple[str, ...]
    best_average: int
    unchecked: tuple[str, ...] = UNCHECKED_CONDITIONS


def field_allows_norm(
    title: str, federation: str, rounds: int, field: Sequence[Opponent]
) -> FieldCheck:
    """Necessary condition only: could a player from ``federation`` meet the 1.4 opponent
    requirements if paired against the highest-rated players in ``field``?

    A True result does not mean a norm is likely; pairings decide the real opponents.
    Mix and title conditions are checked on that same group, so a field that could meet
    them only with a different group is reported as not possible (a simplification).
    """
    best = sorted(field, key=lambda o: -(o.rating or UNRATED))[:rounds]
    result = check_norm(title, federation, best)
    return FieldCheck(title, result.is_norm, result.failures, result.rating_average)
