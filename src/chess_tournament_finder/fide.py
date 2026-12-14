"""Parser for the FIDE standard rating list (fixed-width text). Pure: lines in, data out."""

import re
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class FidePlayer:
    fide_id: int
    name: str
    federation: str
    sex: str
    title: str
    women_title: str
    rating: int | None  # None if the column is blank or zero
    games: int | None  # games rated in the list period
    k_factor: int | None  # as published; not derived here
    birth_year: int | None
    flag: str  # as published; contains "i" for inactive players


_MONTH_COLUMN = re.compile(r"\b(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\d\d\b")
_LABELS = ("ID Number", "Name", "Fed", "Sex", "Tit", "WTit", "OTit", "FOA")


def _columns(header: str) -> dict[str, slice]:
    """Locate each column from the header line; a column ends where the next one starts."""
    month = _MONTH_COLUMN.search(header)
    if month is None:
        raise ValueError("no rating month column in the header")
    starts = {}
    position = 0
    for label in (*_LABELS, month.group(), "Gms", "K", "B-day", "Flag"):
        position = header.index(label, position)
        starts["Rating" if label == month.group() else label] = position
        position += len(label)
    ends = [*list(starts.values())[1:], None]
    return {name: slice(start, end) for (name, start), end in zip(starts.items(), ends)}


def _number(value: str) -> int | None:
    return int(value) if value.isdigit() and int(value) > 0 else None


def parse_rating_list(
    lines: Iterable[str], wanted: set[int] | None = None
) -> dict[int, FidePlayer]:
    """Return the players in ``wanted`` that appear in the list, or everyone if None."""
    iterator = iter(lines)
    columns = _columns(next(iterator))
    id_column = columns["ID Number"]
    players = {}
    for line in iterator:
        fide_id = _number(line[id_column].strip())
        if fide_id is None or (wanted is not None and fide_id not in wanted):
            continue
        field = {name: line.rstrip("\r\n")[part].strip() for name, part in columns.items()}
        games = field["Gms"]
        players[fide_id] = FidePlayer(
            fide_id=fide_id,
            name=field["Name"],
            federation=field["Fed"],
            sex=field["Sex"],
            title=field["Tit"],
            women_title=field["WTit"],
            rating=_number(field["Rating"]),
            games=int(games) if games.isdigit() else None,
            k_factor=_number(field["K"]),
            birth_year=_number(field["B-day"]),
            flag=field["Flag"],
        )
    return players
