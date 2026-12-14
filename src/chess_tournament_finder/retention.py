"""Delete stored data that is past its retention period. Run daily after collection.

    uv run python -m chess_tournament_finder.retention

Rules (for a hosted site, these match the retention periods its privacy policy states):
- Entry lists are kept until 6 months after the tournament ends.
- Cached pages that are not tournament pages (searches) are kept for 30 days.
- FIDE rating lists older than the newest one are deleted.
- Players on the exclusion list are removed everywhere (see exclusions.py). The FIDE index
  is cleaned too; rebuild it with fide_index when the list changes.
"""

import argparse
import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from .exclusions import drop_excluded, load_exclusions, page_mentions
from .parse import parse_tournament
from .web.recommend import add_months

ENTRY_LIST_MONTHS = 6
OTHER_PAGE_DAYS = 30


def entry_list_cutoff(today: date) -> date:
    """Tournaments that ended before this date are past retention."""
    return add_months(today, -ENTRY_LIST_MONTHS)


def keep_cached_page(copy_date: date, tournament_end: date | None, today: date) -> bool:
    """``tournament_end`` is None for pages that are not tournament pages."""
    if tournament_end is None:
        return (today - copy_date) < timedelta(OTHER_PAGE_DAYS)
    return tournament_end >= entry_list_cutoff(today)


def prune_snapshot(snapshot: dict, today: date, excluded: set[int] = frozenset()) -> dict:
    """Drop tournaments past retention and excluded players, and changes for dropped events."""
    cutoff = entry_list_cutoff(today)
    kept = [
        drop_excluded(t, excluded)
        for t in snapshot["tournaments"]
        if date.fromisoformat(t["end"]) >= cutoff
    ]
    tnrs = {t["tnr"] for t in kept}
    return {
        **snapshot,
        "tournaments": kept,
        "changes": [
            {key: [v for v in value if v not in {str(i) for i in excluded}]
             if key in ("added", "withdrawn") else value for key, value in c.items()}
            for c in snapshot.get("changes", [])
            if c["tnr"] in tnrs
        ],
    }


def _page_end(html: str) -> date | None:
    try:
        tournament = parse_tournament(html)
    except ValueError:
        return None
    # A tournament page without a date is treated like any other page.
    return tournament.end


def run(data_dir: Path, today: date) -> dict[str, int]:
    counts = {"pages": 0, "snapshots_changed": 0, "snapshots_deleted": 0, "rating_lists": 0,
              "index_players": 0}
    excluded = load_exclusions(data_dir)

    for copy in sorted((data_dir / "cache").glob("*/*.html")):
        html = copy.read_text(encoding="utf-8")
        if page_mentions(html, excluded) or not keep_cached_page(
            date.fromisoformat(copy.stem), _page_end(html), today
        ):
            copy.unlink()
            counts["pages"] += 1
    for folder in (data_dir / "cache").glob("*"):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    for path in sorted((data_dir / "snapshots").glob("*.json")):
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        pruned = prune_snapshot(snapshot, today, excluded)
        if not pruned["tournaments"]:
            path.unlink()
            counts["snapshots_deleted"] += 1
        elif pruned != snapshot:
            path.write_text(json.dumps(pruned, ensure_ascii=False, indent=2), encoding="utf-8")
            counts["snapshots_changed"] += 1

    latest = data_dir / "tournaments.json"
    if excluded and latest.exists():
        current = json.loads(latest.read_text(encoding="utf-8"))
        current["tournaments"] = [drop_excluded(t, excluded) for t in current["tournaments"]]
        latest.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")

    index = data_dir / "fide" / "players.sqlite"
    if excluded and index.exists():
        with sqlite3.connect(index) as db:
            ids = list(excluded)
            marks = ", ".join("?" for _ in ids)
            counts["index_players"] = db.execute(
                f"DELETE FROM players WHERE fide_id IN ({marks})", ids
            ).rowcount
        db.close()

    lists = sorted(p for p in (data_dir / "fide").glob("*") if p.is_dir())
    for old in lists[:-1]:
        shutil.rmtree(old)
        counts["rating_lists"] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    counts = run(args.data_dir, date.today())
    print("retention: " + ", ".join(f"{key}={value}" for key, value in counts.items()))


if __name__ == "__main__":
    main()
