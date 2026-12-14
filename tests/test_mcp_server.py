"""The agent tools, called through an in-memory MCP client. Invented players and tournaments
only; no network: the snapshot and FIDE index for "today" are written into a temp folder."""

import json
import sqlite3
from dataclasses import astuple
from datetime import date, timedelta

import httpx
import pytest
from mcp import Client

from chess_tournament_finder.fide import FidePlayer
from chess_tournament_finder.fide_index import COLUMNS
from chess_tournament_finder.mcp_server import data as data_module
from chess_tournament_finder.mcp_server.data import Store, default_data_dir
from chess_tournament_finder.mcp_server.server import build_server

TODAY = date(2027, 3, 1)
NAMES = [f"Inventa, Player{i:02d}" for i in range(40)]


def entries(first_id: int, count: int, top: int) -> list[dict]:
    return [
        {"start_rank": i + 1, "title": "", "name": NAMES[i], "fide_id": first_id + i,
         "federation": "GER", "ratings": {"Rtg": top - 25 * i}}
        for i in range(count)
    ]


def tournament(tnr: int, days: int, top: int, count: int = 20, rounds: int | None = 5,
               fetched: str | None = "2027-02-27") -> dict:
    start = TODAY + timedelta(days)
    record = {
        "tnr": tnr, "source": f"https://chess-results.example/tnr{tnr}.aspx",
        "name": f"Fictional Open {tnr}",
        "details": {"Federation": "Germany ( GER )", "Location": f"Testburg {tnr}"},
        "rounds": rounds, "start": start.isoformat(),
        "end": (start + timedelta(2)).isoformat(), "fide_rated": True,
        "entries": entries(9_000_000 + 100 * tnr, count, top),
    }
    if fetched:
        record["fetched"] = fetched
    return record


TOURNAMENTS = [
    tournament(1, 10, 2100),                 # strong field
    tournament(2, 20, 1700),                 # weak field
    tournament(3, 40, 1900, fetched=None),   # no fetch date recorded: snapshot date is used
    tournament(4, 5, 1900, count=3),         # fewer entrants than rounds: not ranked
    tournament(5, 120, 2000),                # beyond three months
    tournament(6, -3, 2000),                 # already started
]


def write_data(folder, tournaments=TOURNAMENTS, errors=()):
    snapshots = folder / "snapshots"
    snapshots.mkdir(parents=True)
    snapshot = {"date": TODAY.isoformat(), "federations": ["GER"], "tournaments": tournaments,
                "errors": list(errors), "unread": [], "skipped": []}
    (snapshots / f"{TODAY.isoformat()}.json").write_text(json.dumps(snapshot), encoding="utf-8")
    fide = folder / "fide"
    fide.mkdir()
    (fide / "checked.txt").write_text(TODAY.isoformat(), encoding="utf-8")
    players = [
        FidePlayer(e["fide_id"], e["name"], "GER", "M", "", "", e["ratings"]["Rtg"], 0, 20,
                   1990, "")
        for t in tournaments for e in t["entries"]
    ]
    with sqlite3.connect(fide / "players.sqlite") as db:
        db.execute(f"CREATE TABLE players ({', '.join(COLUMNS)}, PRIMARY KEY (fide_id))")
        db.executemany(f"INSERT INTO players VALUES ({', '.join('?' for _ in COLUMNS)})",
                       [astuple(p) for p in players])
    db.close()


def as_collect_returns(data_dir, today):
    """The snapshot as collect.run returns it in memory: dates as date objects."""
    snapshot = json.loads((data_dir / "snapshots" / f"{today}.json").read_text("utf-8"))
    for t in snapshot["tournaments"]:
        t["start"], t["end"] = date.fromisoformat(t["start"]), date.fromisoformat(t["end"])
    return snapshot


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the tools must not touch the network here")
    monkeypatch.setattr(httpx.Client, "send", refuse)


@pytest.fixture
def server(tmp_path, no_network):
    write_data(tmp_path)
    return build_server(Store(tmp_path, today=lambda: TODAY))


async def call(server, name, arguments, **options):
    async with Client(server) as client:
        return await client.call_tool(name, arguments, **options)


