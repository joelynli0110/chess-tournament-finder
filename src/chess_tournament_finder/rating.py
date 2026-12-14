"""Rating change for a rated player, FIDE Rating Regulations effective from 1 March 2024.

Source: FIDE Handbook B.02, https://handbook.fide.com/chapter/B022024
(including the amendment to article 8.3.1 effective from 1 October 2025).
Pure functions. Probabilities are handled in hundredths so that rounding is exact.

Not covered here: initial ratings of unrated players (article 8.2).
"""

from bisect import bisect_left
from collections.abc import Iterable

# Article 8.1.2: highest rating difference of each row, for PD(higher) = .50, .51, ... .99.
# A difference above the last bound gives 1.0.
_UPPER_BOUNDS = (
    3, 10, 17, 25, 32, 39, 46, 53, 61, 68,
    76, 83, 91, 98, 106, 113, 121, 129, 137, 145,
    153, 162, 170, 179, 188, 197, 206, 215, 225, 235,
    245, 256, 267, 278, 290, 302, 315, 328, 344, 357,
    374, 391, 411, 432, 456, 484, 517, 559, 619, 735,
)  # fmt: skip

CAP = 400  # article 8.3.1
CAP_APPLIES_BELOW = 2650  # article 8.3.1


def _pd_hundredths(difference: int) -> int:
    """Article 8.1.2: scoring probability for a player rated ``difference`` above the opponent."""
    higher = 50 + bisect_left(_UPPER_BOUNDS, abs(difference))
    return higher if difference >= 0 else 100 - higher


def counted_difference(rating: int, opponent: int) -> int:
    """Article 8.3.1: differences over 400 count as 400 for players rated below 2650."""
    difference = rating - opponent
    if rating >= CAP_APPLIES_BELOW:
        return difference
    return max(-CAP, min(CAP, difference))


def score_probability(rating: int, opponent: int) -> float:
    """Articles 8.3.1 and 8.3.2 a): PD of the player against one rated opponent."""
    return _pd_hundredths(counted_difference(rating, opponent)) / 100


def effective_k(k: int, games_in_period: int) -> int:
    """Article 8.3.3: if K x n exceeds 700, use the largest whole K with K x n <= 700."""
    if games_in_period > 0 and k * games_in_period > 700:
        return 700 // games_in_period
    return k


def _round_half_away_from_zero(hundredths: int) -> int:
    """Article 8.3.4."""
    magnitude = (abs(hundredths) + 50) // 100
    return magnitude if hundredths >= 0 else -magnitude


def rating_change(
    rating: int, k: int, games: Iterable[tuple[int, float]], games_in_period: int | None = None
) -> int:
    """Rating change (articles 8.3.2 to 8.3.4) for games given as (opponent rating, score).

    Only games against rated opponents belong in ``games`` (article 8.3.1), and unplayed
    games are left out (article 5.1). ``k`` is the player's K as defined in article 8.3.3,
    for example the value published in the rating list. ``games_in_period`` is the number
    of games in the whole rating period and defaults to the number given.
    """
    total = 0  # sum of (score - PD), in hundredths
    count = 0
    for opponent, score in games:
        if score not in (0, 0.5, 1):
            raise ValueError(f"score must be 0, 0.5 or 1, not {score!r}")
        total += round(score * 100) - _pd_hundredths(counted_difference(rating, opponent))
        count += 1
    return _round_half_away_from_zero(total * effective_k(k, games_in_period or count))
