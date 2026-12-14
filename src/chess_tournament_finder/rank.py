"""Rank the collected tournaments for one player by the rating-gain scenario.

    uv run python -m chess_tournament_finder.rank --rating 1900 --k 20
    uv run python -m chess_tournament_finder.rank --fide-id 123 --rating-list LIST.zip
"""

import argparse
import io
import json
import zipfile
from pathlib import Path

from .fide import FidePlayer, parse_rating_list
from .scenario import DEFAULT_BOOST, Entrant, rating_gain_scenario


def entrants(tournament: dict, players: dict, exclude_fide_id: int | None) -> list[Entrant]:
    result = []
    for entry in tournament["entries"]:
        if exclude_fide_id and entry["fide_id"] == exclude_fide_id:
            continue
        official = players.get(str(entry["fide_id"]))
        listed = max(entry["ratings"].values(), default=None)
        result.append(Entrant(official["rating"] if official else None, listed))
    return result


def rank(
    tournaments: list[dict],
    players: dict,
    rating: int,
    k: int,
    boost: int = DEFAULT_BOOST,
    fide_id: int | None = None,
) -> tuple[list[tuple], list[tuple]]:
    """Return (ranked (tournament, scenario) pairs, unranked (tournament, reason) pairs)."""
    ranked, unranked = [], []
    for tournament in tournaments:
        others = entrants(tournament, players, fide_id)
        rounds = tournament["rounds"]
        if not rounds:
            unranked.append((tournament, "number of rounds unknown"))
        elif len(others) < rounds:
            unranked.append((tournament, f"only {len(others)} entrants for {rounds} rounds"))
        else:
            ranked.append((tournament, rating_gain_scenario(rating, k, others, rounds, boost)))
    ranked.sort(key=lambda pair: -pair[1].expected_change)
    return ranked, unranked


def _look_up(rating_list: Path, fide_id: int) -> FidePlayer:
    with zipfile.ZipFile(rating_list) as archive:
        [member] = archive.namelist()
        with archive.open(member) as raw:
            found = parse_rating_list(io.TextIOWrapper(raw, encoding="utf-8"), {fide_id})
    player = found.get(fide_id)
    if player is None or player.rating is None or player.k_factor is None:
        raise SystemExit(f"FIDE ID {fide_id} has no standard rating and K in {rating_list}")
    return player


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rating", type=int)
    parser.add_argument("--k", type=int, choices=(10, 20, 40))
    parser.add_argument("--fide-id", type=int)
    parser.add_argument("--rating-list", type=Path)
    parser.add_argument("--boost", type=int, default=DEFAULT_BOOST)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    if args.fide_id and args.rating_list:
        player = _look_up(args.rating_list, args.fide_id)
        rating, k = player.rating, player.k_factor
    elif args.rating and args.k:
        rating, k = args.rating, args.k
    else:
        parser.error("give either --rating and --k, or --fide-id and --rating-list")

    read = lambda name: json.loads((args.data_dir / name).read_text(encoding="utf-8"))
    ranked, unranked = rank(
        read("tournaments.json")["tournaments"],
        read("players.json")["players"],
        rating,
        k,
        args.boost,
        args.fide_id,
    )

    print(f"Rating {rating}, K {k}. Scenario: you perform {args.boost} points above your rating.")
    print("Opponents come from a simplified Swiss simulation of the current entry list.\n")
    for position, (tournament, result) in enumerate(ranked, start=1):
        print(f"{position:>2}. {tournament['name']}  ({tournament['start']})")
        print(
            f"    Expected change {result.expected_change:+.1f} over {tournament['rounds']} rounds; "
            f"seeded {result.seed_rank} of {result.field_size}; "
            f"average rated opponent {result.average_opponent or 'n/a'}."
        )
    for tournament, reason in unranked:
        print(f"Not ranked: {tournament['name']} ({reason})")


if __name__ == "__main__":
    main()
