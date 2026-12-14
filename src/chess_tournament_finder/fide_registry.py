"""Tournaments registered with FIDE for rating, from ratings.fide.com.

Some organizers leave "Rating calculation" empty on chess-results.com, and some upload
programs leave the time control untagged. For those, FIDE's own list of registered
tournaments decides: a tournament counts only if a matching event is registered, and an
untagged one only if FIDE files it as "Standard". The list for a coming rating period also
holds tournaments that are registered but not played yet ("received" is empty).

Parsing and matching are pure; only the ``fetch_*`` functions touch the network, through
the polite cached client.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from .fetch import PoliteClient

LIST_URL = "https://ratings.fide.com/a_tournaments.php?country={federation}&period={period}"
INFO_URL = "https://ratings.fide.com/tournament_information.phtml?event={event}"
INFO_MAX_AGE_DAYS = 7  # a registration's time control rarely changes
# The endpoint answers only requests that say they come from its own page script.
HEADERS = {"X-Requested-With": "XMLHttpRequest"}
# A section may start a day or two after the event's registered start date.
MAX_START_GAP_DAYS = 3
# Words that say nothing about which event it is.
GENERIC = frozenset({
    "open", "opens", "tournament", "tournoi", "turnier", "toernooi", "turnaj", "torneo",
    "chess", "schach", "echecs", "schaak", "sachy", "sachovy", "festival", "international",
    "internationales", "internationale", "offene", "offenes", "group", "gruppe", "groupe",
    "section", "masters", "master", "championship", "championnat", "meisterschaft", "cup",
    "the", "and", "der", "die", "das", "des", "und", "von", "les", "pour", "avec", "et",
    "jeunes", "jugend", "youth", "junior", "juniors", "senior", "seniors", "blitz", "rapid",
})  # fmt: skip
# Words in a section name that do not tell sections apart.
SECTION_FILLER = frozenset({
    "open", "tournoi", "turnier", "turnaj", "toernooi", "group", "gruppe", "groupe", "groep",
    "section", "plus", "moins", "und", "et", "bis", "from", "elo", "fide",
})  # fmt: skip
BOM = chr(0xFEFF)  # byte-order mark


@dataclass(frozen=True)
class Registration:
    event: int
    name: str
    city: str
    start: date


def _plain(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html).strip()


def parse_registrations(text: str) -> list[Registration]:
    """Rows of the a_tournaments.php JSON: [event, name link, city, system, start, ...]."""
    text = text.lstrip(BOM)  # the endpoint sends a byte-order mark
    rows = json.loads(text).get("data", []) if text.strip() else []
    registrations = []
    for row in rows:
        try:
            registrations.append(
                Registration(int(row[0]), _plain(row[1]), row[2].strip(), date.fromisoformat(row[4]))
            )
        except (ValueError, IndexError, TypeError):
            continue
    return registrations


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _ascii_words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", _ascii(text))


def _words(text: str) -> set[str]:
    return {w for w in _ascii_words(text) if len(w) >= 4 and w not in GENERIC}


_SECTION_SUFFIX = re.compile(
    r"^(.+?)\s+((?:gruppe|group|groupe|groep|turnier|tournoi|turnaj|open)\s+[a-h])$", re.IGNORECASE
)


def _split(name: str) -> tuple[str, str]:
    """'Open de Vandoeuvre 2026 - Open A' -> ('Open de Vandoeuvre 2026', 'Open A');
    '37. Staufer-Open 2027 Gruppe A' -> ('37. Staufer-Open 2027', 'Gruppe A')."""
    event, _, section = name.partition(" - ")
    if not section and (match := _SECTION_SUFFIX.match(name.strip())):
        return match.group(1), match.group(2)
    return event, section


def _section_marks(section: str) -> tuple[set[str], set[str]]:
    """Single-letter labels (A, B, C) and the first five letters of section words."""
    # Letters and digits together, so "U16" and "U12" stay different labels.
    words = [w for w in re.findall(r"[a-z0-9]+", _ascii(section)) if w not in SECTION_FILLER]
    letters = {w for w in words if len(w) == 1 and w.isalpha()}
    stems = {w[:5] for w in words if len(w) >= 3 and not w.isdigit()}
    return letters, stems


def _same_section(ours: str, theirs: str) -> bool:
    if not ours:
        return True  # chess-results lists the event as one tournament
    if not theirs:
        return False  # a named section (say a side event) is not the main event
    our_letters, our_stems = _section_marks(ours)
    their_letters, their_stems = _section_marks(theirs)
    if our_letters and their_letters:
        return bool(our_letters & their_letters)
    return bool(our_stems & their_stems)


# Section labels in any spelling: "Gruppe A", "Gr. B", "B-Open", "(B-Turnier)", "... 2026 A".
_LETTER_LABELS = (
    re.compile(r"\b(?:gruppe|gr|group|groupe|groep|turnier|tournoi|turnaj|open|section|klasse)\s*([a-h])\b"),
    re.compile(r"\b([a-h])\s*(?:gruppe|turnier|open|tournoi|group|klasse)\b"),
    re.compile(r"\s([a-h])\s*$"),
)
_AGE_LABEL = re.compile(r"\bu\s?(\d{1,2})\b")


def _labels(name: str) -> tuple[set[str], set[str]]:
    """Section letters and age groups named anywhere in a tournament name."""
    text = " ".join(re.findall(r"[a-z0-9]+", _ascii(name)))  # punctuation becomes spaces
    letters = {m.group(1) for pattern in _LETTER_LABELS for m in pattern.finditer(text)}
    return letters, set(_AGE_LABEL.findall(text))


def _same_labels(ours: str, theirs: str) -> bool:
    our_letters, our_ages = _labels(ours)
    their_letters, their_ages = _labels(theirs)
    if our_letters and their_letters and not our_letters & their_letters:
        return False
    return not (our_ages and their_ages and not our_ages & their_ages)


def _same_place(name: str, location: str, registration: Registration) -> bool:
    """FIDE's city appears in our name or location (unknown on either side counts as yes)."""
    city = {w for w in _ascii_words(registration.city) if len(w) >= 3}
    if not city or not location:
        return True
    return bool(city & set(_ascii_words(f"{name} {location}")))


