import json
from datetime import date

from chess_tournament_finder.retention import keep_cached_page, prune_snapshot, run

TODAY = date(2027, 8, 15)  # cutoff for entry lists: 2027-02-15


def test_entry_lists_are_kept_until_six_months_after_the_end():
    assert keep_cached_page(date(2026, 12, 1), date(2027, 2, 15), TODAY)
    assert not keep_cached_page(date(2026, 12, 1), date(2027, 2, 14), TODAY)


def test_other_pages_are_kept_for_30_days():
    assert keep_cached_page(date(2027, 7, 17), None, TODAY)
    assert not keep_cached_page(date(2027, 7, 16), None, TODAY)


def snapshot():
    return {
        "date": "2027-01-01",
        "tournaments": [{"tnr": 1, "end": "2027-01-10"}, {"tnr": 2, "end": "2027-03-01"}],
        "changes": [{"tnr": 1, "new_tournament": True}, {"tnr": 2, "new_tournament": True}],
    }


def test_snapshot_keeps_only_tournaments_within_retention():
    pruned = prune_snapshot(snapshot(), TODAY)
    assert [t["tnr"] for t in pruned["tournaments"]] == [2]
    assert pruned["changes"] == [{"tnr": 2, "new_tournament": True}]


def test_run_deletes_files_and_old_rating_lists(tmp_path):
    (tmp_path / "snapshots").mkdir()
    (tmp_path / "snapshots" / "2027-01-01.json").write_text(json.dumps(snapshot()))
    gone = {**snapshot(), "tournaments": [{"tnr": 1, "end": "2027-01-10"}]}
    (tmp_path / "snapshots" / "2026-12-31.json").write_text(json.dumps(gone))
    search = tmp_path / "cache" / "abc"
    search.mkdir(parents=True)
    (search / "2027-01-01.html").write_text("<html>search page</html>")
    for month in ("2027-07", "2027-08"):
        (tmp_path / "fide" / month).mkdir(parents=True)

    counts = run(tmp_path, TODAY)

    assert counts == {"pages": 1, "snapshots_changed": 1, "snapshots_deleted": 1,
                      "rating_lists": 1, "index_players": 0}
    assert not search.exists()
    assert [p.name for p in (tmp_path / "fide").iterdir()] == ["2027-08"]


def test_excluded_players_are_removed_everywhere(tmp_path):
    import sqlite3

    from chess_tournament_finder.exclusions import FILE_NAME

    (tmp_path / FILE_NAME).write_text("111  # objection 2027-08-01\n", encoding="utf-8")
    entries = [{"fide_id": 111, "name": "A"}, {"fide_id": 222, "name": "B"}]
    tournament = {"tnr": 2, "end": "2027-09-01", "entries": entries}
    data = {"tournaments": [tournament],
            "changes": [{"tnr": 2, "added": ["111", "222"], "withdrawn": []}]}
    (tmp_path / "snapshots").mkdir()
    (tmp_path / "snapshots" / "2027-08-01.json").write_text(json.dumps(data))
    (tmp_path / "tournaments.json").write_text(json.dumps({"tournaments": [tournament]}))
    page = tmp_path / "cache" / "abc"
    page.mkdir(parents=True)
    (page / "2027-08-14.html").write_text('<a href="http://ratings.fide.com/profile/111">x</a>')
    (tmp_path / "fide").mkdir()
    with sqlite3.connect(tmp_path / "fide" / "players.sqlite") as db:
        db.execute("CREATE TABLE players (fide_id)")
        db.executemany("INSERT INTO players VALUES (?)", [(111,), (222,)])
    db.close()

    counts = run(tmp_path, TODAY)

    snapshot = json.loads((tmp_path / "snapshots" / "2027-08-01.json").read_text())
    assert [e["fide_id"] for e in snapshot["tournaments"][0]["entries"]] == [222]
    assert snapshot["changes"][0]["added"] == ["222"]
    latest = json.loads((tmp_path / "tournaments.json").read_text())
    assert [e["fide_id"] for e in latest["tournaments"][0]["entries"]] == [222]
    assert not page.exists()
    assert counts["index_players"] == 1
