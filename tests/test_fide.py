from chess_tournament_finder.fide import parse_rating_list

# Same column layout as the published list. Both players are invented.
HEADER = "ID Number      Name".ljust(76) + "Fed Sex Tit  WTit OTit           FOA DEC26 Gms K  B-day Flag\n"


def row(fide_id, name, fed, sex, title, rating, games, k, born, flag):
    line = f"{fide_id:<15}{name:<61}{fed:<4}{sex:<4}{title:<5}{'':<5}{'':<15}{'':<4}"
    return line + f"{rating:<6}{games:<4}{k:<3}{born:<6}{flag}\n"


LINES = [
    HEADER,
    row(999001, "Example, Anna", "AUT", "F", "GM", 2500, 9, 10, 1990, "w"),
    row(999002, "Sample, Ben", "GER", "M", "", "", "", "", 2001, "i"),
]


def test_rated_player():
    player = parse_rating_list(LINES, {999001})[999001]
    assert (player.name, player.federation, player.title) == ("Example, Anna", "AUT", "GM")
    assert (player.rating, player.games, player.k_factor, player.birth_year) == (2500, 9, 10, 1990)


def test_unrated_player_has_no_rating():
    player = parse_rating_list(LINES, {999002})[999002]
    assert (player.rating, player.k_factor, player.flag) == (None, None, "i")


def test_only_wanted_ids_are_returned():
    assert parse_rating_list(LINES, {5}) == {}