def find_registration(
    name: str, start: date, registrations: list[Registration], location: str = ""
) -> Registration | None:
    """The registered event that is this tournament, or None.

    A match needs a start date at most MAX_START_GAP_DAYS apart; at least one shared
    distinctive word in the event part of the name (before " - "), and a second one or
    FIDE's city in our name or location; the same section after " - " (Masters, Espoirs);
    and no conflicting section letter or age group anywhere in the names (A against B,
    U10 against U12). Ties go to the closest start date, then to more shared words.
    """
    event, section = _split(name)
    words = _words(event)
    best = None
    for registration in registrations:
        gap = abs((registration.start - start).days)
        if gap > MAX_START_GAP_DAYS:
            continue
        their_event, their_section = _split(registration.name)
        shared = len(words & _words(their_event))
        if not shared or not _same_section(section, their_section):
            continue
        if not _same_labels(name, registration.name):
            continue
        if shared < 2 and not _same_place(name, location, registration):
            continue
        rank = (gap, -shared)
        if best is None or rank < best[0]:
            best = (rank, registration)
    return best[1] if best else None


def next_period(today: date) -> date:
    """First day of next month: that period's list holds the registered, unplayed events."""
    return date(today.year + today.month // 12, today.month % 12 + 1, 1)


def fetch_registrations(client: PoliteClient, federation: str, today: date) -> list[Registration]:
    url = LIST_URL.format(federation=federation, period=next_period(today).isoformat())
    return parse_registrations(client.get(url, headers=HEADERS))


def parse_time_control(html: str) -> str | None:
    """FIDE's category from a tournament_information page: "standard", "rapid" or "blitz"."""
    match = re.search(r"Time Control</td>\s*<td>(?:&nbsp;|\s)*([A-Za-z]+)\s*:", html)
    return match.group(1).lower() if match else None


def fetch_time_control(client: PoliteClient, event: int) -> str | None:
    url = INFO_URL.format(event=event)
    return parse_time_control(client.get(url, max_age_days=INFO_MAX_AGE_DAYS))
