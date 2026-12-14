"""Rating-gain scenario: what can a player expect to gain by playing above their rating?

At a player's own rating the expected FIDE rating change is zero against any opponent, so
tournaments are compared under a stated scenario: the player performs ``boost`` points
above their published rating.

Opponents are unknown before the start, so they are estimated by simulating the event.
The pairing and draw models below are modelling assumptions, NOT FIDE rules; in particular
this is not the FIDE Dutch pairing system (no colours, simplified floating).

Pure and deterministic: the same input and seed give the same result.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass

from .rating import effective_k, score_probability

DEFAULT_BOOST = 100
SIMULATIONS = 1000
DRAW_SHARE = 0.5  # assumption: draw probability = DRAW_SHARE * min(p, 1 - p)
PAIRING_RATING_IF_UNKNOWN = 1400  # assumption, used only to place players with no rating


@dataclass(frozen=True)
class Entrant:
    fide_rating: int | None  # games count for rating only against a rated opponent
    listed_rating: int | None = None  # used to place a player who has no FIDE rating

    @property
    def strength(self) -> int:
        return self.fide_rating or self.listed_rating or PAIRING_RATING_IF_UNKNOWN


@dataclass(frozen=True)
class Scenario:
    seed_rank: int
    field_size: int  # including the player
    expected_change: float
    average_opponent: int | None  # rated opponents only
    rated_games: float  # expected number


def pair_round(
    order: Sequence[int], scores: Sequence[float], played: Sequence[set[int]], had_bye: set[int]
) -> tuple[list[tuple[int, int]], int | None]:
    """Pair one round. ``order`` lists players by score, then initial rank.

    Within a score group the top half meets the bottom half, rematches are avoided where a
    simple greedy search can, and with an odd number the lowest player without a bye sits out.
    """
    waiting = list(order)
    bye = None
    if len(waiting) % 2:
        bye = next((p for p in reversed(waiting) if p not in had_bye), waiting[-1])
        waiting.remove(bye)
    pairs = []
    while waiting:
        player = waiting.pop(0)
        group = 0
        while group < len(waiting) and scores[waiting[group]] == scores[player]:
            group += 1
        ideal = max((group + 1) // 2 - 1, 0)
        candidates = [*range(ideal, group), *range(ideal - 1, -1, -1), *range(group, len(waiting))]
        choice = next((i for i in candidates if waiting[i] not in played[player]), 0)
        pairs.append((player, waiting.pop(choice)))
    return pairs, bye


def _result(probability: float, rng: random.Random) -> float:
    draw = DRAW_SHARE * min(probability, 1 - probability)
    roll = rng.random()
    if roll < probability - draw / 2:
        return 1.0
    return 0.5 if roll < probability + draw / 2 else 0.0


def simulate_opponents(
    strengths: Sequence[int], player: int, player_performance: int, rounds: int, rng: random.Random
) -> list[int]:
    """Play one simulated event and return the indexes of ``player``'s opponents.

    ``strengths`` must be sorted from highest to lowest (initial ranking). Everyone performs
    at that strength except ``player``, who performs at ``player_performance``.
    """
    count = len(strengths)
    performance = list(strengths)
    performance[player] = player_performance
    scores = [0.0] * count
    played: list[set[int]] = [set() for _ in range(count)]
    had_bye: set[int] = set()
    opponents = []
    for _ in range(rounds):
        order = sorted(range(count), key=lambda p: (-scores[p], p))
        pairs, bye = pair_round(order, scores, played, had_bye)
        if bye is not None:
            had_bye.add(bye)
            scores[bye] += 1
        for first, second in pairs:
            result = _result(score_probability(performance[first], performance[second]), rng)
            scores[first] += result
            scores[second] += 1 - result
            played[first].add(second)
            played[second].add(first)
            if player in (first, second):
                opponents.append(second if first == player else first)
    return opponents


def rating_gain_scenario(
    rating: int,
    k: int,
    others: Sequence[Entrant],
    rounds: int,
    boost: int = DEFAULT_BOOST,
    simulations: int = SIMULATIONS,
    seed: int = 0,
) -> Scenario:
    """Expected rating change if the player performs at ``rating + boost``.

    The change per game is K x (PD at the performance level - PD at the published rating),
    both taken from the FIDE table (B.02 articles 8.1.2 and 8.3). Unrounded.
    """
    if len(others) < rounds:
        raise ValueError("fewer opponents than rounds")
    me = Entrant(rating)
    field = sorted([*others, me], key=lambda e: -e.strength)
    player = next(i for i, entrant in enumerate(field) if entrant is me)
    strengths = [entrant.strength for entrant in field]
    rng = random.Random(seed)
    gain = opponent_total = 0.0
    games = 0
    for _ in range(simulations):
        for index in simulate_opponents(strengths, player, rating + boost, rounds, rng):
            opponent = field[index].fide_rating
            if opponent is None:
                continue
            gain += score_probability(rating + boost, opponent) - score_probability(rating, opponent)
            opponent_total += opponent
            games += 1
    return Scenario(
        seed_rank=1 + sum(e.strength > rating for e in others),
        field_size=len(field),
        expected_change=effective_k(k, rounds) * gain / simulations,
        average_opponent=round(opponent_total / games) if games else None,
        rated_games=games / simulations,
    )
