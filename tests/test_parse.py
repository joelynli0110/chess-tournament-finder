from datetime import date

from chess_tournament_finder.parse import parse_search_results, parse_tournament

# Hand-written pages that mirror the structure of chess-results.com. All players are invented.
SEARCH_PAGE = """
<table class="CRs2">
<tr><th>No.</th><th>Tournament</th><th>from</th><th>to</th><th>Location</th><th>Rd.</th><th>n</th></tr>
<tr><td>1</td><td><a href="tnr123.aspx?lan=1">Test Open</a></td><td>2027/01/28</td>
<td>2027/01/31</td><td>Musterstadt</td><td>0</td><td>42</td></tr>
</table>
"""

TOURNAMENT_PAGE = """
<div class="defaultDialog"><h2>Test Open </h2>
<table><tr><td class="CR0"><table>
<tr><td class="CR">Number of rounds</td><td class="CR">7</td></tr>
<tr><td class="CR">Rating calculation</td><td class="CR">Rating national, Rating international</td></tr>
<tr><td class="CR">Date</td><td class="CR">2027/01/28 to 2027/01/31</td></tr>
</table></td></tr></table></div>
<table class="CRs1">
<tr><th>No.</th><th></th><th>Name</th><th>FideID</th><th>FED</th><th>RtgI</th><th>RtgN</th></tr>
<tr><td>1</td><td>GM</td><td>Example, Anna</td><td>999001</td><td>AUT</td><td>2500</td><td>0</td></tr>
<tr><td>2</td><td></td><td>Sample, Ben</td><td>0</td><td>GER</td><td>0</td><td>1500</td></tr>
</table>
"""


def test_search_results():
    [hit] = parse_search_results(SEARCH_PAGE)
    assert (hit.tnr, hit.name, hit.players) == (123, "Test Open", 42)
    assert (hit.start, hit.end) == (date(2027, 1, 28), date(2027, 1, 31))


def test_tournament_details():
    tournament = parse_tournament(TOURNAMENT_PAGE)
    assert tournament.name == "Test Open"
    assert tournament.rounds == 7
    assert tournament.fide_rated
    assert tournament.end == date(2027, 1, 31)


def test_entries_keep_rating_columns_apart_and_drop_zeroes():
    first, second = parse_tournament(TOURNAMENT_PAGE).entries
    assert (first.title, first.fide_id, first.ratings) == ("GM", 999001, {"RtgI": 2500})
    assert (second.title, second.fide_id, second.ratings) == ("", None, {"RtgN": 1500})


def test_empty_search_is_not_an_error():
    import pytest

    assert parse_search_results("<span>No tournament was found with this selection.</span>") == []
    with pytest.raises(ValueError):
        parse_search_results("<html>unexpected page</html>")