def assert_no_player_data(result):
    text = json.dumps(result.structured_content) + "".join(c.text for c in result.content)
    assert "Inventa" not in text and "9000" not in text


@pytest.mark.anyio
async def test_exactly_three_tools(server):
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    assert sorted(t.name for t in tools) == ["check_profile", "find_tournaments", "rank_for_player"]
    assert all("fide_id" not in t.input_schema["properties"] for t in tools)


@pytest.mark.anyio
async def test_check_profile_normalises_and_rejects(server):
    result = await call(server, "check_profile",
                        {"rating": 1850, "k_factor": 20, "title": " fm ", "federation": "aut"})
    assert result.structured_content == {"rating": 1850, "k_factor": 20, "federation": "AUT",
                                         "titles": ["FM"]}
    for bad, fragment in [({"rating": 999, "k_factor": 20}, "outside 1000-2900"),
                          ({"rating": 1850, "k_factor": 15}, "40, 20 or 10"),
                          ({"rating": 1850, "k_factor": 20, "title": "NM"}, "not supported"),
                          ({"rating": 1850, "k_factor": 20, "federation": "USA"}, "OTH")]:
        result = await call(server, "check_profile", bad)
        assert result.is_error and fragment in result.content[0].text


@pytest.mark.anyio
async def test_find_tournaments_lists_upcoming_without_player_data(server):
    result = await call(server, "find_tournaments", {"country": "Germany", "months_ahead": 3})
    found = result.structured_content
    assert not result.is_error and found["country"] == "Germany"
    assert [t["name"] for t in found["tournaments"]] == [
        "Fictional Open 4", "Fictional Open 1", "Fictional Open 2", "Fictional Open 3"]
    first = found["tournaments"][1]
    assert first == {"name": "Fictional Open 1", "start": "2027-03-11", "end": "2027-03-13",
                     "city": "Testburg 1", "rounds": 5, "field_size": 20,
                     "source_url": "https://chess-results.example/tnr1.aspx",
                     "entry_list_fetched": "2027-02-27"}
    assert found["tournaments"][3]["entry_list_fetched"] == TODAY.isoformat()
    assert_no_player_data(result)


@pytest.mark.anyio
async def test_rank_for_player_ranks_best_first_with_sources(server):
    arguments = {"rating": 1800, "k_factor": 20, "country": "GER", "months_ahead": 3}
    result = await call(server, "rank_for_player", arguments)
    ranking = result.structured_content
    assert not result.is_error
    rows = ranking["tournaments"]
    assert [r["name"] for r in rows] == ["Fictional Open 1", "Fictional Open 3",
                                         "Fictional Open 2"]
    assert [r["rank"] for r in rows] == [1, 2, 3]
    changes = [r["expected_change"] for r in rows]
    assert changes == sorted(changes, reverse=True) and changes[0] > 0
    for row in rows:
        assert row["source_url"].startswith("https://chess-results.example/")
        assert row["entry_list_fetched"] and row["explanation"].startswith("Seed ")
        assert row["field_size"] == 21 and 1 <= row["seed"] <= 21
    assert rows[0]["seed"] == 1 + sum(1 for i in range(20) if 2100 - 25 * i > 1800)
    assert ranking["left_out"]["too_few_entrants_or_rounds_unknown"] == 1
    assert ranking["goal"] == "rating_gain" and "100 points above" in ranking["assumption"]
    assert_no_player_data(result)

    shorter = await call(server, "rank_for_player", {**arguments, "limit": 1})
    assert shorter.structured_content["tournaments"] == rows[:1]
    assert shorter.structured_content["ranked_total"] == 3


@pytest.mark.anyio
@pytest.mark.parametrize("arguments, fragment", [
    ({"country": "France"}, "not supported yet"),
    ({"goal": "norm"}, "Norm checks are not available"),
    ({"goal": "prizes"}, "rating_gain"),
    ({"months_ahead": 7}, "between 1 and 6"),
    ({"limit": 0}, "between 1 and 50"),
    ({"k_factor": 30}, "40, 20 or 10"),
])
async def test_rank_for_player_explains_bad_arguments(server, arguments, fragment):
    result = await call(server, "rank_for_player", {"rating": 1800, "k_factor": 20, **arguments})
    assert result.is_error and fragment in result.content[0].text


