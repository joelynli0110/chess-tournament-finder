import json
from datetime import date

from chess_tournament_finder.fide_registry import (
    Registration,
    find_registration,
    next_period,
    parse_registrations,
)


def row(event, name, start, city="X"):
    link = f"<a href=/report.phtml?event={event}>{name}</a>"
    return [str(event), link, city, "s", start, "", "January 2027", "2027-01-01", "1"]


REGISTERED = [
    Registration(503307, "23e Open de Quellmont 2026 - Tournoi A (2000 et plus)", "X", date(2026, 12, 19)),
    Registration(496795, "25th Brisaval Chess Festival - Masters", "X", date(2027, 2, 13)),
    Registration(496796, "25th Brisaval Chess Festival - B", "X", date(2027, 2, 13)),
    Registration(503308, "23e Open de Quellmont 2026 - Tournoi B (1600 a 2050)", "X", date(2026, 12, 19)),
    Registration(483241, "Blitz Accession 4eme Festival Domaine Ferrand Golf", "X", date(2027, 2, 11)),
    Registration(509021, "13. Ostlinger Weihnachts-Schach-Open", "X", date(2026, 12, 27)),
    Registration(507484, "Kestrel Cup 2026 - turnaj B", "X", date(2026, 12, 18)),
    Registration(499835, "Team 2027 - Nationale 1 Jeunes r2", "X", date(2026, 12, 6)),
    Registration(507371, "Championnat de Valombre Jeunes 2026 - U12-U12F", "X", date(2026, 12, 6)),
    Registration(506022, "Blitz decembre 2026 de Quellmont-Echecs", "X", date(2026, 12, 11)),
]


def test_parse_registrations_reads_the_json_rows():
    text = json.dumps({"data": [row(503307, "23e Open de Quellmont", "2026-12-19"), ["bad"]]})
    assert parse_registrations(text) == [
        Registration(503307, "23e Open de Quellmont", "X", date(2026, 12, 19))
    ]
    assert parse_registrations("") == []
    assert len(parse_registrations(chr(0xFEFF) + text)) == 1  # the endpoint sends a BOM


def test_a_registered_event_matches_by_date_and_a_distinctive_word():
    found = find_registration("Open de Quellmont 2026 - Open A", date(2026, 12, 19), REGISTERED)
    assert found and found.event == 503307
    # Each section matches its own registration, also two days after the registered date.
    b = find_registration("Open de Quellmont 2026 - Open B", date(2026, 12, 21), REGISTERED)
    assert b and b.event == 503308
    rochefort = find_registration("25th Brisaval Chess Festival - A-MASTERS", date(2027, 2, 13), REGISTERED)
    assert rochefort and rochefort.event == 496795
    # "Accession" is also in a blitz name nearby; the event words and section decide.
    accession = find_registration("25th Brisaval Chess Festival - B-ACCESSION", date(2027, 2, 13), REGISTERED)
    assert accession and accession.event == 496796


def test_other_sections_and_side_events_do_not_match():
    # Only section B is registered, so section A is not.
    assert find_registration("KESTREL CUP 2026 - turnaj A", date(2026, 12, 18), REGISTERED) is None
    # A side event of a registered open is not that open.
    assert find_registration("13. Ostlinger Weihnachts Open 2026 - Begleit", date(2026, 12, 27),
                             REGISTERED) is None
    # "Jeunes" is generic, and an under-16 section is not an under-12 one.
    assert find_registration("Championnats jeunes 18 36 41 - U16", date(2026, 12, 6), REGISTERED) is None


def test_no_match_without_a_shared_word_or_with_a_distant_date():
    # Only generic words ("open", "chess") in common.
    assert find_registration("Chess Open Paris", date(2026, 12, 19), REGISTERED) is None
    # Same town, but the blitz on 11 December is not this tournament.
    assert find_registration("Open de Quellmont", date(2026, 12, 1), REGISTERED) is None


def test_next_period_is_the_first_of_next_month():
    assert next_period(date(2026, 12, 6)) == date(2027, 1, 1)
    assert next_period(date(2027, 3, 31)) == date(2027, 4, 1)


def test_time_control_category_from_the_fide_page():
    from chess_tournament_finder.fide_registry import parse_time_control
    row = ('<tr><td  class=info_table_l>Time Control</td><td>&nbsp;Standard: 90 minutes with '
           '30 second increment from move 1</td></tr>')
    assert parse_time_control(row) == "standard"
    assert parse_time_control(row.replace("Standard", "Blitz")) == "blitz"
    assert parse_time_control("<tr><td>Time Control</td><td>&nbsp;</td></tr>") is None


def test_gruppe_sections_without_a_dash():
    staufer = [
        Registration(1, "37. Haldener-Open 2027 Gruppe A", "X", date(2027, 1, 2)),
        Registration(2, "37. Haldener-Open 2027 Gruppe B", "X", date(2027, 1, 2)),
    ]
    found = find_registration("37. Haldener-Open 2027 Gruppe B", date(2027, 1, 2), staufer)
    assert found and found.event == 2


def test_section_labels_in_any_spelling_and_city_checks():
    berlin = date(2026, 12, 27)
    registered = [
        Registration(1, "Elmstedter Silvester Open 2026 (A-Turnier)", "Elmstedt", berlin),
        Registration(2, "Elmstedter Silvester Open 2026 (B-Turnier)", "Elmstedt", berlin),
        Registration(3, "2. Schach Open im Lindtaler Hochried A-Gruppe", "Birkach", berlin),
        Registration(4, "2. Schach Open im Lindtaler Hochried B-Gruppe", "Birkach", berlin),
        Registration(5, "Tannauer Stadtmeisterschaft 2026-2027 Januar", "Tannau", berlin),
        Registration(6, "Westrieder Jugendeinzelmeisterschaft 2027 U12", "Feldau", berlin),
    ]
    assert find_registration("Elmstedter Silvester Open 2026 (B-Turnier)", berlin, registered, "Elmstedt").event == 2
    assert find_registration("2.Schach Open im Lindtaler Hochried Gr. B", berlin, registered,
                             "Birkach").event == 4
    # One shared word ("Stadtmeisterschaft") is not enough when the city differs.
    assert find_registration("Stadtmeisterschaft Morlen", berlin, registered, "Morlen") is None
    # Age groups must agree: U10 is not the registered U12.
    assert find_registration("Westrieder Jugend EM 2027 U10", berlin, registered, "Feldau") is None
    assert find_registration("Westrieder Jugend EM 2027 U12", berlin, registered, "Feldau").event == 6
