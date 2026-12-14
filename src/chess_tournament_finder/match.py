"""Look up every entrant's official FIDE data by FIDE ID.

    uv run python -m chess_tournament_finder.match data/fide/2026-12/standard_rating_list.zip
"""

import argparse
import io
import json
import zipfile
from dataclasses import asdict
from pathlib import Path

from .fide import parse_rating_list


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rating_list", type=Path, help="zip file as downloaded from FIDE")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    source = args.data_dir / "tournaments.json"
    tournaments = json.loads(source.read_text(encoding="utf-8"))["tournaments"]
    wanted = {e["fide_id"] for t in tournaments for e in t["entries"] if e["fide_id"]}

    with zipfile.ZipFile(args.rating_list) as archive:
        [member] = archive.namelist()
        with archive.open(member) as raw:
            players = parse_rating_list(io.TextIOWrapper(raw, encoding="utf-8"), wanted)

    output = args.data_dir / "players.json"
    output.write_text(
        json.dumps(
            {
                "rating_list": args.rating_list.as_posix(),
                "players": {str(key): asdict(value) for key, value in sorted(players.items())},
                "not_found": sorted(wanted - players.keys()),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"{len(players)} of {len(wanted)} FIDE IDs found, written to {output}")


if __name__ == "__main__":
    main()
