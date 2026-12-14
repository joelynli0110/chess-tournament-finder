from chess_tournament_finder.backtest import Game, parse_crosstable

PAGE = """
<table class="CRs1">
<tr><th>Rk.</th><th></th><th>Name</th><th>FED</th><th>1.Rd</th><th>2.Rd</th><th>3.Rd</th><th>Pts.</th></tr>
<tr><td>1</td><td>GM</td><td>Example Anna</td><td>AUT</td><td> 24b1</td><td> 52w+</td><td>  3w½</td><td>2</td></tr>
<tr><td>2</td><td></td><td>Sample Ben</td><td>GER</td><td>  -1</td><td> 7b0</td><td> 9w-</td><td>1</td></tr>
</table>
"""


def test_crosstable_results_forfeits_and_byes():
    first, second = parse_crosstable(PAGE)
    assert first.games == [Game(24, 1.0), Game(52, None), Game(3, 0.5)]
    assert second.name == "Sample Ben"
    assert second.games == [Game(None, None), Game(7, 0.0), Game(9, None)]
