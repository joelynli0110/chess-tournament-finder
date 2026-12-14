import pytest

from chess_tournament_finder.eligibility import age_or_gender_hint, rating_limit

YEAR = 2026


@pytest.mark.parametrize(
    ("name", "minimum", "maximum"),
    [
        ("1st ROSSWIL 2Days OPEN - 2026 (Elo max 2399)", None, 2399),
        ("ARLENZ XMAS FESTIVAL 2026 - MASTER (min 2000 Elo Fide)", 2000, None),
        ("ARLENZ XMAS FESTIVAL 2026 - EXPERT (max 2100 Elo Fide)", None, 2100),
        ("The chess Fortress Steinwald 2027 A-Open (Elo ab 1900)", 1900, None),
        ("The chess Fortress Steinwald 2027 B-Open (Elo 1600-2050)", 1600, 2050),
        ("The chess Fortress Steinwald 2027 C-Open (Elo bis 1800)", None, 1800),
        ("19. Salzkammergut Schachopen 2027 (B-Turnier unter 2100 FIDE-Elo)", None, 2099),
        ("Open U1800", None, 1799),
        ("Rating 1800+ section", 1800, None),
        ("Open B (Elo jusqu'à 1900)", None, 1900),
        ("Torneo C fino a 1700 Elo", None, 1700),
        ("Torneo B (Elo sotto 2000)", None, 1999),
        ("Open A (dès 2000 Elo)", 2000, None),
        ("Turniej B (Elo do 1800)", None, 1800),
        ("Turnaj A (Elo od 2000)", 2000, None),
        ("Abierto B hasta 2000 Elo", None, 2000),
    ],
)
def test_limits_found_in_names(name, minimum, maximum):
    limit = rating_limit(name, YEAR)
    assert (limit.minimum, limit.maximum) == (minimum, maximum)


@pytest.mark.parametrize(
    "name",
    [
        "Chessfestival Veendrecht 2026 Open B",
        "Vereinsmeisterschaft 2026 bis 2027",
        "Stadtmeisterschaft 2026-2027",
        "MČR Amatérů 4.5 - 9. 5. 2027",
        "SERPIANO Over 50 5Days - April 2027",
    ],
)
def test_no_limit_where_there_is_none(name):
    assert rating_limit(name, YEAR) is None


def test_allows_and_national_ratings():
    limit = rating_limit("B-Open (Elo 1600-2050)", YEAR)
    assert limit.allows(1600) and limit.allows(2050) and not limit.allows(2051)
    assert rating_limit("Gruppe B (DWZ bis 1700)", YEAR).national


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Chessfestival Veendrecht 2026 Senioren", True),
        ("SERPIANO Over 50 5Days", True),
        ("Jeugd Weekendtoernooi Twente 2027", True),
        ("Schachturnier zum Weltfrauentag 2026 Gruppe A", True),
        ("International Chessopen Talheim 2027 A", False),
        ("Open U1800", False),
    ],
)
def test_age_or_gender_hints(name, expected):
    assert age_or_gender_hint(name) is expected


@pytest.mark.parametrize(
    ("name", "blitz"),
    [
        ("Torneo semilampo di Natale", True),
        ("Campeonato de ajedrez rápido", True),
        ("Villámtorna 2026", True),
        ("Brzopotezni turnir Novi Sad", True),
        ("Blic turnir 2027", True),
        ("Lynsjakk-NM 2026", True),
        ("IV ACTIVO INTERNACIONAL DE MADRID", True),
        ("Miklós-napi villámverseny", True),
        ("Torneo Internazionale Open A", False),
        ("Open Internacional de Benasque", False),
        ("Republic Open 2027", False),
    ],
)
def test_blitz_and_rapid_names_in_european_languages(name, blitz):
    from chess_tournament_finder.collect import NOT_CLASSICAL_NAME

    assert bool(NOT_CLASSICAL_NAME.search(name)) is blitz
