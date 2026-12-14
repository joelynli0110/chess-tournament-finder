import pytest

from chess_tournament_finder.norms import (
    Opponent,
    check_norm,
    dp,
    percentage,
    rating_average,
    required_counts,
    score_needed,
)


def opp(rating, title="", fed="AUT"):
    return Opponent(rating, frozenset({title} - {""}), fed)


# A 9-game IM-norm field: 3 IMs, 2 FMs, 4 untitled; GER applicant; AUT, NED, SUI and GER.
def field(ratings=(2300,) * 9):
    titles = ["IM", "IM", "IM", "FM", "FM", "", "", "", ""]
    feds = ["AUT", "AUT", "NED", "NED", "SUI", "GER", "GER", "GER", "SUI"]
    return [opp(r, t, f) for r, t, f in zip(ratings, titles, feds)]


# 1.4.9 rounding: nearest whole percent, 0.5% up.
def test_percentage_rounding():
    assert percentage(6.5, 9) == 72  # 72.2
    assert percentage(1, 8) == 13  # 12.5 rounds up
    assert dp(4.5, 9) == 0 and dp(9, 9) == 800 and dp(0, 9) == -800


# 1.4.6 and 1.4.7
def test_only_the_lowest_opponent_is_raised_to_the_floor():
    assert rating_average([2000, 2000, 2300], 2050) == 2117  # (2050+2000+2300)/3 = 2116.67
    assert rating_average([None, 2400], 2050) == 2225  # unrated = 1400, raised to 2050


def test_average_rounds_half_up():
    assert rating_average([2230, 2231], 2050) == 2231


# Annex, 9 rounds: TH 5, MO 3, max one fed 6, max own fed 5.
def test_required_counts_match_the_annex():
    assert required_counts(9) == {
        "title_holders": 5, "qualifying_titles": 3, "max_own_federation": 5, "max_one_federation": 6
    }  # fmt: skip
    # Annex, 11 rounds: TH 6, MO 4, max one fed 7, max own fed 6.
    assert required_counts(11) == {
        "title_holders": 6, "qualifying_titles": 4, "max_own_federation": 6, "max_one_federation": 7
    }  # fmt: skip


# Annex, 9 rounds, IM column: 7 points needs Ra 2230-2283, 6.5 needs 2284-2324,
# 4.5 needs 2450-2492, 3.5 needs at least 2530.
@pytest.mark.parametrize(
    ("average", "needed"),
    [(2230, 7), (2283, 7), (2284, 6.5), (2324, 6.5), (2450, 4.5), (2492, 4.5), (2530, 3.5)],
)
def test_score_needed_matches_the_annex(average, needed):
    assert score_needed("IM", [opp(average)] * 9) == needed


def test_below_minimum_average_has_no_im_norm():
    result = check_norm("IM", "GER", field((2229,) * 9), score=9)
    assert not result.is_norm
    assert any("1.4.8 a" in failure for failure in result.failures)


def test_valid_im_norm():
    result = check_norm("IM", "GER", field(), score=6.5)
    assert result.is_norm, result.failures
    assert (result.rating_average, result.performance) == (2300, 2466)


def test_too_low_score():
    assert not check_norm("IM", "GER", field(), score=5.5).is_norm


def test_mix_failures():
    failures = check_norm("IM", "GER", [opp(2400, "FM", "GER")] * 9).failures
    assert len(failures) == 4  # IMs, other federations, own federation, one federation
    assert not check_norm("IM", "GER", field()[:8]).is_norm  # 8 games


def test_fid_players_are_not_foreign():
    opponents = [opp(2300, o.titles and next(iter(o.titles)) or "", "FID") for o in field()[:4]]
    opponents += field()[4:]  # SUI, GER x3, SUI
    assert any("1.4.3" in f for f in check_norm("IM", "GER", opponents).failures)


def test_gm_counts_for_im_and_women_titles_for_wim():
    gms = [opp(2300, "GM", f) for f in ("AUT", "NED", "SUI")] + field()[3:]
    assert check_norm("IM", "GER", gms).is_norm
    wims = [opp(2100, "WIM", f) for f in ("AUT", "NED", "SUI")] + field((2100,) * 9)[3:]
    assert check_norm("WIM", "GER", wims).is_norm
    assert not check_norm("WGM", "GER", wims).is_norm


def test_field_check_uses_the_strongest_players_and_lists_unchecked_conditions():
    from chess_tournament_finder.norms import field_allows_norm

    weak = [opp(1800, "", "GER")] * 20
    result = field_allows_norm("IM", "GER", 9, field() + weak)
    assert result.possible and result.best_average == 2300
    assert any("1.1.3" in item for item in result.unchecked)
    assert not field_allows_norm("IM", "GER", 9, weak).possible
