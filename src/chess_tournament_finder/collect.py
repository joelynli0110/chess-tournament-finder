"""Collect upcoming classical Swiss tournaments and their entry lists, once a day.

    uv run python -m chess_tournament_finder.collect

Writes ``data/snapshots/<date>.json`` (tournaments, skipped events, entry-list changes since
the previous snapshot and run statistics) and copies the tournaments to
``data/tournaments.json`` for the other commands.
"""

import argparse
import json
import re
from collections.abc import Callable
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

from .continents import EUROPE, federation_code
from .exclusions import drop_excluded, load_exclusions
from .fetch import PoliteClient
from .parse import SearchHit, parse_search_results, parse_tournament

BASE_URL = "https://chess-results.com"
SEARCH_URL = f"{BASE_URL}/TurnierSuche.aspx?lan=1"
# Every member federation of the European Chess Union. Some barely use chess-results.com.
SUPPORTED = tuple(sorted(EUROPE))
# Each user runs their own copy, so collect only what they ask for: one country by default.
DEFAULT_FEDERATIONS = ("GER",)
HORIZON_DAYS = 183  # the longest date filter is the next 6 months
UNCHANGED_REFRESH_DAYS = 7  # pages whose player count did not change are refetched weekly
# Tournaments whose name says they are not classical, tagged or not: organizers sometimes tag
# a rapid or blitz event as standard. "Rapid Wien" is a club, not a time control.
# Blitz and rapid in the languages of European tournament names: English, German, French
# (rapide via "rapid"), Dutch (snelschaak), Czech and Slovak (bleskov, rychlo, blesk),
# Polish (szybk, błyskawic), Italian (lampo, semilampo), Spanish and Portuguese (rápid,
# relámpago, semirrápid), Hungarian (villám), Serbian, Croatian and Bosnian (brzopotez),
# Slovenian (hitropotez), Romanian (fulger), Russian and Ukrainian transliterated (blic),
# Scandinavian (lyn, snabb), Finnish (pika), Greek transliterated (astrapi).
NOT_CLASSICAL_NAME = re.compile(
    r"blitz|rapid|rápid|schnell|bullet|960|freestyle|lightning|snelschaak|bleskov|blesk|"
    r"rychlo|szybk|błyskawic|lampo|relámpago|villám|brzopotez|hitropotez|fulger|\bblic|"
    r"\blyn|snabb|\bpika|astrapi|semi-?rapid|\bactivo\b",
    re.IGNORECASE,
)


def search(
    client: PoliteClient, federation: str, start: date, end: date, standard: bool = True
) -> list[SearchHit]:
    """Swiss tournaments registered by ``federation``. ``standard=False`` searches every time
    control: some upload programs (Swiss-Chess) leave the time control untagged."""
    prefix = "ctl00$P1$"
    fields = {
        "combo_art": "0",  # Swiss system
        "combo_sort": "3",  # by start date
        "combo_land": federation,  # registering federation, not always the venue's country
        "combo_bedenkzeit": "1" if standard else "0",  # standard, or any time control
        "combo_anzahl_zeilen": "2",  # up to 500 rows
        "txt_von_tag": start.isoformat(),
        "txt_bis_tag": end.isoformat(),
        "cb_suchen": "Search",
    }
    html = client.post_form(
        SEARCH_URL,
        {prefix + key: value for key, value in fields.items()},
        cache_key=f"search {federation} {'standard' if standard else 'any-time'} swiss "
        f"from {start} for {HORIZON_DAYS} days",
    )
    return parse_search_results(html)


def tournament_url(tnr: int) -> str:
    return f"{BASE_URL}/tnr{tnr}.aspx?lan=1&art=0&turdet=YES&zeilen=99999"


def entry_key(entry: dict) -> str:
    return str(entry["fide_id"]) if entry["fide_id"] else f"name:{entry['name']}"


def entry_changes(previous: list[dict], current: list[dict]) -> list[dict]:
    """Entrants added and withdrawn per tournament between two snapshots. Pure."""
    before = {t["tnr"]: {entry_key(e) for e in t["entries"]} for t in previous}
    changes = []
    for tournament in current:
        if tournament["tnr"] not in before:
            changes.append({"tnr": tournament["tnr"], "new_tournament": True})
            continue
        now = {entry_key(e) for e in tournament["entries"]}
        old = before[tournament["tnr"]]
        if now != old:
            changes.append(
                {"tnr": tournament["tnr"], "added": sorted(now - old), "withdrawn": sorted(old - now)}
            )
    return changes


def carry_over(
    previous: list[dict], failed: set[str], today: date, exclude: set[int],
    unread: set[int] = frozenset(),
) -> list[dict]:
    """The previous snapshot's tournaments of federations whose search failed today, and of
    single pages that could not be fetched, so a failed request does not drop them from the
    results. Started ones are left out. Pure."""
    kept = []
    for tournament in previous:
        federation = federation_code(tournament.get("details", {}).get("Federation", ""))
        if (federation in failed or tournament["tnr"] in unread) and tournament["tnr"] not in exclude \
                and str(tournament.get("start") or "") >= today.isoformat():
            kept.append({**tournament, "carried_over": True})
    return kept