@pytest.mark.anyio
async def test_collects_when_today_is_missing_and_reports_progress(tmp_path, monkeypatch,
                                                                   no_network):
    calls = []

    def fake_run(data_dir, federations, today, progress):
        calls.append(federations)
        progress("Searching GER tournaments...")
        write_data(data_dir)
        return as_collect_returns(data_dir, today)

    monkeypatch.setattr(data_module.collect, "run", fake_run)
    monkeypatch.setattr(data_module.retention, "run", lambda data_dir, today: {})
    server = build_server(Store(tmp_path, today=lambda: TODAY))
    messages = []

    async def on_progress(progress, total, message):
        messages.append(message)

    result = await call(server, "find_tournaments", {}, progress_callback=on_progress)
    assert not result.is_error and calls == [("GER",)]
    assert any("Searching GER" in m for m in messages)
    await call(server, "find_tournaments", {})
    assert calls == [("GER",)]  # today's copy is reused


@pytest.mark.anyio
async def test_first_ranking_of_the_day_works_right_after_collecting(tmp_path, monkeypatch,
                                                                     no_network):
    # Regression: collect.run returns date objects; only the saved snapshot has strings.
    def fake_run(data_dir, federations, today, progress):
        write_data(data_dir)
        return as_collect_returns(data_dir, today)

    monkeypatch.setattr(data_module.collect, "run", fake_run)
    monkeypatch.setattr(data_module.retention, "run", lambda data_dir, today: {})
    server = build_server(Store(tmp_path, today=lambda: TODAY))
    result = await call(server, "rank_for_player", {"rating": 1800, "k_factor": 20})
    assert not result.is_error, result.content[0].text
    assert result.structured_content["ranked_total"] == 3


@pytest.mark.anyio
async def test_unreachable_source_gives_a_clear_error(tmp_path, monkeypatch, no_network):
    def failing_run(data_dir, federations, today, progress):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(data_module.collect, "run", failing_run)
    server = build_server(Store(tmp_path, today=lambda: TODAY))
    result = await call(server, "rank_for_player", {"rating": 1800, "k_factor": 20})
    assert result.is_error and "chess-results.com could not be reached" in result.content[0].text


@pytest.mark.anyio
async def test_failed_search_without_earlier_copy_is_an_error(tmp_path, monkeypatch, no_network):
    def run_with_failed_search(data_dir, federations, today, progress):
        write_data(data_dir, tournaments=[], errors=[{"search": "GER", "error": "ConnectError()"}])
        return as_collect_returns(data_dir, today)

    monkeypatch.setattr(data_module.collect, "run", run_with_failed_search)
    monkeypatch.setattr(data_module.retention, "run", lambda data_dir, today: {})
    server = build_server(Store(tmp_path, today=lambda: TODAY))
    result = await call(server, "find_tournaments", {})
    assert result.is_error and "could not be searched" in result.content[0].text


@pytest.mark.anyio
async def test_missing_rating_list_that_cannot_be_downloaded(tmp_path, monkeypatch):
    write_data(tmp_path)
    (tmp_path / "fide" / "players.sqlite").unlink()

    def unreachable(data_dir, client, progress):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(data_module.fide_update, "update", unreachable)
    server = build_server(Store(tmp_path, today=lambda: TODAY))
    result = await call(server, "rank_for_player", {"rating": 1800, "k_factor": 20})
    assert result.is_error and "FIDE rating list could not be downloaded" in result.content[0].text


def test_data_dir_from_environment_or_per_user_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("CTF_DATA_DIR", str(tmp_path / "plugin-data"))
    assert default_data_dir() == tmp_path / "plugin-data"
    monkeypatch.delenv("CTF_DATA_DIR")
    assert default_data_dir().name == "chess-tournament-finder"
    assert default_data_dir().is_absolute()


@pytest.fixture
def anyio_backend():
    return "asyncio"
