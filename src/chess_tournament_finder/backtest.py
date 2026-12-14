"""Backtest the rating-gain scenario on finished tournaments.

    uv run python -m chess_tournament_finder.backtest TNR [TNR ...]

For every rated player in a finished tournament, the model is given the starting list and the
player's actual performance level, and predicts (a) the average rating of the opponents met and
(b) the rating change per point of K. Both are compared with what actually happened.
The model at its intended use adds 100 points; here the boost is the player's real one.
"""

import argparse
import random
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

from selectolax.lexbor import LexborHTMLParser

from .collect import BASE_URL
from .fetch import PoliteClient
from .norms import dp
from .parse import parse_tournament
from .rating import score_probability
from .scenario import Entrant, rating_gain_scenario

RESULT = re.compile(r"^\s*(\d+)?\s*([wbs])?\s*([01½+\-=])?\s*$")
SCORES = {"1": 1.0, "½": 0.5, "=": 0.5, "0": 0.0}


@dataclass(frozen=True)
class Game:
    opponent_rank: int | None  # None for byes
    score: float | None  # None if not played over the board (forfeit or bye)


@dataclass(frozen=True)
class CrosstableRow:
    rank: int
    name: str
    games: list[Game]


def parse_crosstable(html: str) -> list[CrosstableRow]:
    """Final-ranking crosstable (art=4). Opponents are given by their final rank. Pure."""
    for table in LexborHTMLParser(html).css("table.CRs1"):
        rows = table.css("tr")
        header = [cell.text(strip=True) for cell in rows[0].css("td, th")]
        rounds = [i for i, column in enumerate(header) if re.fullmatch(r"\d+\.Rd", column)]
        if "Rk." not in header or not rounds:
            continue
        name_at = header.index("Name")
        result = []
        for row in rows[1:]:
            cells = [cell.text() for cell in row.css("td")]
            if len(cells) != len(header) or not cells[0].strip().isdigit():
                continue
            games = []
            for i in rounds:
                match = RESULT.match(cells[i].replace("\xa0", " "))
                opponent, _, outcome = match.groups() if match else (None, None, None)
                games.append(
                    Game(int(opponent) if opponent else None,
                         SCORES.get(outcome) if opponent else None)
                )
            result.append(CrosstableRow(int(cells[0]), " ".join(cells[name_at].split()), games))
        return result
    raise ValueError("no crosstable found")


def _key(name: str) -> str:
    return " ".join(name.replace(",", " ").split()).casefold()


@dataclass(frozen=True)
class Observation:
    tnr: int
    rating: int
    performance: int
    actual_average: float
    predicted_average: float | None
    field_average: float
    actual_change_per_k: float
    predicted_change_per_k: float


def observe(tnr: int, start_html: str, crosstable_html: str, sample: int, simulations: int,
            seed: int = 0) -> list[Observation]:
    entries = {_key(e.name): e for e in parse_tournament(start_html).entries}
    table = parse_crosstable(crosstable_html)
    fide = {row.rank: entries[_key(row.name)].ratings.get("RtgI")
            for row in table if _key(row.name) in entries}
    rounds = len(table[0].games)
    field = [Entrant(e.ratings.get("RtgI"), max(e.ratings.values(), default=None))
             for e in entries.values()]
    rated = [r for r in fide.values() if r]
    field_average = statistics.fmean(rated)

    players = [row for row in table if fide.get(row.rank)]
    random.Random(seed).shuffle(players)
    observations = []
    for row in players[:sample]:
        rating = fide[row.rank]
        played = [(fide.get(g.opponent_rank), g.score) for g in row.games
                  if g.score is not None and fide.get(g.opponent_rank)]
        if len(played) < rounds - 1:
            continue  # missed rounds would distort the comparison
        opponents = [opponent for opponent, _ in played]
        actual_average = statistics.fmean(opponents)
        score = sum(s for _, s in played)
        performance = round(actual_average + dp(score, len(played)))
        boost = max(-400, min(400, performance - rating))
        others = list(field)
        others.remove(next(e for e in others if e.fide_rating == rating))
        prediction = rating_gain_scenario(rating, 1, others, rounds, boost=boost,
                                          simulations=simulations, seed=seed)
        observations.append(Observation(
            tnr=tnr,
            rating=rating,
            performance=performance,
            actual_average=actual_average,
            predicted_average=prediction.average_opponent,
            field_average=field_average,
            actual_change_per_k=sum(s - score_probability(rating, o) for o, s in played),
            predicted_change_per_k=prediction.expected_change,
        ))
    return observations


def summarise(observations: list[Observation]) -> str:
    usable = [o for o in observations if o.predicted_average is not None]
    model_error = [o.predicted_average - o.actual_average for o in usable]
    naive_error = [o.field_average - o.actual_average for o in usable]
    actual = [o.actual_change_per_k for o in usable]
    predicted = [o.predicted_change_per_k for o in usable]
    change_error = [p - a for p, a in zip(predicted, actual)]
    lines = [
        f"players: {len(usable)} from {len({o.tnr for o in usable})} tournaments",
        "average opponent rating",
        f"  model:       mean error {statistics.fmean(model_error):+.0f}, "
        f"mean absolute error {statistics.fmean(map(abs, model_error)):.0f}",
        f"  field mean:  mean error {statistics.fmean(naive_error):+.0f}, "
        f"mean absolute error {statistics.fmean(map(abs, naive_error)):.0f}  (baseline)",
        "rating change per point of K (x20 for a K-20 player)",
        f"  correlation {statistics.correlation(predicted, actual):.2f}, "
        f"mean error {statistics.fmean(change_error):+.2f}, "
        f"mean absolute error {statistics.fmean(map(abs, change_error)):.2f}",
        "  by actual performance minus rating:",
    ]
    bands = [(-999, -100), (-100, 0), (0, 100), (100, 200), (200, 999)]
    for low, high in bands:
        group = [o for o in usable if low <= o.performance - o.rating < high]
        if group:
            lines.append(
                f"    {low:>4} to {high:<4} n={len(group):<4}"
                f" predicted {statistics.fmean(o.predicted_change_per_k for o in group):+.2f}"
                f"  actual {statistics.fmean(o.actual_change_per_k for o in group):+.2f}"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tnrs", type=int, nargs="+")
    parser.add_argument("--sample", type=int, default=60, help="players per tournament")
    parser.add_argument("--simulations", type=int, default=100)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    client = PoliteClient(args.data_dir / "cache")
    observations = []
    try:
        for tnr in args.tnrs:
            page = f"{BASE_URL}/tnr{tnr}.aspx?lan=1&turdet=YES&zeilen=99999"
            # Finished tournaments do not change, so cached copies stay valid.
            start = client.get(page + "&art=0", max_age_days=365)
            crosstable = client.get(page + "&art=4", max_age_days=365)
            found = observe(tnr, start, crosstable, args.sample, args.simulations)
            print(f"{tnr}: {len(found)} players", flush=True)
            observations += found
    finally:
        client.close()
    print(summarise(observations))


if __name__ == "__main__":
    main()
