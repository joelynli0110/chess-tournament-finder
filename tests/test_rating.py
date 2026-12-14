import pytest

from chess_tournament_finder.rating import effective_k, rating_change, score_probability


# Article 8.1.2: both ends of several rows of the table.
@pytest.mark.parametrize(
    ("difference", "expected"),
    [
        (0, 0.50), (3, 0.50), (4, 0.51), (10, 0.51), (11, 0.52), (91, 0.62), (92, 0.63),
        (197, 0.75), (198, 0.76), (200, 0.76), (344, 0.88), (345, 0.89), (391, 0.91),
        (392, 0.92), (400, 0.92),
    ],
)  # fmt: skip
def test_probability_table(difference, expected):
    assert score_probability(2000, 2000 - difference) == expected
    assert score_probability(2000, 2000 + difference) == pytest.approx(1 - expected)


# Article 8.1.2, rows above 400, reachable only without the cap.
@pytest.mark.parametrize(
    ("difference", "expected"), [(411, 0.92), (412, 0.93), (620, 0.99), (735, 0.99), (736, 1.0)]
)
def test_probability_table_above_the_cap(difference, expected):
    assert score_probability(2700, 2700 - difference) == expected


# Article 8.3.1.
def test_difference_is_capped_below_2650():
    assert score_probability(2649, 1800) == 0.92
    assert score_probability(1500, 2400) == pytest.approx(0.08)


def test_difference_is_not_capped_from_2650():
    assert score_probability(2650, 1800) == 1.0


# Article 8.3.2.
def test_changes_add_up_over_games():
    # (1 - .50) + (0.5 - .24) + (0 - .76) = 0.00
    assert rating_change(2000, 20, [(2000, 1), (2200, 0.5), (1800, 0)]) == 0
    assert rating_change(2000, 20, [(2000, 1)]) == 10


def test_invalid_score_is_rejected():
    with pytest.raises(ValueError):
        rating_change(2000, 20, [(2000, 2)])


# Article 8.3.3.
def test_k_is_reduced_when_k_times_games_exceeds_700():
    assert effective_k(40, 17) == 40  # 680
    assert effective_k(40, 18) == 38  # 38 x 18 = 684
    assert effective_k(20, 35) == 20  # exactly 700
    assert rating_change(2000, 40, [(2000, 1)], games_in_period=18) == 19


# Article 8.3.4.
def test_half_is_rounded_away_from_zero():
    # (1 - .50) x 25 = 12.5 either way
    assert rating_change(2000, 25, [(2000, 1)]) == 13
    assert rating_change(2000, 25, [(2000, 0)]) == -13


def test_no_games_no_change():
    assert rating_change(2000, 20, []) == 0