def collect(
    client: PoliteClient,
    federations: tuple[str, ...],
    start: date,
    previous_counts: dict[int, int],
    exclude: set[int],
    previous: list[dict] = (),
    progress: Callable[[str], None] = lambda message: None,
) -> dict:
    """Search each federation and read every eligible tournament's entry list.
    ``progress`` receives a line of status text before each slow step."""
    hits: dict[int, SearchHit] = {}
    untagged: dict[int, str] = {}  # tnr -> federation, for hits without a time-control tag
    errors = []
    failed: set[str] = set()
    unread: set[int] = set()  # tournaments whose page could not be fetched
    end = start + timedelta(HORIZON_DAYS)
    for federation in federations:
        progress(f"Searching {federation} tournaments...")
        try:
            for hit in search(client, federation, start, end):
                hits.setdefault(hit.tnr, hit)
            for hit in search(client, federation, start, end, standard=False):
                if hit.tnr not in hits:
                    hits[hit.tnr] = hit
                    untagged[hit.tnr] = federation
        except Exception as error:  # one federation failing must not stop the run
            errors.append({"search": federation, "error": repr(error)})
            failed.add(federation)

    collected, skipped = [], []
    ordered = sorted(hits.values(), key=lambda h: (h.start, h.tnr))
    progress(f"Found {len(ordered)} tournaments; reading entry lists (5 s between requests)...")
    for number, hit in enumerate(ordered, 1):
        if number % 10 == 0:
            progress(f"  {number}/{len(ordered)} checked")

        def skip(reason: str) -> None:
            skipped.append({"tnr": hit.tnr, "name": hit.name, "reason": reason})

        if hit.start < start:
            skip("already started")
        elif hit.tnr in exclude:
            skip("excluded by hand")
        elif hit.players == 0:
            skip("no entry list yet")
        elif NOT_CLASSICAL_NAME.search(hit.name.replace("Rapid Wien", "")):
            skip("rapid or blitz by name")
        else:
            url = tournament_url(hit.tnr)
            unchanged = previous_counts.get(hit.tnr) == hit.players
            try:
                page = client.get(url, max_age_days=UNCHANGED_REFRESH_DAYS if unchanged else 1)
                tournament = parse_tournament(page)
                copy = client.newest_copy(f"GET {url}")
                fetched = copy[0].isoformat() if copy else start.isoformat()
            except Exception as error:
                errors.append({"tnr": hit.tnr, "error": repr(error)})
                unread.add(hit.tnr)
                continue
            # Only chess-results is read for now: a tournament is skipped only when its page
            # names a rating calculation that is not FIDE; an empty one is kept.
            unstated = tournament.details.get("Rating calculation", "").strip() in ("", "-")
            if not tournament.fide_rated and not unstated:
                skip("not FIDE rated")
            elif not tournament.entries:
                skip("entry list could not be read")
            else:
                if len(tournament.entries) != hit.players:
                    errors.append(
                        {"tnr": hit.tnr, "warning": f"{len(tournament.entries)} entries read, "
                         f"search lists {hit.players}"}
                    )
                collected.append({"tnr": hit.tnr, "source": url, "fetched": fetched,
                                  **asdict(tournament)})
    seen = {t["tnr"] for t in collected}
    collected += [t for t in carry_over(list(previous), failed, start, exclude, unread)
                  if t["tnr"] not in seen]
    return {"tournaments": collected, "unread": sorted(unread), "skipped": skipped,
            "errors": errors, "found": len(hits)}


def _latest_snapshot(folder: Path, before: date) -> dict | None:
    older = sorted(p for p in folder.glob("*.json") if p.stem < before.isoformat())
    return json.loads(older[-1].read_text(encoding="utf-8")) if older else None


def run(
    data_dir: Path,
    federations: tuple[str, ...],
    today: date,
    exclude: set[int] = frozenset(),
    progress: Callable[[str], None] = lambda message: None,
) -> dict:
    """Collect, then write ``snapshots/<today>.json`` and ``tournaments.json``."""
    snapshots = data_dir / "snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    previous = _latest_snapshot(snapshots, today)
    previous_tournaments = previous["tournaments"] if previous else []

    client = PoliteClient(data_dir / "cache", today=today)
    try:
        result = collect(
            client,
            tuple(federations),
            today,
            {t["tnr"]: len(t["entries"]) for t in previous_tournaments},
            set(exclude),
            previous_tournaments,
            progress=progress,
        )
    finally:
        client.close()

    excluded = load_exclusions(data_dir)
    result["tournaments"] = [drop_excluded(t, excluded) for t in result["tournaments"]]
    result["date"] = today.isoformat()
    result["federations"] = list(federations)
    result["network_requests"] = client.network_requests
    result["changes"] = entry_changes(previous_tournaments, result["tournaments"]) if previous else []
    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    (snapshots / f"{today.isoformat()}.json").write_text(text, encoding="utf-8")
    latest = {"tournaments": result["tournaments"], "skipped": result["skipped"]}
    (data_dir / "tournaments.json").write_text(
        json.dumps(latest, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--federations", nargs="+", default=list(DEFAULT_FEDERATIONS),
                        choices=SUPPORTED, metavar="FED",
                        help="FIDE federation codes of European Chess Union members, "
                        "for example GER AUT ITA (default: GER)")
    parser.add_argument("--exclude", type=int, nargs="*", default=[], metavar="TNR")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    today = date.today()
    result = run(args.data_dir, tuple(args.federations), today, set(args.exclude),
                 progress=lambda message: print(message, flush=True))
    if result["unread"]:
        print(f"{len(result['unread'])} tournament pages could not be fetched (network or server "
              "problem). Run collect again later to fill them in; pages already read come from "
              "the cache.")
    print(
        f"{today}: {result['found']} found, {len(result['tournaments'])} collected, "
        f"{len(result['skipped'])} skipped, {len(result['errors'])} errors or warnings, "
        f"{len(result['changes'])} changed, {client.network_requests} network requests"
    )


if __name__ == "__main__":
    main()
