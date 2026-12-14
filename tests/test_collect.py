from chess_tournament_finder.collect import entry_changes


def tournament(tnr, *entries):
    return {"tnr": tnr, "entries": [{"fide_id": f, "name": n} for f, n in entries]}


def test_changes_list_added_and_withdrawn_players_and_new_tournaments():
    before = [tournament(1, (10, "A"), (None, "B")), tournament(2, (30, "C"))]
    after = [tournament(1, (10, "A"), (20, "D")), tournament(2, (30, "C")), tournament(3)]
    assert entry_changes(before, after) == [
        {"tnr": 1, "added": ["20"], "withdrawn": ["name:B"]},
        {"tnr": 3, "new_tournament": True},
    ]


def test_failed_federation_keeps_yesterdays_coming_tournaments():
    from datetime import date

    from chess_tournament_finder.collect import carry_over

    def t(tnr, federation, start):
        return {"tnr": tnr, "start": start, "details": {"Federation": federation}, "entries": []}

    previous = [
        t(1, "Germany ( GER )", "2026-12-20"),
        t(2, "Germany ( GER )", "2026-12-01"),  # already started
        t(3, "France ( FRA )", "2026-12-20"),  # its search worked
        t(4, "Germany ( GER )", "2026-12-12"),  # excluded by hand
    ]
    kept = carry_over(previous, {"GER"}, date(2026, 12, 12), exclude={4})
    assert [k["tnr"] for k in kept] == [1]
    assert kept[0]["carried_over"] is True


def test_unread_pages_keep_their_previous_version():
    from datetime import date

    from chess_tournament_finder.collect import carry_over

    previous = [{"tnr": 7, "start": "2026-12-20", "details": {"Federation": "Germany ( GER )"}}]
    assert [t["tnr"] for t in carry_over(previous, set(), date(2026, 12, 12), set(), {7})] == [7]
    assert carry_over(previous, set(), date(2026, 12, 12), set()) == []
