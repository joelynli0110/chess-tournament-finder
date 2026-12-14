import random

import pytest

from chess_tournament_finder.rank import rank
from chess_tournament_finder.scenario import (
    Entrant,
    pair_round,
    rating_gain_scenario,
    simulate_opponents,
)

FIELD = [Entrant(rating) for rating in range(2300, 1500, -50)]


def test_first_round_pairs_top_half_with_bottom_half():
    pairs, bye = pair_round(range(8), [0.0] * 8, [set() for _ in range(8)], set())
    assert pairs == [(0, 4), (1, 5), (2, 6), (3, 7)]
    assert bye is None


def test_odd_field_gives_the_lowest_player_without_a_bye_the_bye():
    _, bye = pair_round(range(5), [0.0] * 5, [set() for _ in range(5)], {4})
    assert bye == 3


def test_rematches_are_avoided():
    played = [{2}, set(), {0}, set()]
    pairs, _ = pair_round(range(4), [0.0] * 4, played, set())
    assert (0, 2) not in pairs


def test_simulated_player_meets_different_opponents():
    strengths = [entrant.strength for entrant in FIELD]
    opponents = simulate_opponents(strengths, 8, 1900, 5, random.Random(1))
    assert len(set(opponents)) == 5
    assert 8 not in opponents


def test_no_boost_means_no_expected_change():
    assert rating_gain_scenario(1900, 20, FIELD, 5, boost=0, simulations=50).expected_change == 0


def test_boost_gives_a_gain_and_results_are_repeatable():
    first = rating_gain_scenario(1900, 20, FIELD, 5, simulations=200)
    assert first.expected_change > 0
    assert first == rating_gain_scenario(1900, 20, FIELD, 5, simulations=200)
    assert (first.seed_rank, first.field_size) == (9, 17)


def test_unrated_opponents_do_not_count():
    result = rating_gain_scenario(1900, 20, [Entrant(None, 1800)] * 6, 3, simulations=20)
    assert (result.expected_change, result.rated_games, result.average_opponent) == (0, 0, None)


def test_too_few_entrants():
    with pytest.raises(ValueError):
        rating_gain_scenario(1900, 20, FIELD[:2], 5)
    small = {"rounds": 5, "entries": [], "name": "x"}
    ranked, unranked = rank([small], {}, 1900, 20)
    assert ranked == [] and unranked[0][1] == "only 0 entrants for 5 rounds"
