"""Where the agent tools get their data: collected on demand, cached in a per-user folder.

The polite rules of ``fetch.PoliteClient`` apply unchanged (5 s between requests, each page
fetched at most once per day, project URL in the User-Agent). Only the country asked for is
collected, and only when a tool needs it and today's copy is missing.
"""

import json
import logging
import os
import sys
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx

from .. import collect, fide_update, retention
from ..continents import federation_code
from ..fetch import USER_AGENT
from ..fide_index import look_up
from ..precompute import field_of, grid_around, site_record

log = logging.getLogger(__name__)
Progress = Callable[[str], None]


class SourceUnavailable(RuntimeError):
    """A data source could not be reached; the message says what to tell the player."""


def default_data_dir() -> Path:
    """``CTF_DATA_DIR`` if set (the plugin sets it to ``${CLAUDE_PLUGIN_DATA}``), otherwise a
    per-user cache folder. Never the current directory: an agent may start anywhere."""
    if os.environ.get("CTF_DATA_DIR"):
        return Path(os.environ["CTF_DATA_DIR"]).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "chess-tournament-finder"


class Store:
    """Today's tournaments for one country, and the FIDE data of their entrants."""

    def __init__(self, data_dir: Path, today: Callable[[], date] = date.today) -> None:
        self.data_dir = Path(data_dir)
        self.today = today
        self._lock = threading.Lock()  # one collection at a time, however many tool calls
        self._records: dict[tuple, list[dict]] = {}  # "show more" reuses the simulation

    # Snapshots -------------------------------------------------------------------------

    def _snapshot(self, day: date) -> dict | None:
        path = self.data_dir / "snapshots" / f"{day.isoformat()}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    @staticmethod
    def _usable(snapshot: dict | None, federation: str) -> bool:
        if snapshot is None or federation not in snapshot.get("federations", []):
            return False
        return not any(e.get("search") == federation for e in snapshot.get("errors", []))

    def tournaments(self, federation: str, progress: Progress) -> tuple[list[dict], str, list[str]]:
        """(tournaments of ``federation``, snapshot date, notes). Collects if needed."""
        today = self.today()
        notes = []
        with self._lock:
            snapshot = self._snapshot(today)
            if not self._usable(snapshot, federation):
                # Keep any other federation already collected today (their pages are cached).
                wanted = sorted({*(snapshot or {}).get("federations", []), federation})
                progress(f"Collecting {federation} tournaments from chess-results.com. The "
                         "first run of the day reads every entry list, 5 seconds apart, so it "
                         "can take 10 minutes or more; later calls use the cache.")
                try:
                    collect.run(self.data_dir, tuple(wanted), today, progress=progress)
                    retention.run(self.data_dir, today)
                    # Read back what collect wrote: its return value holds date objects
                    # where the saved file (and every later call) has ISO strings.
                    snapshot = self._snapshot(today)
                except httpx.HTTPError as error:
                    raise SourceUnavailable(
                        f"chess-results.com could not be reached ({error.__class__.__name__}). "
                        "Try again in a few minutes.") from error
        mine = [t for t in snapshot["tournaments"]
                if federation_code(t.get("details", {}).get("Federation", "")) == federation]
        if any(e.get("search") == federation for e in snapshot.get("errors", [])):
            if not mine:
                raise SourceUnavailable(
                    "chess-results.com could not be searched just now and there is no earlier "
                    "copy. Try again in a few minutes.")
            notes.append("chess-results.com could not be searched just now; tournaments come "
                         "from the last successful search.")
        unread = len(snapshot.get("unread", []))
        if unread:
            notes.append(f"{unread} tournament pages could not be read this time and are "
                         "missing or from an earlier copy.")
        return mine, snapshot["date"], notes

    # FIDE rating list ------------------------------------------------------------------

    def _index(self) -> Path:
        return self.data_dir / "fide" / "players.sqlite"

    def ensure_rating_list(self, progress: Progress) -> list[str]:
        """Check FIDE for a new list at most once a day; download only when it changed."""
        marker = self.data_dir / "fide" / "checked.txt"
        today = self.today().isoformat()
        with self._lock:
            if self._index().exists() and marker.exists() and \
                    marker.read_text(encoding="utf-8") == today:
                return []
            progress("Checking for a new FIDE rating list...")
            try:
                with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=300,
                                  follow_redirects=True) as client:
                    fide_update.update(self.data_dir, client, progress=progress)
            except httpx.HTTPError as error:
                if not self._index().exists():
                    raise SourceUnavailable(
                        "The FIDE rating list could not be downloaded from ratings.fide.com "
                        f"({error.__class__.__name__}), and it is needed once to know the "
                        "entrants' official ratings. Try again later.") from error
                log.warning("FIDE rating list check failed: %r", error)
                return ["The FIDE rating list could not be checked for an update; the "
                        "previous list was used."]
            marker.write_text(today, encoding="utf-8")
            return []

    # Records for the ranking -----------------------------------------------------------

    def records(self, tournaments: list[dict], rating: int, snapshot_date: str) -> list[dict]:
        """Site records with a gain table only at the grid ratings around ``rating``."""
        grid = grid_around(rating)
        key = (snapshot_date, tuple(sorted(t["tnr"] for t in tournaments)), grid.start, grid.stop)
        if key not in self._records:
            self._records = {key: self._simulate(tournaments, grid)}  # keep only the latest
        return self._records[key]

    def _simulate(self, tournaments: list[dict], grid: range) -> list[dict]:
        ids = sorted({e["fide_id"] for t in tournaments for e in t["entries"] if e["fide_id"]})
        players = look_up(self._index(), ids)
        return [site_record(t, field_of(t, players), grid) for t in tournaments]
