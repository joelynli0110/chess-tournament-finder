import pytest

from chess_tournament_finder.exclusions import drop_excluded, page_mentions, parse_exclusions


def test_parse_ignores_comments_and_blank_lines():
    assert parse_exclusions("# list\n\n123 # by email\n456\n") == {123, 456}


def test_parse_rejects_anything_else():
    with pytest.raises(ValueError, match="line 1"):
        parse_exclusions("Example, Anna\n")


def test_drop_and_detect():
    tournament = {"tnr": 1, "entries": [{"fide_id": 5}, {"fide_id": None}, {"fide_id": 6}]}
    assert drop_excluded(tournament, {5})["entries"] == [{"fide_id": None}, {"fide_id": 6}]
    assert page_mentions('href="http://ratings.fide.com/profile/5"', {5})
    assert not page_mentions('href="http://ratings.fide.com/profile/55"', {5})
