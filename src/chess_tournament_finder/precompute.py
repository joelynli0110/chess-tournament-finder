"""Precompute what the website shows, once a day after collection.

    uv run python -m chess_tournament_finder.precompute

Reads ``data/tournaments.json`` and ``data/fide/players.sqlite`` and writes ``data/site.json``.
For each tournament it stores the field (official FIDE data where known) and a table of the
rating-gain scenario per rating step, so a page request only interpolates.
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from .fide_index import look_up
from .scenario import Entrant, rating_gain_scenario

GRID = range(1400, 2801, 20)  # 1400 is the lowest published FIDE rating (B.02 7.1.4)
SIMULATIONS = 300


def field_of(tournament: dict, players: dict) -> list[dict]:
    field = []
    for entry in tournament["entries"]:
        official = players.get(entry["fide_id"]) if entry["fide_id"] else None
        # Only what the scores need: no names or FIDE IDs reach site.json.
        field.append(
            {
                "rating": official.rating if official else None,
                "listed_rating": max(entry["ratings"].values(), default=None),
                "titles": sorted({official.title, official.women_title} - {""}) if official else [],
                "federation": official.federation if official else entry["federation"],
            }
        )
    return field


def grid_around(rating: int, grid: range = GRID) -> range:
    """The one or two grid ratings that ``interpolate`` reads for ``rating``, so a single
    player's ranking matches the full table exactly at a fraction of the work."""
    if rating <= grid.start:
        return grid[:1]
    if rating >= grid[-1]:
        return grid[-1:]
    low = grid.start + (rating - grid.start) // grid.step * grid.step
    return range(low, low + 1) if low == rating else range(low, low + 2 * grid.step, grid.step)


def gain_table(field: list[dict], rounds: int, grid: range = GRID) -> list[list]:
    """[rating, expected change per point of K, average rated opponent] for each grid rating.

    K = 1 here; the page multiplies by the player's K (B.02 8.3.3), which is linear."""
    others = [Entrant(p["rating"], p["listed_rating"]) for p in field]
    table = []
    for rating in grid:
        result = rating_gain_scenario(rating, 1, others, rounds, simulations=SIMULATIONS)
        table.append([rating, round(result.expected_change, 4), result.average_opponent])
    return table


def _task(args: tuple[dict, list[dict]]) -> dict:
    return site_record(*args)


def site_record(tournament: dict, field: list[dict], grid: range = GRID) -> dict:
    """One tournament as the ranking reads it: details, anonymous field, gain table. Pure."""
    rounds = tournament["rounds"]
    usable = bool(rounds) and len(field) >= rounds
    return {
        "tnr": tournament["tnr"],
        "name": tournament["name"],
        "start": tournament["start"],
        "end": tournament["end"],
        "rounds": rounds,
        "location": tournament["details"].get("Location", ""),
        "federation": tournament["details"].get("Federation", ""),
        "time_control": tournament["details"].get("Time control (Standard)", ""),
        "source": tournament["source"],
        "fetched": tournament.get("fetched"),  # date of the entry-list copy, if recorded
        "field": field,
        "gain": gain_table(field, rounds, grid) if usable else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    tournaments = json.loads((args.data_dir / "tournaments.json").read_text(encoding="utf-8"))
    tournaments = tournaments["tournaments"]
    index = args.data_dir / "fide" / "players.sqlite"
    ids = sorted({e["fide_id"] for t in tournaments for e in t["entries"] if e["fide_id"]})
    players = look_up(index, ids)
    jobs = [(t, field_of(t, players)) for t in tournaments]
    print(f"Simulating {len(jobs)} tournaments; this can take a few minutes...", flush=True)
    site = []
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
        for number, row in enumerate(pool.map(_task, jobs), 1):
            site.append(row)
            if number % 10 == 0:
                print(f"  {number}/{len(jobs)} done", flush=True)

    output = {"generated": date.today().isoformat(), "tournaments": site}
    temporary = args.data_dir / "site.json.tmp"
    temporary.write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
    temporary.replace(args.data_dir / "site.json")
    print(f"{len(site)} tournaments, {sum(1 for t in site if t['gain'])} with a gain table")


if __name__ == "__main__":
    main()
