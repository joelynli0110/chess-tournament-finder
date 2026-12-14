"""Core pieces added for the agent tools: profile check, explanations, the narrow gain grid."""

from datetime import date, timedelta

import pytest

from chess_tournament_finder.eligibility import RatingLimit
from chess_tournament_finder.explain import explanation
from chess_tournament_finder.precompute import GRID, grid_around, site_record
from chess_tournament_finder.profile import ProfileError, validate_profile
from chess_tournament_finder.web.recommend import recommend


def test_profile_accepts_fide_k_factors_only():
    for k in (40, 20, 10):  # FIDE B.02 8.3.3
        assert validate_profile(1500, k)["k_factor"] == k
    with pytest.raises(ProfileError):
        validate_profile(1500, 30)
    assert validate_profile(2400, 10, "gm", "oth") == {
        "rating": 2400, "k_factor": 10, "federation": "OTH", "titles": {"GM"}}
    with pytest.raises(ProfileError):
        validate_profile(2901, 10)


def test_grid_around_picks_the_bracketing_grid_ratings():
    assert list(grid_around(1850)) == [1840, 1860]
    assert list(grid_around(1860)) == [1860]
    assert list(grid_around(1000)) == [GRID.start]
    assert list(grid_around(2900)) == [GRID[-1]]


def invented_tournament(start: date) -> dict:
    entries = [{"fide_id": None, "name": f"Fictional {i}", "federation": "GER",
                "ratings": {"Rtg": 2150 - 30 * i}} for i in range(16)]
    return {"tnr": 7, "name": "Fictional Spring Open", "start": start.isoformat(),
            "end": start.isoformat(), "rounds": 5, "source": "https://example.test/7",
            "details": {"Location": "Nowhere", "Federation": "Germany ( GER )"},
            "entries": entries}


def test_narrow_grid_ranks_exactly_like_the_full_table():
    today = date(2027, 3, 1)
    t = invented_tournament(today + timedelta(10))
    field = [{"rating": max(e["ratings"].values()), "listed_rating": None, "titles": [],
              "federation": "GER"} for e in t["entries"]]
    player = {"rating": 1873, "k_factor": 20, "federation": "GER", "titles": set()}
    narrow = recommend([site_record(t, field, grid_around(1873))], player, today, 3)[0]
    full = recommend([site_record(t, field)], player, today, 3)[0]
    assert narrow == full and narrow[0]["expected_change"] > 0


def test_explanation_restates_the_computed_numbers():
    row = {"seed": 4, "field_size": 30, "average_opponent": 1912, "expected_change": 6.25,
           "rounds": 7, "k": 20, "national_limit": None}
    assert explanation(row) == (
        "Seed 4 of 30; expected rated opponents average 1912; playing 100 points above your "
        "rating would bring +6.2 over 7 rounds at K 20.")
    unrated = {**row, "average_opponent": None, "national_limit": RatingLimit(1600, None, True)}
    assert "no FIDE-rated opponents" in explanation(unrated)
    assert "national-rating limit" in explanation(unrated)
