"""Build a SQLite index of a FIDE standard rating list, for lookups by FIDE ID.

    uv run python -m chess_tournament_finder.fide_index data/fide/2026-12/standard_rating_list.zip
"""

import argparse
import io
import sqlite3
import zipfile
from dataclasses import asdict, fields
from pathlib import Path

from .exclusions import load_exclusions
from .fide import FidePlayer, parse_rating_list

COLUMNS = [field.name for field in fields(FidePlayer)]


def build(rating_list: Path, output: Path, excluded: set[int] = frozenset()) -> int:
    with zipfile.ZipFile(rating_list) as archive:
        [member] = archive.namelist()
        with archive.open(member) as raw:
            players = parse_rating_list(io.TextIOWrapper(raw, encoding="utf-8"))
    for fide_id in excluded:
        players.pop(fide_id, None)
    temporary = output.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    with sqlite3.connect(temporary) as db:
        db.execute(f"CREATE TABLE players ({', '.join(COLUMNS)}, PRIMARY KEY (fide_id))")
        db.execute("CREATE TABLE meta (key PRIMARY KEY, value)")
        db.execute("INSERT INTO meta VALUES ('rating_list', ?)", (rating_list.as_posix(),))
        placeholders = ", ".join("?" for _ in COLUMNS)
        db.executemany(
            f"INSERT INTO players VALUES ({placeholders})",
            (tuple(asdict(player).values()) for player in players.values()),
        )
    db.close()
    temporary.replace(output)  # swap in only a complete index
    return len(players)


def look_up(index: Path, fide_ids: list[int]) -> dict[int, FidePlayer]:
    if not fide_ids:
        return {}
    with sqlite3.connect(f"file:{index.as_posix()}?mode=ro", uri=True) as db:
        rows = db.execute(
            f"SELECT {', '.join(COLUMNS)} FROM players WHERE fide_id IN "
            f"({', '.join('?' for _ in fide_ids)})",
            fide_ids,
        ).fetchall()
    return {row[0]: FidePlayer(*row) for row in rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rating_list", type=Path, help="zip file as downloaded from FIDE")
    parser.add_argument("--output", type=Path, default=Path("data/fide/players.sqlite"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    count = build(args.rating_list, args.output, load_exclusions(args.data_dir))
    print(f"{count} players written to {args.output}")


if __name__ == "__main__":
    main()
