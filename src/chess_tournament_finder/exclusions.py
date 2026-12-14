"""FIDE IDs of players who objected to processing (GDPR Art. 21; only relevant when hosting a public site).

The list lives in ``data/excluded_fide_ids.txt`` (git-ignored, as it is personal data):
one FIDE ID per line, optionally followed by a comment after ``#``, for example

    1234567  # objection received 2027-01-10 by email

Excluded players are removed from entry lists, snapshots, cached pages and the FIDE index.
"""

import re
from pathlib import Path

FILE_NAME = "excluded_fide_ids.txt"


def parse_exclusions(text: str) -> set[int]:
    ids = set()
    for number, line in enumerate(text.splitlines(), start=1):
        value = line.split("#", 1)[0].strip()
        if not value:
            continue
        if not value.isdigit():
            raise ValueError(f"line {number}: not a FIDE ID: {value!r}")
        ids.add(int(value))
    return ids


def load_exclusions(data_dir: Path) -> set[int]:
    path = Path(data_dir) / FILE_NAME
    return parse_exclusions(path.read_text(encoding="utf-8")) if path.exists() else set()


def drop_excluded(tournament: dict, excluded: set[int]) -> dict:
    """The tournament without excluded entrants. Pure."""
    if not excluded:
        return tournament
    entries = [e for e in tournament["entries"] if e["fide_id"] not in excluded]
    return {**tournament, "entries": entries}


def page_mentions(html: str, excluded: set[int]) -> bool:
    """True if a cached chess-results page links to an excluded player's FIDE profile."""
    if not excluded:
        return False
    found = re.findall(r"ratings\.fide\.com/profile/(\d+)", html)
    return any(int(fide_id) in excluded for fide_id in found)
