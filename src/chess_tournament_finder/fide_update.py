"""Download the FIDE standard rating list when FIDE publishes a new one, and rebuild the index.

    uv run python -m chess_tournament_finder.fide_update

Checks the file's Last-Modified date first, so the 13 MB list is downloaded only when it
changed. The list is stored by the month named in its own header (for example DEC26 gives
``data/fide/2026-12``), not by today's date, because FIDE publishes a few days into the month.
"""

import argparse
import io
import re
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx

from .exclusions import load_exclusions
from .fetch import USER_AGENT
from .fide_index import build

URL = "https://ratings.fide.com/download/standard_rating_list.zip"
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def list_month(header: str) -> str:
    """'... FOA DEC26 Gms ...' -> '2026-12'. Pure."""
    found = re.search(r"\b(" + "|".join(MONTHS) + r")(\d\d)\b", header)
    if found is None:
        raise ValueError("no rating month in the header")
    return f"20{found.group(2)}-{MONTHS.index(found.group(1)) + 1:02d}"


def header_of(archive_bytes: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        [member] = archive.namelist()
        with archive.open(member) as raw:
            return io.TextIOWrapper(raw, encoding="utf-8").readline()


def update(
    data_dir: Path, client: httpx.Client,
    progress: Callable[[str], None] = lambda message: print(message, flush=True),
) -> str:
    fide_dir = data_dir / "fide"
    fide_dir.mkdir(parents=True, exist_ok=True)
    marker = fide_dir / "last_modified.txt"
    head = client.head(URL)
    head.raise_for_status()
    stamp = head.headers.get("last-modified", "")
    if stamp and marker.exists() and marker.read_text(encoding="utf-8") == stamp:
        return "unchanged"

    progress("Downloading the FIDE rating list (about 13 MB)...")
    response = client.get(URL)
    response.raise_for_status()
    progress("Building the player index...")
    month = list_month(header_of(response.content))
    target = fide_dir / month / "standard_rating_list.zip"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(response.content)
    count = build(target, fide_dir / "players.sqlite", load_exclusions(data_dir))
    marker.write_text(stamp, encoding="utf-8")
    return f"{month}: {count} players indexed"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=300, follow_redirects=True) as client:
        print("fide_update: " + update(args.data_dir, client))


if __name__ == "__main__":
    main()
