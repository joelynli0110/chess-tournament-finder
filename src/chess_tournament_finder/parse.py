"""Parsers for chess-results.com pages. Pure functions: HTML text in, plain data out."""

from dataclasses import dataclass
from datetime import date

from selectolax.lexbor import LexborHTMLParser, LexborNode


@dataclass(frozen=True)
class SearchHit:
    tnr: int
    name: str
    start: date
    end: date
    location: str
    rounds_played: int
    players: int


@dataclass(frozen=True)
class Entry:
    start_rank: int
    title: str
    name: str
    fide_id: int | None
    federation: str
    # Rating columns exactly as listed. "Rtg" may be national or FIDE depending on the
    # organizer, so FIDE ratings must be looked up by fide_id before any calculation.
    ratings: dict[str, int]


@dataclass(frozen=True)
class Tournament:
    name: str
    details: dict[str, str]
    rounds: int | None
    start: date | None
    end: date | None
    fide_rated: bool
    entries: list[Entry]


def _text(node: LexborNode) -> str:
    return " ".join(node.text().split())


def _cells(row: LexborNode) -> list[str]:
    return [_text(cell) for cell in row.css("td, th")]


def _int(value: str) -> int | None:
    return int(value) if value.isdigit() else None


def _date(value: str) -> date:
    return date.fromisoformat(value.strip().replace("/", "-"))


def _table_with_header(tree: LexborHTMLParser, *required: str):
    """Return (header, data rows) of the first result table that has the required columns."""
    for table in tree.css("table.CRs1, table.CRs2"):
        rows = table.css("tr")
        if not rows:
            continue
        header = _cells(rows[0])
        if all(column in header for column in required):
            return header, rows[1:]
    return None


NO_RESULTS = "No tournament was found with this selection."


def parse_search_results(html: str) -> list[SearchHit]:
    tree = LexborHTMLParser(html)
    found = _table_with_header(tree, "Tournament", "from", "to")
    if found is None:
        if NO_RESULTS in html:
            return []
        raise ValueError("no search result table found")
    header, rows = found
    hits = []
    for row in rows:
        values = dict(zip(header, _cells(row)))
        link = row.css_first("a[href^='tnr']")
        if link is None:
            continue
        tnr = int(link.attributes["href"].removeprefix("tnr").split(".")[0])
        hits.append(
            SearchHit(
                tnr=tnr,
                name=values["Tournament"],
                start=_date(values["from"]),
                end=_date(values["to"]),
                location=values.get("Location", ""),
                rounds_played=_int(values.get("Rd.", "")) or 0,
                players=_int(values.get("n", "")) or 0,
            )
        )
    return hits


def _parse_details(tree: LexborHTMLParser) -> dict[str, str]:
    details = {}
    for row in tree.css("tr"):
        cells = [child for child in row.iter() if child.tag == "td"]
        if len(cells) == 2 and (cells[0].attributes.get("class") or "") == "CR":
            details[_text(cells[0])] = _text(cells[1])
    return details


def _parse_entries(tree: LexborHTMLParser) -> list[Entry]:
    found = _table_with_header(tree, "No.", "Name")
    if found is None:
        return []
    header, rows = found
    name_at = header.index("Name")
    entries = []
    for row in rows:
        cells = _cells(row)
        if len(cells) != len(header):
            continue
        values = dict(zip(header, cells))
        rank = _int(values["No."])
        if rank is None:
            continue
        entries.append(
            Entry(
                start_rank=rank,
                # The title column has no heading and sits just before the name.
                title=cells[name_at - 1] if header[name_at - 1] == "" else "",
                name=values["Name"],
                fide_id=_int(values.get("FideID", "")) or None,
                federation=values.get("FED", ""),
                ratings={
                    column: int(value)
                    for column, value in values.items()
                    if column.startswith("Rtg") and value.isdigit() and int(value) > 0
                },
            )
        )
    return entries


def parse_tournament(html: str) -> Tournament:
    """Parse a starting-rank page requested with tournament details shown."""
    tree = LexborHTMLParser(html)
    heading = tree.css_first("div.defaultDialog h2")
    if heading is None:
        raise ValueError("not a tournament page")
    details = _parse_details(tree)
    start = end = None
    if "Date" in details:
        first, _, last = details["Date"].partition(" to ")
        start = _date(first)
        end = _date(last) if last else start
    return Tournament(
        name=_text(heading),
        details=details,
        rounds=_int(details.get("Number of rounds", "")),
        start=start,
        end=end,
        fide_rated="Rating international" in details.get("Rating calculation", ""),
        entries=_parse_entries(tree),
    )
